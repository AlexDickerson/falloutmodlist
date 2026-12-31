#include "Body.h"
#include "Crawl.h"
#include "Hip.h"
#include "Motion.h"

#include <GameThread.h>
#include <Startup.h>

// How 1.10.163 makes a pose: hkbClipGenerator::generate (0x18AB6F0) writes the bones of an animation, each in the space of
// its parent, to the pose track of an hkbGeneratorOutput. Blending comes later, so a pose changed here blends like any other.
// CommonLibF4 doesn't have hkbGeneratorOutput. The layout below is the one Animation Fit and Slide Lock use in the game;
// it's checked before anything is written.
namespace
{
	// MCM's own layout: shipped defaults, then what the player changed. Works without MCM.
	constexpr const char* DEFAULTS_FILE{ ".\\Data\\MCM\\Config\\GunInertia\\settings.ini" };
	constexpr const char* SETTINGS_FILE{ ".\\Data\\MCM\\Settings\\GunInertia.ini" };

	float Read(const char* a_section, const char* a_name, float a_default, float a_max)
	{
		float value = a_default;
		for (const auto file : { DEFAULTS_FILE, SETTINGS_FILE }) {
			std::array<char, 32> text{};
			REX::W32::GetPrivateProfileStringA(a_section, a_name, "", text.data(), static_cast<std::uint32_t>(text.size()), file);
			const auto end = text.data() + std::strlen(text.data());
			if (end == text.data()) {
				continue;
			}
			float      number = 0.0f;
			const auto result = std::from_chars(text.data(), end, number);
			if (result.ec == std::errc{} && result.ptr == end && number >= 0.0f && number <= a_max) {
				value = number;
			} else {
				REX::WARN("[{}] {} must be a number from 0 to {}, so {} is used", a_section, a_name, a_max, value);
			}
		}
		return value;
	}

	// Used by the player's update and by F4SE's tasks, which don't overlap.
	Motion::Settings settings;
	float            crawl{ 1.0f };
	float            crawlView{ 1.0f };
	float            hold{ 0.0f };  // degrees; only for tools/game-checks, which shoots with the gun held to the left

	void LoadSettings()
	{
		settings.enabled = Read("General", "bEnabled", 1.0f, 1.0f) != 0.0f;
		settings.turning = Read("Amount", "fTurning", 100.0f, 300.0f) / 100.0f;
		settings.moving = Read("Amount", "fMoving", 100.0f, 300.0f) / 100.0f;
		settings.jumping = Read("Amount", "fJumping", 100.0f, 300.0f) / 100.0f;
		settings.aimed = Read("Amount", "fAimed", 20.0f, 100.0f) / 100.0f;
		settings.speed = std::max(Read("Feel", "fSpeed", 100.0f, 200.0f) / 100.0f, 0.25f);
		settings.bounce = Read("Feel", "fBounce", 35.0f, 100.0f) / 100.0f;
		settings.weight = Read("Feel", "fWeight", 100.0f, 200.0f) / 100.0f;
		crawl = Read("Amount", "fCrawl", 100.0f, 200.0f) / 100.0f;
		crawlView = Read("Amount", "fCrawlView", 100.0f, 200.0f) / 100.0f;
		hold = Read("Test", "fHold", 0.0f, 45.0f);
		REX::INFO("inertia: {}, turning x{:g}, moving x{:g}, jumping x{:g}, aimed x{:g}, crawl x{:g}, speed x{:g}, bounce {:g}, weight x{:g}, held {:g} degrees", settings.enabled ? "on" : "off",
			settings.turning, settings.moving, settings.jumping, settings.aimed, crawl, settings.speed, settings.bounce, settings.weight, hold);
	}

	// Animations run on other threads. Two numbers of neighboring frames may mix, which can't be seen.
	struct Shared
	{
		std::array<std::atomic<float>, 7> numbers{};
		std::array<std::atomic<float>, 3> sight{};
		std::array<std::atomic<float>, 11> crawl{};  // how much, the right wrist, the left wrist, the view
		std::atomic<bool>                 atRest{ true };

		void SetCrawl(const Crawl::Pose& a_pose)
		{
			const std::array values{ a_pose.weight, a_pose.right.x, a_pose.right.y, a_pose.right.z, a_pose.left.x, a_pose.left.y, a_pose.left.z,
				a_pose.view.x, a_pose.view.y, a_pose.view.z, a_pose.roll };
			for (std::size_t i = 0; i < values.size(); ++i) {
				crawl[i] = values[i];
			}
		}

		Crawl::Pose Crawling() const { return { crawl[0], { crawl[1], crawl[2], crawl[3] }, { crawl[4], crawl[5], crawl[6] }, { crawl[7], crawl[8], crawl[9] }, crawl[10] }; }

		void Set(const Motion::Offset& a_offset)
		{
			const std::array values{ a_offset.turnX, a_offset.turnY, a_offset.turnZ, a_offset.moveX, a_offset.moveY, a_offset.moveZ, a_offset.aimed };
			for (std::size_t i = 0; i < values.size(); ++i) {
				numbers[i] = values[i];
			}
			// Arms that move while the chest stands still must count too.
			atRest = a_offset.AtRest() && crawl[0] == 0.0f;
		}

		// How far from the camera bone the player looks when aiming with this gun and sight.
		void SetSight(const RE::NiPoint3& a_sight)
		{
			sight[0] = a_sight.x;
			sight[1] = a_sight.y;
			sight[2] = a_sight.z;
		}

		Body::Vec Sight() const { return { sight[0], sight[1], sight[2] }; }

		Motion::Offset Get() const { return { numbers[0], numbers[1], numbers[2], numbers[3], numbers[4], numbers[5], numbers[6] }; }
	};
	Shared current;

	std::atomic<bool> pipboy{ false };

	Hip::Table places;  // filled once, before any save loads, and only read after that

	void LoadPlaces()
	{
		std::ifstream file{ Hip::FILE_PATH };
		if (!file) {
			REX::WARN("{} is missing, so every gun is held where its animation has it", Hip::FILE_PATH);
			return;
		}
		const auto data = RE::TESDataHandler::GetSingleton();
		const auto broken = places.Load(file, [&](std::string_view a_plugin, std::uint32_t a_id) { return data ? data->LookupFormID(a_id, a_plugin) : 0; });
		REX::INFO("{} guns and parts with a place of their own at the hip", places.Size());
		if (broken > 0) {
			REX::ERROR("{} lines of {} can't be read", broken, Hip::FILE_PATH);
		}
	}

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

	std::string_view Text(const RE::hkStringPtr& a_text)
	{
		const auto text = a_text.data();
		return text ? text : "";
	}

	bool SameText(std::string_view a_left, std::string_view a_right)
	{
		constexpr auto lower = [](char a_char) { return a_char >= 'A' && a_char <= 'Z' ? static_cast<char>(a_char + 32) : a_char; };
		return std::ranges::equal(a_left, a_right, {}, lower, lower);
	}

	// Only the player has a first person body, one on foot and another one in power armor.
	bool IsFirstPerson(std::string_view a_graph) { return SameText(a_graph, "RootBehavior.hkb") || SameText(a_graph, "PowerArmorFirstRoot.hkb"); }

	// The bones of one skeleton that matter here.
	struct Ready
	{
		const RE::hkaSkeleton* skeleton{ nullptr };
		int                    bones{ 0 };
		int                    chest{ -1 };
		int                    fore{ -1 };
		int                    upper{ -1 };  // -1: the arms can't be bent
		int                    rightUpper{ -1 };
		int                    rightFore{ -1 };
		int                    rightHand{ -1 };
		int                    leftHand{ -1 };
		int                    weapon{ -1 };
		int                    camera{ -1 };
		Body::Fingers          fingers{};
		bool                   fist{ false };  // false: the left hand stays as the animation has it
		Body::Vec              eye;
		bool                   ok{ false };

		void Prepare(const RE::hkaSkeleton& a_skeleton, std::string_view a_graph)
		{
			skeleton = &a_skeleton;
			bones = a_skeleton.m_bones.size();
			chest = Index("Chest");
			fore = Index("LArm_ForeArm1");
			const int left = Index("LArm_Hand");
			const int gun = Index("Weapon");
			camera = Index("Camera");
			upper = Index("LArm_UpperArm");
			rightUpper = Index("RArm_UpperArm");
			rightFore = Index("RArm_ForeArm1");
			rightHand = Index("RArm_Hand");
			leftHand = left;
			weapon = gun;
			fist = true;
			for (std::size_t finger = 0; finger < fingers.size(); ++finger) {
				for (std::size_t joint = 0; joint < fingers[finger].size(); ++joint) {
					const auto name = "LArm_Finger" + std::to_string(finger + 1) + std::to_string(joint + 1);
					fingers[finger][joint] = Index(name);
					fist = fist && fingers[finger][joint] > 0;
				}
			}
			ok = chest > 0 && fore >= 0 && left >= 0 && gun >= 0 && camera >= 0 && a_skeleton.m_parentIndices.size() == bones && a_skeleton.m_referencePose.size() == bones;
			const std::span<const std::int16_t> parents{ a_skeleton.m_parentIndices.data(), ok ? static_cast<std::size_t>(bones) : 0 };
			for (int bone = 0; ok && bone < bones; ++bone) {
				ok = parents[bone] < bone && parents[bone] >= -1;
			}
			ok = ok && parents[chest] >= 0 && Body::HangsOn(parents, gun, chest) && Body::HangsOn(parents, left, chest) && !Body::HangsOn(parents, camera, chest);
			if (ok) {
				static_assert(sizeof(*a_skeleton.m_referencePose.data()) == sizeof(Body::Bone));
				const std::span rest{ reinterpret_cast<const Body::Bone*>(a_skeleton.m_referencePose.data()), static_cast<std::size_t>(bones) };
				eye = Body::Find(rest, parents, camera).place;
				for (const auto& finger : fingers) {
					for (std::size_t joint = 0; fist && joint < finger.size(); ++joint) {
						fist = Body::HangsOn(parents, finger[joint], joint == 0 ? left : finger[joint - 1]);
					}
				}
				REX::INFO("left fist: {}", fist ? "yes" : "no, the finger bones aren't as expected");
				if (upper > 0 && !(parents[camera] >= 0 && rightUpper > 0 && rightFore > 0 && rightHand > 0 && Body::HangsOn(parents, fore, upper) && Body::HangsOn(parents, left, fore) &&
									 Body::HangsOn(parents, rightFore, rightUpper) && Body::HangsOn(parents, rightHand, rightFore) && Body::HangsOn(parents, gun, rightHand))) {
					upper = -1;
				}
			}

			static std::mutex            lock;
			static std::set<std::string> told;
			const std::scoped_lock       guard{ lock };
			if (told.emplace(a_graph).second) {
				if (ok) {
					REX::INFO("{}: {} bones, moving the chest ({}), arms ({}), eye at {:.2f} {:.2f} {:.2f}", a_graph, bones, chest, upper, eye.x, eye.y, eye.z);
				} else {
					REX::ERROR("{}: the chest, arms, gun and camera of this skeleton ({} bones) don't hang together as expected; its gun isn't moved", a_graph, bones);
				}
			}
		}

		// The highest bone that gets read or written.
		int Last() const
		{
			int last = std::max({ chest, fore, upper, weapon, camera, leftHand, rightHand });
			for (const auto& finger : fingers) {
				last = std::max({ last, finger[0], finger[1], finger[2] });
			}
			return last;
		}

		int Index(std::string_view a_name) const
		{
			for (int i = 0; i < bones; ++i) {
				if (Text(skeleton->m_bones[i].m_name) == a_name) {
					return i;
				}
			}
			return -1;
		}
	};

	struct Pose
	{
		static void Hook(RE::hkbClipGenerator* a_clip, RE::hkbCharacter* const* a_context, void* a_children, Tracks** a_output, float a_ahead)
		{
			original(a_clip, a_context, a_children, a_output, a_ahead);

			if (current.atRest) {
				return;
			}
			const auto character = a_context ? *a_context : nullptr;
			if (!character || !character->m_behaviorGraph || !character->m_setup || !a_output || !*a_output) {
				return;
			}
			const auto graph = Text(character->m_behaviorGraph->m_name);
			const auto skeleton = character->m_setup->m_animationSkeleton;
			if (!skeleton || !IsFirstPerson(graph)) {
				return;
			}
			thread_local Ready ready;
			if (ready.skeleton != skeleton || ready.bones != skeleton->m_bones.size()) {
				ready.Prepare(*skeleton, graph);
			}
			const auto pose = ready.ok ? PoseOf(**a_output, ready.Last()) : std::span<Body::Bone>{};
			// An animation that only adds a movement to another one has arms of no length. The other one is moved already.
			if (pose.empty() || pose[ready.fore].place.Length() < 1.0f) {
				return;
			}
			const std::span<const std::int16_t> parents{ skeleton->m_parentIndices.data(), static_cast<std::size_t>(ready.bones) };
			if (ready.upper > 0) {
				Crawl(pose, parents, ready, current.Crawling());
			}
			Body::Shift(pose, parents, ready.chest, ready.eye, current.Sight(), current.Get());
		}

		// Both arms reach and pull, and the right hand turns the gun level and onto its side.
		static void Crawl(std::span<Body::Bone> a_pose, std::span<const std::int16_t> a_parents, const Ready& a_ready, const ::Crawl::Pose& a_crawl)
		{
			if (a_crawl.weight <= 0.0f) {
				return;
			}
			const auto at = [&](const ::Crawl::Hand& a_hand) { return a_ready.eye + Body::Vec{ a_hand.x, a_hand.y, a_hand.z }; };
			const auto gun = Body::Find(a_pose, a_parents, a_ready.weapon).turn;
			const auto held = Body::Find(a_pose, a_parents, a_ready.rightHand).turn.Inverse() * gun;  // the gun in the hand

			static std::atomic_flag told;
			if (!told.test_and_set()) {
				const auto right = Body::Find(a_pose, a_parents, a_ready.rightHand).place - a_ready.eye;
				const auto left = Body::Find(a_pose, a_parents, a_ready.leftHand).place - a_ready.eye;
				REX::INFO("crawl starts from wrists right {:.1f} {:.1f} {:.1f}, left {:.1f} {:.1f} {:.1f}, gun turn {:.2f} {:.2f} {:.2f} {:.2f}", right.x, right.y, right.z,
					left.x, left.y, left.z, gun.x, gun.y, gun.z, gun.w);
			}

			// Forward and in toward the middle, 45 degrees each. A weapon model points along forward with its top up, so the
			// right forearm and the rifle lie in one level line.
			const Body::Vec leftWay{ 0.7071f, 0.7071f, 0.0f };
			const auto      yaw = Body::Quat::Degrees({ 0.0f, 0.0f, ::Crawl::GUN_YAW });
			const auto      rightWay = yaw * Body::Vec{ 0.0f, 1.0f, 0.0f };

			const auto left = a_ready.fist ? Body::PalmDown(a_pose, a_parents, a_ready.leftHand, a_ready.fingers, leftWay)
			                               : Body::Find(a_pose, a_parents, a_ready.leftHand).turn;
			Body::Arm(a_pose, a_parents, a_ready.upper, a_ready.fore, a_ready.leftHand, at(a_crawl.left), leftWay, left, a_crawl.weight);
			if (a_ready.fist) {
				Body::LeftFist(a_pose, a_parents, a_ready.leftHand, a_ready.fingers, a_crawl.weight);
			}

			const auto right = yaw * Body::Quat::Degrees({ 0.0f, ::Crawl::GUN_ROLL, 0.0f }) * held.Inverse();
			Body::Arm(a_pose, a_parents, a_ready.rightUpper, a_ready.rightFore, a_ready.rightHand, at(a_crawl.right), rightWay, right, a_crawl.weight);

			// The view hangs on the camera bone. It only moves and tips, so the point aimed at stays.
			const float part = a_crawl.weight;
			Body::Turn(a_pose, a_parents, a_ready.camera, Body::Quat::Degrees({ 0.0f, a_crawl.roll * part, 0.0f }));
			const auto under = Body::Find(a_pose, a_parents, a_parents[a_ready.camera]).turn.Inverse();
			a_pose[a_ready.camera].place = a_pose[a_ready.camera].place + under * (Body::Vec{ a_crawl.view.x, a_crawl.view.y, a_crawl.view.z } * part);
		}

		static std::span<Body::Bone> PoseOf(Tracks& a_tracks, int a_last)
		{
			if (a_tracks.count > POSE_TRACK && a_tracks.count <= 64 && a_tracks.bytes > 0) {
				const auto& track = a_tracks.tracks[POSE_TRACK];
				if (track.elementSize == sizeof(Body::Bone) && track.count > a_last && track.count <= track.capacity && track.offset > 0 &&
					track.offset + track.count * static_cast<int>(sizeof(Body::Bone)) <= a_tracks.bytes) {
					return { reinterpret_cast<Body::Bone*>(reinterpret_cast<std::byte*>(&a_tracks) + track.offset), static_cast<std::size_t>(track.count) };
				}
			}
			static std::atomic_flag told;
			if (!told.test_and_set()) {
				REX::ERROR("the pose isn't laid out as expected; nothing is moved");
			}
			return {};
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// Thrown weapons sit in another equip index.
	const RE::BGSEquipIndex& GunIndex()
	{
		static const REL::Relocation<const RE::BGSEquipIndex*> index{ REL::ID(1148511) };
		return *index;
	}

	struct Held
	{
		RE::TESFormID gun{ 0 };  // 0: no gun
		float         weight{ 0.0f };
		RE::NiPoint3  sight;
	};

	Held EquippedGun(const RE::Actor& a_player)
	{
		const auto process = a_player.currentProcess;
		if (process && process->middleHigh) {
			const RE::BSAutoLock lock{ process->middleHigh->equippedItemsLock };
			for (const auto& equipped : process->middleHigh->equippedItems) {
				if (equipped.equipIndex.index == GunIndex().index && equipped.item.object && equipped.item.object->IsWeapon()) {
					const auto  gun = static_cast<const RE::TESObjectWEAP*>(equipped.item.object);
					const auto  instance = static_cast<const RE::TESObjectWEAP::InstanceData*>(equipped.item.instanceData.get());
					const auto& data = instance ? *instance : static_cast<const RE::TESObjectWEAP::InstanceData&>(gun->weaponData);
					return data.type.get() == RE::WEAPON_TYPE::kGun ? Held{ gun->GetFormID(), data.weight, data.zoomData ? data.zoomData->zoomData.cameraOffset : RE::NiPoint3{} } : Held{};
				}
			}
		}
		return {};
	}

	std::vector<std::uint32_t> PartsOf(const RE::Actor& a_player, RE::TESFormID a_gun)
	{
		std::vector<std::uint32_t> parts;
		const auto                 inventory = a_player.inventoryList;
		if (!inventory) {
			return parts;
		}
		const RE::BSAutoReadLock lock{ inventory->rwLock };
		for (const auto& item : inventory->data) {
			if (!item.object || item.object->GetFormID() != a_gun) {
				continue;
			}
			for (auto stack = item.stackData.get(); stack; stack = stack->nextStack.get()) {
				const auto fitted = stack->IsEquipped() && stack->extra ? stack->extra->GetByType<RE::BGSObjectInstanceExtra>() : nullptr;
				for (const auto& part : fitted ? fitted->GetIndexData() : std::span<RE::BGSMod::ObjectIndexData>{}) {
					if (!part.disabled) {
						parts.push_back(part.objectID);
					}
				}
			}
		}
		return parts;
	}

	// The place at the hip of the gun in hand. Parts can change while it stays in hand, so they are looked at again and again.
	Motion::Offset PlaceOf(const RE::Actor& a_player, RE::TESFormID a_gun, float a_seconds)
	{
		static RE::TESFormID  last{ 0 };
		static float          age{ 0.0f };
		static Motion::Offset place;
		age += a_seconds;
		if (places.Size() == 0 || (last == a_gun && age < 0.25f)) {
			return place;
		}
		const auto found = a_gun != 0 ? places.Find(a_gun, PartsOf(a_player, a_gun)) : Motion::Offset{};
		if (last != a_gun || found.moveX != place.moveX || found.moveY != place.moveY || found.moveZ != place.moveZ) {
			if (!found.AtRest() || !place.AtRest()) {
				REX::INFO("gun {:08X} at the hip: moved {:g} {:g} {:g}, turned {:g} {:g} {:g}", a_gun, found.moveX, found.moveY, found.moveZ, found.turnX, found.turnY, found.turnZ);
			}
		}
		last = a_gun;
		age = 0.0f;
		place = found;
		return place;
	}

	// Prone is optional. Its answer holds from going down until the player is up again.
	bool IsProne()
	{
		using Query = bool (*)();
		static const Query query = [] {
			const auto module = REX::W32::GetModuleHandleA("Prone.dll");
			return module ? reinterpret_cast<Query>(REX::W32::GetProcAddress(module, "Prone_BlocksThirdPerson")) : nullptr;
		}();
		return query && query();
	}

	// Each frame that the game isn't paused. Real time counts, also while the game is slowed down: the mouse isn't slowed either.
	struct PlayerUpdate
	{
		static void Hook(RE::PlayerCharacter* a_player, float a_delta)
		{
			original(a_player, a_delta);
			Follow(*a_player);
		}

		static void Follow(const RE::PlayerCharacter& a_player)
		{
			using Clock = std::chrono::steady_clock;
			static Motion::Gun              gun;
			static Crawl::Cycle             cycle;
			static Hip::Hold                hip;
			static Clock::time_point        before;
			static RE::NiPoint3             lastPlace;
			static RE::NiPoint3             lastAngle;
			static const RE::TESObjectCELL* lastCell{ nullptr };
			static RE::TESFormID            lastGun{ 0 };

			const auto now = Clock::now();
			const auto place = a_player.data.location;
			const auto angle = a_player.data.angle;

			Motion::Input input;
			input.seconds = std::chrono::duration<float>(now - std::exchange(before, now)).count();
			const auto step = place - std::exchange(lastPlace, place);
			const auto turned = angle - std::exchange(lastAngle, angle);
			const auto held = EquippedGun(a_player);
			const auto vats = RE::VATS::GetSingleton();
			current.SetSight(held.sight);

			const bool jumped = std::exchange(lastCell, a_player.parentCell) != a_player.parentCell && step.Length() > 100.0f;
			const bool other = std::exchange(lastGun, held.gun) != held.gun;
			const bool inVats = vats && vats->mode.get() != RE::VATS::VATS_MODE_ENUM::kNone;
			const bool aiming = a_player.gunState == RE::GUN_STATE::kSighted || a_player.gunState == RE::GUN_STATE::kFireSighted;
			const bool out = held.gun != 0 && a_player.weaponState != RE::WEAPON_STATE::kSheathed;
			const auto ownPlace = PlaceOf(a_player, held.gun, input.seconds);
			const auto atHip = hip.Update(out ? ownPlace : Motion::Offset{}, aiming, input.seconds);
			if (jumped || other || step.Length() > 300.0f || inVats || pipboy) {
				gun.Reset();
				cycle.Reset();
				current.SetCrawl({});
				current.Set(pipboy ? Motion::Offset{} : atHip);
				return;
			}

			if (input.seconds > 0.0f) {
				constexpr float DEGREES{ 180.0f / std::numbers::pi_v<float> };
				const float     each = 1.0f / input.seconds;
				input.turnRight = std::remainder(turned.z, 2.0f * std::numbers::pi_v<float>) * DEGREES * each;
				input.turnDown = std::remainder(turned.x, 2.0f * std::numbers::pi_v<float>) * DEGREES * each;
				const float s = std::sin(angle.z);
				const float c = std::cos(angle.z);
				input.right = (step.x * c - step.y * s) * each;
				input.forward = (step.x * s + step.y * c) * each;
				input.up = step.z * each;
			}
			const auto state = a_player.DoGetCharacterState();
			input.inAir = state == RE::IMovementState::CHARACTER_STATE::kJumping || state == RE::IMovementState::CHARACTER_STATE::kInAir;
			input.aiming = aiming;
			input.ready = held.gun != 0 && a_player.weaponState == RE::WEAPON_STATE::kDrawn;
			input.gunWeight = held.weight;
			auto offset = gun.Update(settings, input);
			if (input.ready) {
				offset.turnZ += hold;
			}
			offset = Hip::operator+(atHip, offset);

			Crawl::Input low;
			low.seconds = input.seconds;
			low.speed = std::hypot(input.right, input.forward);
			low.prone = IsProne();
			low.busy = !input.ready || aiming || a_player.gunState == RE::GUN_STATE::kFire || a_player.gunState == RE::GUN_STATE::kReloading ||
			           a_player.gunState == RE::GUN_STATE::kThrowing;
			current.SetCrawl(cycle.Update(crawl, crawlView, low));
			current.Set(offset);
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	class MenuSink : public RE::BSTEventSink<RE::MenuOpenCloseEvent>
	{
		RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent& a_event, RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override
		{
			if (a_event.menuName == std::string_view{ "PipboyMenu" }) {
				// The game stands still while the Pip-Boy is up, so its screen would stay where the gun was.
				pipboy = a_event.opening;
				if (a_event.opening) {
					current.SetCrawl({});
					current.Set({});
				}
			} else if (!a_event.opening && a_event.menuName == std::string_view{ "PauseMenu" }) {
				// MCM opens from the pause menu and saves each change right away.
				GameThread::AddTask("settings", LoadSettings);
			}
			return RE::BSEventNotifyControl::kContinue;
		}
	};

	void Start()
	{
		LoadSettings();
		LoadPlaces();
		REL::Relocation<std::uintptr_t> player{ RE::PlayerCharacter::VTABLE[0] };
		PlayerUpdate::original = player.write_vfunc(0xCF, PlayerUpdate::Hook);
		REL::Relocation<std::uintptr_t> clips{ RE::hkbClipGenerator::VTABLE[0] };
		Pose::original = clips.write_vfunc(0x17, Pose::Hook);

		static MenuSink menuSink;
		if (const auto ui = RE::UI::GetSingleton()) {
			ui->RegisterSink(&menuSink);
		}
	}

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		if (static bool started = false;
			a_message->type == F4SE::MessagingInterface::kGameDataReady && a_message->data && !std::exchange(started, true)) {
			Start();
		}
	}
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "GunInertia";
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
