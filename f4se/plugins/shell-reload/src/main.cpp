#include "Session.h"

#include <ChamberAPI.h>
#include <LooseGunsAPI.h>
#include <Startup.h>

#include <fstream>
#include <unordered_map>
#include <utility>

#include <RE/H/hkaAnimation.h>
#include <RE/H/hkaAnnotationTrack.h>
#include <RE/H/hkaAnnotationTrackAnnotation.h>

// Guns whose reload animation puts in single rounds repeat that part once for each missing round.
//
// Based on HaBCR by MasterShrew, https://github.com/EnclaveShrew/HaBCR at commit 35fc391 (MIT, see THIRD-PARTY-NOTICES.md).
// The hooks, the offsets and the rules are from there; the README lists what is different.
//
// 1.10.163: the game fills a gun up to its magazine size at each reloadComplete. So the size is lowered to what should be
// in, one more at each round, and put back at the end.
namespace
{
	using ShellReload::Annotation;
	using ShellReload::Capacity;
	using ShellReload::Marks;
	using ShellReload::Session;
	using ShellReload::Tube;

	// Published once before installing the hooks. Magazines calls Eligible during
	// its full check, so that callback must never call the game or take our lock.
	std::unordered_map<std::uint32_t, ShellReload::TubeRow> tubes;
	ChamberAPI::Enabled chamberEnabled{ nullptr };
	LooseGuns::Function loose{ nullptr };

	Tube Rule(std::uint32_t a_weapon, std::uint32_t a_capacity)
	{
		const auto it = std::as_const(tubes).find(a_weapon);
		if (it == tubes.cend()) {
			return Tube::kNone;
		}
		const auto& row = it->second;
		return std::ranges::find(row.sizes, a_capacity) == row.sizes.end() ? Tube::kNone : row.rule;
	}

	bool Eligible(std::uint32_t a_weapon, std::uint32_t a_capacity)
	{
		return ShellReload::Extra(Rule(a_weapon, a_capacity));
	}

	void LoadTubes()
	{
		const auto data = RE::TESDataHandler::GetSingleton();
		const auto publish = ChamberAPI::RequestRegisterTube();
		const auto enabled = ChamberAPI::RequestEnabled();
		loose = LooseGuns::Request();
		std::ifstream file{ "Data\\F4SE\\Plugins\\ShellReload_Tubes.txt" };
		if (!data || !publish || !enabled || !loose || !file) {
			REX::INFO("ordinary limits: missing Magazines chamber API or tube list");
			return;
		}
		for (std::string line; std::getline(file, line);) {
			if (auto row = ShellReload::ParseTube(line)) {
				if (const auto gun = data->LookupForm<RE::TESObjectWEAP>(row->form, std::string{ row->plugin })) {
					row->plugin = {};  // the line is temporary
					tubes.emplace(gun->GetFormID(), std::move(*row));
				}
			}
		}
		chamberEnabled = enabled;
		publish(Eligible);
		REX::INFO("{} tube rules registered with Magazines", tubes.size());
	}

	using GraphEvent = RE::BSAnimationGraphEvent;

	constexpr float LEFT_AFTER{ 0.2f };  // s outside the reload state until the reload counts as over

	struct Gun
	{
		RE::BGSObjectInstance              item{ nullptr, nullptr };
		RE::TESObjectWEAP::InstanceData*   data{ nullptr };
	};

	// Everything about the reload under way. Lock order: the animation graph's lock, then this one, and no call into the
	// animation graph while it is held.
	struct Current
	{
		std::mutex            lock;
		Session               session;
		Capacity              capacity;
		Gun                   gun;  // keeps the data alive that capacity points to
		RE::hkbClipGenerator* clip{ nullptr };
		float                 away{ 0.0f };
		bool                  restoreLater{ false };
		bool                  extra{ false };
		bool                  pendingSize{ false };
	} current;

	std::atomic<bool> busy{ false };     // a reload is under way or its size not yet put back
	std::atomic<bool> equipped{ false };  // the player equipped something

	// Thrown weapons sit in another equip index.
	const RE::BGSEquipIndex& GunIndex()
	{
		static const REL::Relocation<const RE::BGSEquipIndex*> index{ REL::ID(1148511) };
		return *index;
	}

	Gun GunInHand(RE::PlayerCharacter& a_player)
	{
		Gun gun;
		if (const auto process = a_player.currentProcess; process && process->middleHigh) {
			const RE::BSAutoLock lock{ process->middleHigh->equippedItemsLock };
			for (const auto& worn : process->middleHigh->equippedItems) {
				if (worn.equipIndex.index == GunIndex().index && worn.item.object && worn.item.object->IsWeapon()) {
					gun.item = worn.item;
					break;
				}
			}
		}
		if (gun.item.object) {
			const auto instance = static_cast<RE::TESObjectWEAP::InstanceData*>(gun.item.instanceData.get());
			gun.data = instance ? instance : &static_cast<RE::TESObjectWEAP*>(gun.item.object)->weaponData;
		}
		return gun;
	}

	struct NodeInfo  // hkbNodeInfo, which CommonLibF4 doesn't have
	{
		std::uint64_t unk00;
		RE::hkbNode*  clone;
	};

	using Nodes = RE::hkArray<NodeInfo*>;

	// The parts of the behavior that play now, in the view the player has.
	const Nodes* ActiveNodes(const RE::BSAnimationGraphManager& a_manager)
	{
		if (a_manager.activeGraph >= a_manager.graph.size()) {
			return nullptr;
		}
		const auto graph = a_manager.graph[a_manager.activeGraph].get();
		if (!graph) {
			return nullptr;
		}
		// The graph's hkbCharacter is at 0x1C8, which puts its m_ragdollInterface at the graph's known 0x210.
		static_assert(offsetof(RE::BShkbAnimationGraph, ragdollInterface) == 0x1C8 + offsetof(RE::hkbCharacter, m_ragdollInterface));
		const auto character = reinterpret_cast<const RE::hkbCharacter*>(reinterpret_cast<const std::byte*>(graph) + 0x1C8);
		return character->m_behaviorGraph ? static_cast<const Nodes*>(character->m_behaviorGraph->m_activeNodes) : nullptr;
	}

	template <class T>
	T* As(RE::hkbNode* a_node)
	{
		static const REL::Relocation<std::uintptr_t> table{ T::VTABLE[0] };
		return a_node && *reinterpret_cast<const std::uintptr_t*>(a_node) == table.address() ? static_cast<T*>(a_node) : nullptr;
	}

	// Calls a_visit for each active node of a type until it returns true.
	template <class T, class F>
	bool AnyNode(const Nodes* a_nodes, F a_visit)
	{
		if (!a_nodes || !a_nodes->data()) {
			return false;
		}
		for (std::int32_t i = 0; i < a_nodes->size(); ++i) {
			const auto info = a_nodes->data()[i];
			if (const auto node = info ? As<T>(info->clone) : nullptr; node && a_visit(*node)) {
				return true;
			}
		}
		return false;
	}

	bool Reloading(const Nodes* a_nodes)
	{
		return AnyNode<RE::hkbStateMachine>(a_nodes, [](const RE::hkbStateMachine& a_machine) {
			return a_machine.m_currentStateId == 4 || a_machine.m_currentStateId == 44;
		});
	}

	// Control + 0x38 is its hkaAnimationBinding, and binding + 0x18 the animation.
	const RE::hkaAnimation* AnimationOf(const RE::hkbClipGenerator& a_clip)
	{
		const auto at = [](const void* a_from, std::size_t a_offset) {
			return a_from ? *reinterpret_cast<const std::byte* const*>(static_cast<const std::byte*>(a_from) + a_offset) : nullptr;
		};
		return reinterpret_cast<const RE::hkaAnimation*>(at(at(a_clip.m_animationControl, 0x38), 0x18));
	}

	Marks ReadMarks(const RE::hkbClipGenerator& a_clip)
	{
		std::vector<Annotation> found;
		if (const auto animation = AnimationOf(a_clip)) {
			const auto& tracks = animation->m_annotationTracks;
			for (std::int32_t t = 0; tracks.data() && t < tracks.size(); ++t) {
				const auto& notes = tracks.data()[t].m_annotations;
				for (std::int32_t i = 0; notes.data() && i < notes.size(); ++i) {
					if (const auto text = notes.data()[i].m_text.data()) {
						found.push_back({ notes.data()[i].m_time, text });
					}
				}
			}
		}
		return Marks::Read(found);
	}

	const char* NameOf(const RE::hkbClipGenerator* a_clip)
	{
		const auto name = a_clip ? a_clip->m_animationName.data() : nullptr;
		return name ? name : "?";
	}

	void GoTo(RE::hkbClipGenerator& a_clip, float a_time)
	{
		REX::DEBUG("{} goes from {:.3f} to {:.3f} s", NameOf(&a_clip), a_clip.m_localTime, a_time);
		a_clip.m_localTime = a_time;
		if (a_clip.m_animationControl) {
			*reinterpret_cast<float*>(static_cast<std::byte*>(a_clip.m_animationControl) + 0x10) = a_time;
		}
		a_clip.m_ignoreStartTime = true;
	}

	// The rest is called with current.lock held.

	void PutBack()
	{
		current.capacity.Restore();
		current.gun = {};
		current.restoreLater = false;
		current.pendingSize = false;
		busy = current.session.Active();
	}

	// a_later leaves the size down until the next frame, because the game is still about to act on the event at hand.
	void End(std::string_view a_why, bool a_later = false)
	{
		if (current.session.GetMode() != Session::Mode::kNone) {
			REX::INFO("reload over ({}): {} of {} rounds", a_why, current.session.Counted(), current.session.Wanted());
		}
		current.session = {};
		current.clip = nullptr;
		if (a_later && current.capacity.Held()) {
			current.restoreLater = true;
			return;
		}
		PutBack();
	}

	void Begin(RE::PlayerCharacter& a_player, Gun a_gun)
	{
		PutBack();
		const auto ammo = a_gun.data ? a_player.GetCurrentAmmo(GunIndex()) : nullptr;
		if (!ammo) {
			return;
		}
		const auto loaded = a_player.GetCurrentAmmoCount(GunIndex());
		const auto carried = a_player.GetInventoryObjectCount(ammo);  // includes the loaded rounds
		current.gun = std::move(a_gun);
		current.away = 0.0f;
		current.clip = nullptr;
		const auto id = current.gun.item.object->GetFormID();
		const auto size = current.gun.data->ammoCapacity;
		const bool enabled = current.gun.item.instanceData.get() && chamberEnabled && chamberEnabled() && loose(id);
		const auto rule = enabled ? Rule(id, size) : Tube::kNone;
		// RequestReload may still be lending us one round of space on this
		// call stack. Do not capture or lower the size until that request
		// has unwound. A real, one-short larger tube can look identical.
		current.pendingSize = enabled && loaded + 1u == size && Eligible(id, loaded);
		current.extra = ShellReload::Extra(rule);
		current.session.Begin(loaded, size, carried > loaded ? carried - loaded : 0, rule);
		equipped = false;
		busy = true;
	}

	void Search(const Nodes* a_nodes)
	{
		RE::hkbClipGenerator* clip = nullptr;
		Marks                 marks;
		AnyNode<RE::hkbClipGenerator>(a_nodes, [&](RE::hkbClipGenerator& a_clip) {
			auto here = ReadMarks(a_clip);
			if (here.HasLoop() || (here.event00 && !clip)) {
				marks = std::move(here);
				clip = &a_clip;
			}
			return marks.HasLoop();
		});
		if (!clip || !current.session.Found(marks)) {
			return;
		}
		current.clip = clip;
		if (!current.capacity.Held()) {
			current.capacity.Take(&current.gun.data->ammoCapacity, current.extra);
			REX::INFO("{}: {} rounds one by one, {}", NameOf(clip), current.session.Wanted(),
				marks.HasLoop() ? std::format("loop {:.3f} to {:.3f} s", *marks.loopStart, *marks.loopEnd) : "by event00");
		}
		current.capacity.Limit(current.session.Limit());
	}

	struct Events
	{
		static RE::BSEventNotifyControl Hook(RE::BSTEventSink<GraphEvent>* a_sink, const GraphEvent& a_event, RE::BSTEventSource<GraphEvent>* a_source)
		{
			if (const auto player = RE::PlayerCharacter::GetSingleton(); player && a_event.tag.c_str()) {
				Handle(*player, a_event.tag.c_str());
			}
			const bool complete = a_event.tag.c_str() && ShellReload::Same(a_event.tag.c_str(), "reloadComplete");
			const auto result = original(a_sink, a_event, a_source);
			if (complete) {
				if (const auto player = RE::PlayerCharacter::GetSingleton()) {
					REX::INFO("reloadComplete: {} loaded", player->GetCurrentAmmoCount(GunIndex()));
				}
			}
			return result;
		}

		static void Handle(RE::PlayerCharacter& a_player, std::string_view a_tag)
		{
			const bool enter = ShellReload::Same(a_tag, "reloadStateEnter");
			if (!enter && !busy) {
				return;
			}
			RE::BSTSmartPointer<RE::BSAnimationGraphManager> manager;
			if (!a_player.GetAnimationGraphManagerImpl(manager) || !manager) {
				return;
			}
			const auto nodes = ActiveNodes(*manager);
			auto       gun = enter ? GunInHand(a_player) : Gun{};
			bool       leave = false;
			{
				const std::scoped_lock guard{ current.lock };
				leave = Decide(a_player, a_tag, enter, nodes, std::move(gun));
			}
			if (leave) {
				static const RE::BSFixedString END{ "reloadEnd" };
				static const RE::BSFixedString END_SLAVE{ "reloadEndSlave" };
				const bool                     sent = a_player.NotifyAnimationGraphImpl(END);
				a_player.NotifyAnimationGraphImpl(END_SLAVE);
				const std::scoped_lock guard{ current.lock };
				if (!sent) {
					REX::WARN("the animation did not take reloadEnd");
				} else if (current.session.WaitingForEnd()) {
					End("all in");
				}
			}
		}

		// Returns whether to tell the animation to leave the reload.
		static bool Decide(RE::PlayerCharacter& a_player, std::string_view a_tag, bool a_enter, const Nodes* a_nodes, Gun a_gun)
		{
			using Phase = Session::Phase;
			auto&      session = current.session;
			const auto is = [&](std::string_view a_name) { return ShellReload::Same(a_tag, a_name); };
			if (a_enter && (!session.Active() || session.GetPhase() == Phase::kOutro)) {
				if (Reloading(a_nodes)) {
					Begin(a_player, std::move(a_gun));
				}
				return false;
			}
			if (!session.Active()) {
				return false;
			}
			if (current.clip && !AnyNode<RE::hkbClipGenerator>(a_nodes, [](const RE::hkbClipGenerator& a_clip) { return &a_clip == current.clip; })) {
				current.clip = nullptr;
				session.LostClip();
			}
			if (current.pendingSize && is("reloadComplete")) {
				// No fill has run yet. Read the actual attachment size now, even
				// when it too is listed (e.g. both six and seven are legal).
				const auto size = current.gun.data->ammoCapacity;
				const auto rule = Rule(current.gun.item.object->GetFormID(), size);
				session.Settle(size, rule);
				current.extra = ShellReload::Extra(rule);
				current.pendingSize = false;
			}
			if (!current.pendingSize && session.Searching()) {
				Search(a_nodes);
			}
			if (is("reloadEnd")) {
				if (Reloading(a_nodes)) {
					End("reloadEnd");
				}
			} else if (is("CullBone")) {
				return session.WaitingForEnd();
			} else if (is("reloadComplete")) {
				switch (session.Complete(current.clip ? current.clip->m_localTime : 0.0f)) {
				case Session::Round::kCounted:
					current.capacity.Limit(session.Limit());
					if (current.extra) {
						REX::INFO("tube {:08X} reloadComplete {}: limit {}", current.gun.item.object->GetFormID(), session.Counted(), session.Limit());
					}
					break;
				case Session::Round::kStop:
					End("stopped", true);
					return true;
				default:
					break;
				}
			} else if (is("pipboyOpened") || is("weaponSwing") || is("throwEnd") || is("weaponDraw") || is("impactLandEnd")) {
				End(a_tag);
			}
			return false;
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// TESObjectREFR::UpdateAnimation of the player.
	struct UpdateAnimation
	{
		static void Hook(RE::PlayerCharacter* a_player, float a_delta)
		{
			original(a_player, a_delta);
			if (busy) {
				Advance(*a_player, a_delta);
			}
		}

		static void Advance(RE::PlayerCharacter& a_player, float a_delta)
		{
			if (a_player.IsDead(false)) {
				const std::scoped_lock guard{ current.lock };
				End("death");
				return;
			}
			const bool changed = equipped.exchange(false);
			const auto held = changed ? GunInHand(a_player) : Gun{};
			RE::BSTSmartPointer<RE::BSAnimationGraphManager> manager;
			if (!a_player.GetAnimationGraphManagerImpl(manager) || !manager) {
				const std::scoped_lock guard{ current.lock };
				End("no animation");
				return;
			}
			const RE::BSAutoLock   graph{ manager->updateLock };
			const std::scoped_lock guard{ current.lock };
			if (current.restoreLater) {
				PutBack();
			}
			if (!current.session.Active()) {
				return;
			}
			if (changed && held.data != current.gun.data) {
				End("another gun");
				return;
			}
			const auto nodes = ActiveNodes(*manager);
			current.away = Reloading(nodes) ? 0.0f : current.away + a_delta;
			if (current.away > LEFT_AFTER) {
				End("left");
				return;
			}
			// The game frees a clip that stops playing, so it is looked up before each use.
			if (current.clip && !AnyNode<RE::hkbClipGenerator>(nodes, [](const RE::hkbClipGenerator& a_clip) { return &a_clip == current.clip; })) {
				current.clip = nullptr;
				current.session.LostClip();
			}
			if (!current.clip) {
				return;
			}
			const auto step = current.session.Tick(current.clip->m_localTime);
			if (step.jump) {
				GoTo(*current.clip, *step.jump);
			}
			if (step.ended) {
				Report();
				PutBack();
			} else if (current.session.GetPhase() == Session::Phase::kOutro) {
				current.capacity.Limit(current.session.Limit());
			}
		}

		static void Report()
		{
			REX::INFO("reload over: {} of {} rounds", current.session.Counted(), current.session.Wanted());
			current.clip = nullptr;
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// The reload key or the trigger, pressed during a reload, ends it after the round at hand.
	class StopKeys : public RE::PlayerInputHandler
	{
	public:
		using RE::PlayerInputHandler::PlayerInputHandler;

		bool ShouldHandleEvent(const RE::InputEvent* a_event) override
		{
			return a_event && *a_event->eventType == RE::INPUT_EVENT_TYPE::kButton;
		}

		void OnButtonEvent(const RE::ButtonEvent* a_event) override
		{
			if (!busy || !a_event || !a_event->QJustPressed()) {
				return;
			}
			const std::string_view key{ a_event->QUserEvent().c_str() };
			if (key != "ReadyWeapon" && key != "PrimaryAttack") {
				return;
			}
			const std::scoped_lock guard{ current.lock };
			if (current.session.AskStop()) {
				REX::INFO("stop asked after {} rounds", current.session.Counted());
			}
		}
	};

	class EquipSink : public RE::BSTEventSink<RE::TESEquipEvent>
	{
		RE::BSEventNotifyControl ProcessEvent(const RE::TESEquipEvent& a_event, RE::BSTEventSource<RE::TESEquipEvent>*) override
		{
			if (a_event.equipped && a_event.actor && a_event.actor.get() == RE::PlayerCharacter::GetSingleton()) {
				equipped = true;
			}
			return RE::BSEventNotifyControl::kContinue;
		}
	};

	template <class T>
	void Install(std::uintptr_t a_table, std::size_t a_slot)
	{
		// The game's own function first: the game already runs, and a call in between would go to address 0.
		REL::Relocation<std::uintptr_t> table{ a_table };
		T::original = reinterpret_cast<const std::uintptr_t*>(table.address())[a_slot];
		table.write_vfunc(a_slot, T::Hook);
	}

	void Start()
	{
		// Two plugins counting the same rounds would both change the gun's magazine size.
		for (const auto other : { "HaBCR.dll", "BulletCountedReload.dll" }) {
			if (REX::W32::GetModuleHandleA(other)) {
				REX::ERROR("off, because {} is loaded", other);
				return;
			}
		}
		const auto player = RE::PlayerCharacter::GetSingleton();
		const auto controls = RE::PlayerControls::GetSingleton();
		if (!player || !controls) {
			REX::ERROR("off, because the game has no player yet");
			return;
		}
		LoadTubes();
		RE::BSTEventSink<GraphEvent>* const events = player;
		Install<Events>(*reinterpret_cast<const std::uintptr_t*>(events), 0x1);
		Install<UpdateAnimation>(REL::Relocation<std::uintptr_t>{ RE::PlayerCharacter::VTABLE[0] }.address(), 0x9F);

		static EquipSink equipSink;
		RE::TESEquipEvent::GetEventSource()->RegisterSink(&equipSink);

		static StopKeys               stopKeys{ controls->data };
		RE::PlayerInputHandler* const keys = &stopKeys;
		controls->handlers.insert(controls->handlers.begin(), keys);
		REX::INFO("on");
	}

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		switch (a_message->type) {
		case F4SE::MessagingInterface::kGameDataReady:
			if (static bool started = false; a_message->data && !std::exchange(started, true)) {
				Start();
			}
			break;
		case F4SE::MessagingInterface::kPreSaveGame:
			{
				const std::scoped_lock guard{ current.lock };
				current.capacity.Restore();
				break;
			}
		case F4SE::MessagingInterface::kPostSaveGame:
			{
				const std::scoped_lock guard{ current.lock };
				if (current.gun.data && current.session.Active() && current.session.GetMode() != Session::Mode::kNone && !current.capacity.Held()) {
					current.capacity.Take(&current.gun.data->ammoCapacity, current.extra);
					current.capacity.Limit(current.session.Limit());
				}
				break;
			}
		case F4SE::MessagingInterface::kPreLoadGame:
		case F4SE::MessagingInterface::kNewGame:
			{
				const std::scoped_lock guard{ current.lock };
				End("another game");
				break;
			}
		default:
			break;
		}
	}
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "ShellReload";
	a_info->version = 1;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se, {});
	return F4SE::GetMessagingInterface()->RegisterListener(OnMessage);
}
