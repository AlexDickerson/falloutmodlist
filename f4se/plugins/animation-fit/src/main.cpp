#include "Fit.h"
#include "Rules.h"

#include <Startup.h>

// How 1.10.163 makes a pose: hkbClipGenerator::generate (0x18AB6F0) writes the bones of an animation, each in the space of
// its parent, to the pose track of an hkbGeneratorOutput. Blending comes later, so a pose changed here blends like any other.
// CommonLibF4 doesn't have hkbGeneratorOutput. The layout below is the one known from other Havok games; it's checked before
// anything is written, and logged once.
namespace
{
	constexpr const char* RULES_FILE{ "Data\\F4SE\\Plugins\\IronMan_AnimationFit.txt" };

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

	// Filled once, before any save loads, and only read after that.
	std::vector<Rules::Gun>                              guns;
	std::unordered_map<RE::TESFormID, const Rules::Gun*> ruleByGun;

	// The rule of the gun in the player's hands. Animations run on other threads.
	std::atomic<const Rules::Gun*> current{ nullptr };

	std::string_view Text(const RE::hkStringPtr& a_text)
	{
		const auto text = a_text.data();
		return text ? text : "";
	}

	int BoneIndex(const RE::hkaSkeleton& a_skeleton, std::string_view a_name)
	{
		for (std::int32_t i = 0; i < a_skeleton.m_bones.size(); ++i) {
			if (Text(a_skeleton.m_bones[i].m_name) == a_name) {
				return i;
			}
		}
		return -1;
	}

	// A rule with the bones of one skeleton.
	struct Ready
	{
		const RE::hkaSkeleton* skeleton{ nullptr };
		const Rules::Gun*      gun{ nullptr };
		int                    weapon{ -1 };
		Fit::Arm               arm;
		std::vector<Fit::Part> parts;
		int                    last{ -1 };
		bool                   ok{ false };

		void Prepare(const RE::hkaSkeleton& a_skeleton, const Rules::Gun& a_gun)
		{
			skeleton = &a_skeleton;
			gun = &a_gun;
			parts.clear();
			weapon = BoneIndex(a_skeleton, "Weapon");
			arm = { BoneIndex(a_skeleton, "LArm_UpperArm"), BoneIndex(a_skeleton, "LArm_ForeArm1"), BoneIndex(a_skeleton, "LArm_Hand") };
			ok = weapon >= 0 && arm.upper >= 0 && arm.fore >= 0 && arm.hand >= 0;
			last = std::max({ weapon, arm.upper, arm.fore, arm.hand });
			for (const auto& part : a_gun.parts) {
				const auto bone = BoneIndex(a_skeleton, part.bone);
				if (bone < 0 || bone >= a_skeleton.m_parentIndices.size() || a_skeleton.m_parentIndices[bone] != weapon) {
					REX::ERROR("{} isn't a bone that hangs on the gun, so it's left alone", part.bone);
					continue;
				}
				parts.push_back({ bone, part.move, part.pivot, part.holds });
				last = std::max(last, bone);
			}
			// Find() walks up from any of these bones, so every parent must have a pose too.
			for (int bone = last; bone >= 0; --bone) {
				ok = ok && bone < a_skeleton.m_parentIndices.size() && a_skeleton.m_parentIndices[bone] < bone;
			}
			if (!ok) {
				REX::ERROR("this skeleton ({} bones) has no left arm or gun as expected; nothing is moved", a_skeleton.m_bones.size());
			}
		}
	};

	struct Pose
	{
		static void Hook(RE::hkbClipGenerator* a_clip, RE::hkbCharacter* const* a_context, void* a_children, Tracks** a_output, float a_ahead)
		{
			original(a_clip, a_context, a_children, a_output, a_ahead);

			const auto gun = current.load();
			const auto character = gun && a_context ? *a_context : nullptr;
			if (!character || !character->m_behaviorGraph || !character->m_setup || !a_output || !*a_output) {
				return;
			}
			// Only the player has a first person body. Power armor has a body of its own, with other arms.
			if (!Rules::SameText(Text(character->m_behaviorGraph->m_name), "RootBehavior.hkb")) {
				return;
			}
			const auto skeleton = character->m_setup->m_animationSkeleton;
			const auto name = Text(a_clip->m_animationName);
			if (!skeleton || Rules::Skips(*gun, name)) {
				return;
			}

			thread_local Ready ready;
			if (ready.skeleton != skeleton || ready.gun != gun) {
				ready.Prepare(*skeleton, *gun);
			}
			const auto pose = ready.ok ? PoseOf(**a_output, ready.last) : std::span<Fit::Bone>{};
			if (pose.empty()) {
				return;
			}
			// An animation that only adds a movement to another one has arms of no length. The other one is moved already.
			if (pose[ready.arm.fore].place.Length() < 1.0f) {
				return;
			}
			const std::span<const std::int16_t> parents{ skeleton->m_parentIndices.data(), static_cast<std::size_t>(skeleton->m_parentIndices.size()) };
			const auto off = Fit::Apply(pose, parents, ready.weapon, ready.arm, ready.parts, gun->grip, gun->turn, gun->arm);
			Tell(name, off);
		}

		static std::span<Fit::Bone> PoseOf(Tracks& a_tracks, int a_last)
		{
			static std::atomic_flag told;
			const bool              first = !told.test_and_set();
			if (first) {
				REX::INFO("tracks: {} bytes, {} tracks", a_tracks.bytes, a_tracks.count);
			}
			if (a_tracks.count <= POSE_TRACK || a_tracks.count > 64 || a_tracks.bytes <= 0) {
				if (first) {
					REX::ERROR("the pose isn't laid out as expected; nothing is moved");
				}
				return {};
			}
			const auto& track = a_tracks.tracks[POSE_TRACK];
			if (first) {
				for (int i = 0; i < std::min(a_tracks.count, 8); ++i) {
					const auto& t = a_tracks.tracks[i];
					REX::INFO("track {}: capacity {}, count {}, offset {}, element {} bytes, on {:g}, flags {}, type {}", i, t.capacity, t.count, t.offset, t.elementSize, t.onFraction, t.flags, t.type);
				}
			}
			const bool ok = track.elementSize == sizeof(Fit::Bone) && track.count > a_last && track.count <= track.capacity && track.offset > 0 &&
			                track.offset + track.count * static_cast<int>(sizeof(Fit::Bone)) <= a_tracks.bytes;
			if (!ok) {
				if (first) {
					REX::ERROR("the pose track isn't as expected; nothing is moved");
				}
				return {};
			}
			const auto bones = reinterpret_cast<Fit::Bone*>(reinterpret_cast<std::byte*>(&a_tracks) + track.offset);
			return { bones, static_cast<std::size_t>(track.count) };
		}

		// Logs each animation once, and the ones where the arm is too short.
		static void Tell(std::string_view a_name, float a_off)
		{
			static std::mutex                             lock;
			static std::unordered_map<std::string, float> worst;
			const std::scoped_lock                        guard{ lock };
			const auto [entry, isNew] = worst.try_emplace(std::string(Rules::FileName(a_name)), 0.0f);
			if (isNew) {
				REX::INFO("fitted {}", entry->first);
			}
			if (a_off > 0.5f && a_off > entry->second * 1.5f) {
				entry->second = a_off;
				REX::WARN("{}: the left hand is {:.1f} units short", entry->first, a_off);
			}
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

	// Each frame that the game isn't paused.
	struct PlayerUpdate
	{
		static void Hook(RE::PlayerCharacter* a_player, float a_delta)
		{
			original(a_player, a_delta);
			const auto found = ruleByGun.find(EquippedGun(*a_player));
			current = found != ruleByGun.end() ? found->second : nullptr;
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	void Start(RE::TESDataHandler& a_data)
	{
		std::ifstream file{ RULES_FILE };
		if (!file) {
			REX::INFO("{} is missing, so nothing is moved", RULES_FILE);
			return;
		}
		std::vector<std::string> wrong;
		guns = Rules::Read(file, wrong);
		for (const auto& line : wrong) {
			REX::WARN("line left out: {}", line);
		}
		for (const auto& gun : guns) {
			if (const auto form = a_data.LookupForm<RE::TESObjectWEAP>(gun.id, gun.plugin)) {
				ruleByGun.insert_or_assign(form->GetFormID(), &gun);
			} else {
				REX::WARN("{}|{:06X} isn't a weapon in this game", gun.plugin, gun.id);
			}
		}
		REX::INFO("{} guns with animations of another gun", ruleByGun.size());
		if (ruleByGun.empty()) {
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
	a_info->name = "AnimationFit";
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
