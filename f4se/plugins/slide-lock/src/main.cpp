#include "Lock.h"

#include <Startup.h>

// How 1.10.163 makes a pose: hkbClipGenerator::generate (0x18AB6F0) writes the bones of an animation, each in the space of
// its parent, to the pose track of an hkbGeneratorOutput. Blending comes later, so a pose changed here blends like any other.
// Animation Fit uses the same function and has measured the layout below. It's checked before anything is written.
namespace
{
	constexpr const char* GUNS_FILE{ "Data\\F4SE\\Plugins\\IronMan_SlideLock.txt" };

	struct Track
	{
		std::int16_t capacity;
		std::int16_t count;
		std::int16_t offset;  // from the start of all tracks, in bytes
		std::int16_t elementSize;
		float        onFraction;
		std::int8_t  flags;
		std::int8_t  type;
		std::int16_t pad;
	};
	static_assert(sizeof(Track) == 0x10);

	struct Tracks
	{
		std::int32_t bytes;
		std::int32_t count;
		std::int64_t unused;
		Track        tracks[1];
	};

	constexpr int POSE_TRACK{ 2 };

	// The place of a bone in the space of its parent.
	struct Bone
	{
		Lock::Vec place;
		float     unused;
		float     turn[4];
		float     scale[4];
	};
	static_assert(sizeof(Bone) == 0x30);

	// Filled once, before any save loads, and only read after that.
	std::vector<Lock::Gun>                              guns;
	std::unordered_map<RE::TESFormID, const Lock::Gun*> gunByForm;

	// The gun in the player's hands. Animations run on other threads.
	struct Shared
	{
		std::atomic<const Lock::Gun*> gun{ nullptr };  // null if it isn't in the list
		std::atomic<float>            hold{ 0.0f };    // how far back its slide has to be at least
		std::atomic<float>            fired{ 0.0f };   // how far back the last shot's animation has it
		std::atomic<bool>             reload{ false };  // a reload has played since the last frame
	};
	Shared current;
	std::atomic<RE::TESFormID> tracing{ 0 };

	std::string_view Text(const RE::hkStringPtr& a_text)
	{
		const auto text = a_text.data();
		return text ? text : "";
	}

	std::string Lower(std::string_view a_text)
	{
		std::string text{ a_text };
		std::ranges::transform(text, text.begin(), [](char a_char) { return a_char >= 'A' && a_char <= 'Z' ? static_cast<char>(a_char + 32) : a_char; });
		return text;
	}

	// The bones of one skeleton that matter here.
	struct Bones
	{
		const RE::hkaSkeleton* skeleton{ nullptr };
		std::int32_t           count{ 0 };
		std::array<int, Lock::BONES.size()> parts{};  // -1 if the skeleton has none
		int                    foreArm{ -1 };
		bool                   ok{ false };

		void Find(const RE::hkaSkeleton& a_skeleton)
		{
			skeleton = &a_skeleton;
			count = a_skeleton.m_bones.size();
			ok = false;
			const auto index = [&](std::string_view a_name) {
				for (std::int32_t i = 0; i < a_skeleton.m_bones.size(); ++i) {
					if (Text(a_skeleton.m_bones[i].m_name) == a_name) {
						return i;
					}
				}
				return -1;
			};
			std::ranges::transform(Lock::BONES, parts.begin(), index);
			const auto slide = parts[0];
			foreArm = index("LArm_ForeArm1");
			ok = slide >= 0 && foreArm >= 0 && slide < a_skeleton.m_parentIndices.size() && a_skeleton.m_parentIndices[slide] == index("Weapon");
			if (slide < 0) {
				return;  // some creatures' graphs have the same name
			}
			if (static std::atomic_flag told; !told.test_and_set()) {
				if (ok) {
					REX::INFO("the slide is bone {} of {}", slide, a_skeleton.m_bones.size());
				} else {
					REX::ERROR("this skeleton ({} bones) isn't as expected; nothing is held", a_skeleton.m_bones.size());
				}
			}
		}
	};

	// The skeletons are looked at once each: animations of the player and of others with a graph of the same name take turns.
	const Bones& BonesOf(const RE::hkaSkeleton& a_skeleton)
	{
		thread_local std::array<Bones, 8> known;
		thread_local std::size_t          next = 0;
		for (const auto& bones : known) {
			// Another skeleton can have taken the place of one that is gone.
			if (bones.skeleton == &a_skeleton && bones.count == a_skeleton.m_bones.size() &&
				(!bones.ok || Text(a_skeleton.m_bones[bones.parts[0]].m_name) == Lock::BONES[0])) {
				return bones;
			}
		}
		auto& bones = known[next++ % known.size()];
		bones.Find(a_skeleton);
		return bones;
	}

	struct Pose
	{
		static void Hook(RE::hkbClipGenerator* a_clip, RE::hkbCharacter* const* a_context, void* a_children, Tracks** a_output, float a_ahead)
		{
			original(a_clip, a_context, a_children, a_output, a_ahead);

			const auto gun = current.gun.load();
			const auto trace = tracing.load();
			const auto character = (gun || trace) && a_context ? *a_context : nullptr;
			if (!character || !character->m_behaviorGraph || !character->m_setup || !a_output || !*a_output) {
				return;
			}
			// Only the player has a first person body. Power armor has a body of its own.
			const auto skeleton = character->m_setup->m_animationSkeleton;
			if (!skeleton || Lower(Text(character->m_behaviorGraph->m_name)) != "rootbehavior.hkb") {
				return;
			}
			const auto& bones = BonesOf(*skeleton);
			const auto  pose = bones.ok ? PoseOf(**a_output, std::max(std::ranges::max(bones.parts), bones.foreArm)) : nullptr;
			// An animation that only adds a movement to another one has arms of no length. The other one is handled already.
			if (!pose || pose[bones.foreArm].place.Length() < 1.0f) {
				return;
			}
			const auto path = Lower(Text(a_clip->m_animationName));
			const auto name = std::string_view{ path }.substr(path.find_last_of("\\/") + 1);
			if (trace && bones.parts[1] >= 0 && (name.starts_with("wpnfire") || name.contains("reload") || name.contains("charge"))) {
				const auto& q = pose[bones.parts[1]].turn;
				REX::INFO("clip {:08X} {} {:.3f} X {:.2f}", trace, name, a_clip->m_localTime, 114.59156f * std::atan2(q[0], q[3]));
			}
			if (!gun) {
				return;
			}
			if (name.contains("reload")) {
				current.reload = true;
			}
			if (gun->hammer) {
				const auto bone = bones.parts[gun->hammer->bone];
				if (bone >= 0 && Lock::HoldHammer(*gun, current.hold.load() > 0.0f, name, a_clip->m_localTime)) {
					std::ranges::copy(gun->hammer->forward, pose[bone].turn);
					if (gun->hammer->position) {
						pose[bone].place = *gun->hammer->position;
					}
				}
				return;
			}
			const bool shown = Lock::Shows(*gun, name, a_clip->m_localTime);
			for (const auto& part : gun->parts) {
				const auto bone = bones.parts[part.bone];
				const auto share = bone >= 0 ? Lock::Share(part, pose[bone].place) : std::nullopt;
				if (!share) {
					continue;
				}
				if (&part == &gun->parts.front() && name.starts_with("wpnfire")) {
					current.fired = *share;
				}
				if (const float hold = current.hold; *share < hold && !shown) {
					pose[bone].place = pose[bone].place + part.back * (hold - *share);
				}
			}
		}

		static Bone* PoseOf(Tracks& a_tracks, int a_last)
		{
			const auto& track = a_tracks.tracks[POSE_TRACK];
			const bool  ok = a_tracks.count > POSE_TRACK && a_tracks.count <= 64 && a_tracks.bytes > 0 && track.elementSize == sizeof(Bone) &&
			                track.count > a_last && track.count <= track.capacity && track.offset > 0 &&
			                track.offset + track.count * static_cast<int>(sizeof(Bone)) <= a_tracks.bytes;
			if (!ok) {
				if (static std::atomic_flag told; !told.test_and_set()) {
					REX::ERROR("a pose isn't laid out as expected; it's left alone");
				}
				return nullptr;
			}
			return reinterpret_cast<Bone*>(reinterpret_cast<std::byte*>(&a_tracks) + track.offset);
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// Thrown weapons sit in another equip index.
	const RE::BGSEquipIndex& GunIndex()
	{
		static const REL::Relocation<const RE::BGSEquipIndex*> index{ REL::ID(1148511) };
		return *index;
	}

	RE::TESFormID EquippedGun(const RE::Actor& a_player)
	{
		const auto process = a_player.currentProcess;
		if (process && process->middleHigh) {
			const RE::BSAutoLock lock{ process->middleHigh->equippedItemsLock };
			for (const auto& equipped : process->middleHigh->equippedItems) {
				if (equipped.equipIndex.index == GunIndex().index && equipped.item.object && equipped.item.object->IsWeapon()) {
					return equipped.item.object->GetFormID();
				}
			}
		}
		return 0;
	}

	// Hides parts of the gun's model in first person, or shows them again. The model can be built anew at any time.
	// The game keeps one spelling of each name, so "ammo" can arrive as "Ammo".
	void Hide(const RE::PlayerCharacter& a_player, const std::vector<std::string>& a_names, bool a_hide)
	{
		RE::BSVisit::TraverseScenegraphObjects(a_player.Get3D(true), [&](RE::NiAVObject* a_object) {
			if (const char* name = a_object->name.c_str(); name && a_object->GetAppCulled() != a_hide && std::ranges::any_of(a_names, [&](const auto& a_name) { return _stricmp(a_name.c_str(), name) == 0; })) {
				a_object->SetAppCulled(a_hide);
			}
			return RE::BSVisitControl::kContinue;
		});
	}

	// Same read lock and active object indices as Console Bridge's GunParts. Recheck
	// each frame because a part can change without changing the weapon form.
	bool Applies(const RE::PlayerCharacter& a_player, RE::TESFormID a_id, const Lock::Gun& a_rule)
	{
		if (a_rule.magazines.empty() && a_rule.selectors.empty()) {
			return true;
		}
		const auto inventory = a_player.inventoryList;
		if (!inventory) {
			return false;
		}
		const RE::BSAutoReadLock lock{ inventory->rwLock };
		for (const auto& item : inventory->data) {
			if (!item.object || item.object->GetFormID() != a_id) {
				continue;
			}
			for (auto stack = item.stackData.get(); stack; stack = stack->nextStack.get()) {
				const auto mods = stack->IsEquipped() && stack->extra ? stack->extra->GetByType<RE::BGSObjectInstanceExtra>() : nullptr;
				if (mods && Lock::Matches(a_rule, [&](std::uint32_t id) {
						return std::ranges::any_of(mods->GetIndexData(), [id](const auto& part) {
							return !part.disabled && part.objectID == id;
						});
					})) {
					return true;
				}
			}
		}
		return false;
	}

	// Optional server measurement. Read the blended first-person bone even for unlisted guns.
	// The test overlay opts in. No pose, equipment or game state is changed here.
	void TraceBolt(const RE::PlayerCharacter& a_player, RE::TESFormID a_id, float a_delta)
	{
		static const bool enabled = std::ifstream{ "Data\\F4SE\\Plugins\\SlideLockTrace.txt" }.good();
		if (enabled) {
			tracing = a_id;
		}
		if (!enabled || !a_id) {
			return;
		}
		static float elapsed = 0.0f;
		elapsed += a_delta;
		const auto body = a_player.firstPerson3D.get();
		const auto bolt = body ? body->GetObjectByName("WeaponBolt") : nullptr;
		if (!body) {
			return;
		}
		const auto angle = [&](const char* name) {
			const auto node = body->GetObjectByName(name);
			if (!node) {
				return -999.0f;
			}
			const auto& yAxis = node->local.rotate[1];
			return 57.29578f * std::atan2(yAxis.z, yAxis.y);
		};
		static float previous = 0.0f;
		static float previousX = 0.0f;
		static float previousLever = 0.0f;
		static float clock = 0.0f;
		clock += a_delta;
		const float y = bolt ? bolt->local.translate.y : -999.0f;
		const float x = angle("WeaponExtra1");
		const float lever = angle("WeaponExtra3");
		if (elapsed >= 0.1f || std::abs(previous - y) >= 0.05f || std::abs(previousX - x) >= 0.2f || std::abs(previousLever - lever) >= 0.2f) {
			REX::INFO("bolt {:08X} loaded {} Y {:.4f} X {:.2f} lever {:.2f} time {:.3f}", a_id, a_player.GetCurrentAmmoCount(GunIndex()), y, x, lever, clock);
			elapsed = 0.0f;
			const auto extra = body->GetObjectByName("WeaponExtra3");
			if (extra) {
				const auto& pos = extra->local.translate;
				REX::INFO("extra3 {:.3f} {:.3f} {:.3f}", pos.x, pos.y, pos.z);
			}
			REX::INFO("bolt angle {:.2f}", angle("WeaponBolt"));
			previous = y;
			previousX = x;
			previousLever = lever;
		}
	}

	struct PlayerUpdate
	{
		static void Hook(RE::PlayerCharacter* a_player, float a_delta)
		{
			original(a_player, a_delta);

			static Lock::Hold hold;
			const auto        id = EquippedGun(*a_player);
			TraceBolt(*a_player, id, a_delta);
			const auto        found = gunByForm.find(id);
			const bool        listed = found != gunByForm.end() && Applies(*a_player, id, *found->second);
			const bool        empty = listed && a_player->GetCurrentAmmoCount(GunIndex()) == 0;
			const bool        hammer = listed && found->second->hammer.has_value();
			// A hammer falls on firing. It need not wait for a slide to reach its lock.
			const float slide = hold.Update(listed && !hammer ? id : 0, empty, current.fired, a_delta);
			const float share = hammer && empty ? 1.0f : slide;
			current.hold = share;
			current.gun = listed ? found->second : nullptr;

			static bool locked = false;
			if (const bool now = share >= 1.0f; std::exchange(locked, now) != now) {
				REX::INFO("gun {:08X}: part {}", id, now ? "locked" : "released");
			}

			// A reload hides and shows the rounds itself, and brings new ones before the gun counts as loaded.
			constexpr float RELOAD_OVER{ 0.1f };
			static float    sinceReload = RELOAD_OVER;
			sinceReload = current.reload.exchange(false) ? 0.0f : sinceReload + a_delta;

			static const Lock::Gun* hidden = nullptr;
			const auto              hide = locked && sinceReload >= RELOAD_OVER && !found->second->hidden.empty() ? found->second : nullptr;
			if (const auto before = std::exchange(hidden, hide); before && before != hide) {
				Hide(*a_player, before->hidden, false);
			}
			if (hide) {
				Hide(*a_player, hide->hidden, true);
			}
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	void Start(RE::TESDataHandler& a_data)
	{
		std::ifstream file{ GUNS_FILE };
		if (!file) {
			REX::WARN("{} is missing, so no slide is held", GUNS_FILE);
			return;
		}
		std::vector<std::string> wrong;
		guns = Lock::Read(file, wrong);
		for (const auto& line : wrong) {
			REX::WARN("line left out: {}", line);
		}
		std::size_t missing = 0;
		const auto resolve = [&](auto& group) {
			for (auto& part : group) {
				const auto mod = a_data.LookupForm<RE::BGSMod::Attachment::Mod>(part.id, part.plugin);
				// Keep missing entries in the group. An empty group would match every build.
				part.id = mod ? mod->GetFormID() : 0;
			}
		};
		for (auto& gun : guns) {
			resolve(gun.magazines);
			resolve(gun.selectors);
			if (const auto form = a_data.LookupForm<RE::TESObjectWEAP>(gun.id, gun.plugin)) {
				gunByForm.insert_or_assign(form->GetFormID(), &gun);
			} else {
				++missing;  // its mod isn't in this list
			}
		}
		REX::INFO("{} guns lock their slide, {} more aren't in this game", gunByForm.size(), missing);
		if (gunByForm.empty()) {
			return;
		}
		REL::Relocation<std::uintptr_t> player{ RE::PlayerCharacter::VTABLE[0] };
		PlayerUpdate::original = player.write_vfunc(0xCF, PlayerUpdate::Hook);
		REL::Relocation<std::uintptr_t> clips{ RE::hkbClipGenerator::VTABLE[0] };
		Pose::original = clips.write_vfunc(0x17, Pose::Hook);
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
	a_info->name = "SlideLock";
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
