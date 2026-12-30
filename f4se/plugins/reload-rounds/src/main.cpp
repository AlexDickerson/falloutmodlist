#include "Plan.h"
#include "Pose.h"

#include <Startup.h>

// The Model 1895's partial reload shows as many rounds going in as are missing, by jumping back within the gun mod's own animation.
//
// 1.10.163: hkbClipGenerator::update (0x18AAE20, vfunc 0x8) copies m_localTime into its animation control, advances it and
// fires the triggers between the old time and the new one. So a time written before it runs is where it goes on from, and
// what was jumped over never fires. hkbClipGenerator::generate (vfunc 0x17) then writes the pose, as in animation-fit.
namespace
{
	constexpr const char* MENU_DEFAULTS_FILE{ ".\\Data\\MCM\\Config\\ReloadRounds\\settings.ini" };
	constexpr const char* MENU_FILE{ ".\\Data\\MCM\\Settings\\ReloadRounds.ini" };
	constexpr int         POSE_TRACK{ 2 };

	struct Listed
	{
		const char*   plugin;
		RE::TESFormID id;
	};

	constexpr Listed LISTED[]{
		{ "[COD]BO6Erie.esp", 0x000001 },
	};

	std::unordered_set<RE::TESFormID> guns;  // filled once, before any save loads

	// What the player holds, written each frame and read by the animation threads.
	std::atomic<bool>      enabled{ true };
	std::atomic<bool>      held{ false };
	std::atomic<int>       missing{ 0 };

	// The one partial reload in progress.
	struct Current
	{
		std::mutex                     lock;
		const RE::hkbClipGenerator*    clip{ nullptr };
		Plan::Run                      run;
		Pose::Carry                    carry;
		const RE::hkaSkeleton*         skeleton{ nullptr };
		std::vector<bool>              isRound;
		std::size_t                    gun{ 0 };  // the Weapon bone
	} current;

	std::string_view Text(const RE::hkStringPtr& a_text)
	{
		const auto text = a_text.data();
		return text ? text : "";
	}

	bool Contains(std::string_view a_text, std::string_view a_part)
	{
		const auto lower = [](char a_c) { return a_c >= 'A' && a_c <= 'Z' ? static_cast<char>(a_c + 32) : a_c; };
		return !std::ranges::search(a_text, a_part, {}, lower, lower).empty();
	}

	// The player's own partial reload of a listed gun.
	const RE::hkbCharacter* Ours(const RE::hkbClipGenerator& a_clip, RE::hkbCharacter* const* a_context)
	{
		if (!enabled.load() || !held.load() || !a_context || !Contains(Text(a_clip.m_animationName), "reloadreserve")) {
			return nullptr;
		}
		const auto character = *a_context;
		if (!character || !character->m_behaviorGraph || !Plan::IsPlayerGraph(Text(character->m_behaviorGraph->m_name))) {
			return nullptr;
		}
		return character;
	}

	// The length of the animation a clip plays: control + 0x38 is its hkaAnimationBinding, binding + 0x18 the animation,
	// and hkaAnimation + 0x14 the duration. 0 if any is missing.
	float Duration(const RE::hkbClipGenerator& a_clip)
	{
		const auto at = [](const void* a_from, std::size_t a_offset) {
			return a_from ? *reinterpret_cast<const std::byte* const*>(static_cast<const std::byte*>(a_from) + a_offset) : nullptr;
		};
		const auto animation = at(at(a_clip.m_animationControl, 0x38), 0x18);
		return animation ? *reinterpret_cast<const float*>(animation + 0x14) : 0.0f;
	}

	struct Update
	{
		static void Hook(RE::hkbClipGenerator* a_clip, RE::hkbCharacter* const* a_context, float a_delta)
		{
			if (Ours(*a_clip, a_context)) {
				const std::scoped_lock guard{ current.lock };
				const auto duration = Duration(*a_clip);
				if (enabled.load() && Plan::Find(duration)) {
					Advance(a_clip, duration, a_delta);
				}
			}
			original(a_clip, a_context, a_delta);
		}

		static void Advance(RE::hkbClipGenerator* a_clip, float a_duration, float a_delta)
		{
			if (current.clip != a_clip) {
				current.clip = a_clip;
				current.run = {};
				current.carry.Clear();
				current.skeleton = nullptr;
			}
			const auto count = missing.load();
			const auto from = a_clip->m_localTime;
			if (const auto to = current.run.Update(a_duration, count, from, a_delta * a_clip->m_playbackSpeed)) {
				a_clip->m_localTime = *to;
				REX::INFO("{} rounds missing: {} goes from {:.2f} to {:.2f} s", count, Text(a_clip->m_animationName), from, *to);
			}
			static std::atomic_flag told;
			if (!told.test_and_set()) {
				REX::INFO("first partial reload seen: {}, {:.3f} s", Text(a_clip->m_animationName), a_duration);
			}
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	struct Track
	{
		std::int16_t capacity;
		std::int16_t count;
		std::int16_t offset;  // from the start of all tracks, in bytes
		std::int16_t elementSize;
		std::int64_t unused;
	};
	static_assert(sizeof(Track) == 0x10);

	struct Tracks
	{
		std::int32_t bytes;
		std::int32_t count;
		std::int64_t unused;
		Track        tracks[1];
	};

	// The pose in a generator's output, or nothing if it isn't laid out as expected (see animation-fit).
	std::span<Pose::Bone> PoseOf(Tracks& a_tracks)
	{
		if (a_tracks.count <= POSE_TRACK || a_tracks.count > 64 || a_tracks.bytes <= 0) {
			return {};
		}
		const auto& track = a_tracks.tracks[POSE_TRACK];
		const bool  ok = track.elementSize == sizeof(Pose::Bone) && track.count > 0 && track.count <= track.capacity && track.offset > 0 &&
		                track.offset + track.count * static_cast<int>(sizeof(Pose::Bone)) <= a_tracks.bytes;
		if (!ok) {
			return {};
		}
		const auto bones = reinterpret_cast<Pose::Bone*>(reinterpret_cast<std::byte*>(&a_tracks) + track.offset);
		return { bones, static_cast<std::size_t>(track.count) };
	}

	struct Generate
	{
		static void Hook(RE::hkbClipGenerator* a_clip, RE::hkbCharacter* const* a_context, void* a_children, Tracks** a_output, float a_ahead)
		{
			original(a_clip, a_context, a_children, a_output, a_ahead);

			const auto character = Ours(*a_clip, a_context);
			if (!character || !character->m_setup || !a_output || !*a_output) {
				return;
			}
			const std::scoped_lock guard{ current.lock };
			if (!enabled.load() || current.clip != a_clip) {
				return;
			}
			const auto             skeleton = character->m_setup->m_animationSkeleton;
			const auto             pose = PoseOf(**a_output);
			if (!skeleton || pose.empty()) {
				return;
			}
			if (current.skeleton != skeleton) {
				current.skeleton = skeleton;
				current.isRound.assign(skeleton->m_bones.size(), false);
				current.gun = std::numeric_limits<std::size_t>::max();
				for (std::int32_t i = 0; i < skeleton->m_bones.size(); ++i) {
					const auto name = Text(skeleton->m_bones[i].m_name);
					current.isRound[i] = Plan::IsRound(name);
					if (name == "Weapon") {
						current.gun = static_cast<std::size_t>(i);
					}
				}
			}
			const std::span parents{ skeleton->m_parentIndices.data(), static_cast<std::size_t>(skeleton->m_parentIndices.size()) };
			current.carry.Apply(pose, current.isRound, parents, current.gun, current.run.Jumps(), current.run.Weight());
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// Thrown weapons sit in another equip index.
	const RE::BGSEquipIndex& GunIndex()
	{
		static const REL::Relocation<const RE::BGSEquipIndex*> index{ REL::ID(1148511) };
		return *index;
	}

	// Each frame that the game isn't paused: the gun in hand and how many rounds a reload would put in.
	struct PlayerUpdate
	{
		static void Hook(RE::PlayerCharacter* a_player, float a_delta)
		{
			original(a_player, a_delta);
			if (enabled.load()) {
				Read(*a_player);
			}
		}

		static void Read(RE::PlayerCharacter& a_player)
		{
			RE::BGSObjectInstance item{ nullptr, nullptr };
			if (const auto process = a_player.currentProcess; process && process->middleHigh) {
				const RE::BSAutoLock lock{ process->middleHigh->equippedItemsLock };
				for (const auto& equipped : process->middleHigh->equippedItems) {
					if (equipped.equipIndex.index == GunIndex().index && equipped.item.object && equipped.item.object->IsWeapon()) {
						item = equipped.item;
						break;
					}
				}
			}
			const bool found = item.object && guns.contains(item.object->GetFormID());
			const auto ammo = found ? a_player.GetCurrentAmmo(GunIndex()) : nullptr;
			if (!ammo) {
				held = false;
				return;
			}
			const auto  instance = static_cast<const RE::TESObjectWEAP::InstanceData*>(item.instanceData.get());
			const auto& data = instance ? *instance : static_cast<const RE::TESObjectWEAP*>(item.object)->weaponData;
			const auto  carried = static_cast<std::int64_t>(a_player.GetInventoryObjectCount(ammo));  // includes the loaded rounds
			const auto  room = std::min<std::int64_t>(data.ammoCapacity, carried) - a_player.GetCurrentAmmoCount(GunIndex());
			missing = static_cast<int>(std::max<std::int64_t>(room, 0));
			held = true;
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// MCM's own layout: the shipped default, then what the player changed. Works without MCM.
	void LoadSettings()
	{
		const auto read = [](const char* a_file, const char* a_default) {
			std::array<char, 16> text{};
			REX::W32::GetPrivateProfileStringA("Reload", "bEnabled", a_default, text.data(), static_cast<std::uint32_t>(text.size()), a_file);
			return std::string{ text.data() };
		};
		const auto shipped = read(MENU_DEFAULTS_FILE, "1");
		const bool on = read(MENU_FILE, shipped.c_str()) != "0";
		{
			const std::scoped_lock guard{ current.lock };
			enabled = on;
			if (!on) {
				held = false;
				current.run.Cancel();
				current.carry.Clear();
			}
		}
		REX::INFO("{}", enabled.load() ? "on" : "off");
	}

	// MCM opens from the pause menu and saves each change right away.
	class MenuSink : public RE::BSTEventSink<RE::MenuOpenCloseEvent>
	{
		RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent& a_event, RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override
		{
			if (!a_event.opening && a_event.menuName == std::string_view{ "PauseMenu" }) {
				LoadSettings();
			}
			return RE::BSEventNotifyControl::kContinue;
		}
	};

	void Start(RE::TESDataHandler& a_data)
	{
		for (const auto& listed : LISTED) {
			if (const auto form = a_data.LookupForm<RE::TESObjectWEAP>(listed.id, listed.plugin)) {
				guns.insert(form->GetFormID());
			}
		}
		REX::INFO("{} guns in this game", guns.size());
		if (guns.empty()) {
			return;
		}
		LoadSettings();
		static MenuSink menuSink;
		if (const auto ui = RE::UI::GetSingleton()) {
			ui->RegisterSink(&menuSink);
		}
		REL::Relocation<std::uintptr_t> player{ RE::PlayerCharacter::VTABLE[0] };
		PlayerUpdate::original = player.write_vfunc(0xCF, PlayerUpdate::Hook);
		REL::Relocation<std::uintptr_t> clips{ RE::hkbClipGenerator::VTABLE[0] };
		Update::original = clips.write_vfunc(0x8, Update::Hook);
		Generate::original = clips.write_vfunc(0x17, Generate::Hook);
	}

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		if (static bool started = false;
			a_message->type == F4SE::MessagingInterface::kGameDataReady && a_message->data && !std::exchange(started, true)) {
			if (const auto data = RE::TESDataHandler::GetSingleton()) {
				Start(*data);
			}
		}
	}
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "ReloadRounds";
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
