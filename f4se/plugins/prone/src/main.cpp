#include "Physics.h"
#include <Startup.h>
#include <RE/D/DEFAULT_OBJECT.h>
#include <RE/P/PlayerControls.h>
#include <RE/M/MissileProjectile.h>
#include <RE/T/TESHitEvent.h>

namespace
{
	using namespace Stance;
	using namespace std::literals;
	using Player = RE::PlayerCharacter;
	std::atomic<bool> locked{}, debugLog{}, reset{};
	std::atomic<unsigned> key{};
	std::atomic<float> speed{.35f}, recoil{.9f}, sway{.85f};
	std::atomic<Action> action{};
	bool (*viewReady)(){};
	State stance;
	unsigned missed{};
	Recovery recovery;
	std::atomic<bool> loadShort{}, postLoad{};
	bool checkLoad{};
	unsigned loadFrames{};
	constexpr auto record = 'IMPR';

	// Only a hint to check clearance on this save. Never serialize handles or transforms.
	void Save(const F4SE::SerializationInterface* io)
	{
		const std::uint8_t low = Physics::shortened.load();
		if (low && (!io->OpenRecord(record, 1) || !io->WriteRecordData(low)))
			REX::ERROR("Unable to save low clearance marker");
	}

	void ReadSave(const F4SE::SerializationInterface* io)
	{
		std::uint32_t type{}, version{}, length{};
		std::uint8_t low{};
		while (io->GetNextRecordInfo(type, version, length))
			if (type == record && version == 1 && length == sizeof(low) && io->ReadRecordData(low) == sizeof(low))
				loadShort = low == 1;
	}
	Physics::Controller* owner{};
	RE::TESObjectCELL* cell{};

	float Read(const char* name, float fallback, float min, float max)
	{
		for (auto path : {".\\Data\\MCM\\Config\\Prone\\settings.ini", ".\\Data\\MCM\\Settings\\Prone.ini"})
		{
			char text[32]{};
			auto length = REX::W32::GetPrivateProfileStringA("Prone", name, "", text, sizeof(text), path);
			float v{};
			auto r = std::from_chars(text, text + length, v);
			if (r.ec == std::errc{} && r.ptr == text + length && v >= min && v <= max)
				fallback = v;
		}
		return fallback;
	}

	void Load()
	{
		key = Key(static_cast<unsigned>(Read("iKey", 1, 0, 6)));
		speed = Read("fSpeed", 35, 10, 100) / 100;
		sway = 1 - Read("fSway", 15, 0, 75) / 100;
		recoil = 1 - Read("fRecoil", 10, 0, 75) / 100;
		debugLog = Read("bDebug", 0, 0, 1) != 0;
	}

	class Keys final : public RE::BSInputEventUser
	{
		bool ShouldHandleEvent(const RE::InputEvent* event) override
		{
			auto b = event ? event->As<RE::ButtonEvent>() : nullptr;
			if (b && b->device == RE::INPUT_DEVICE::kKeyboard && b->idCode && static_cast<unsigned>(b->idCode) == key &&
			    b->QJustPressed())
			{
				auto ui = RE::UI::GetSingleton();
				auto map = RE::ControlMap::GetSingleton();
				if (!ui || !map || map->byTextEntryCount || ui->GameIsPaused() || ui->GetMenuOpen("PipboyMenu"))
					return false;
				// Same mapping as Field Inventory's LogControls. Never consume a bound game action.
				auto context = map->controlMaps[std::to_underlying(RE::UserEvents::INPUT_CONTEXT_ID::kMainGameplay)];
				if (!context)
					return false;
				for (const auto& binding : context->deviceMappings[std::to_underlying(RE::INPUT_DEVICE::kKeyboard)])
				{
					if (binding.inputKey == b->idCode)
					{
						REX::WARN("Prone key is bound to {}. Choose a free key in MCM.", binding.eventID.c_str());
						return false;
					}
				}
				action = Action::toggle;
			}
			return false;
		}
	};

	template <unsigned ID, Action request> struct Button
	{
		static void Hook(RE::PlayerInputHandler* handler, const RE::ButtonEvent* button)
		{
			if (!locked || !button)
				return original(handler, button);
			if ((request == Action::crouch && !button->QPressed()) || (request == Action::jump && button->QJustPressed()))
				action = request;
			if (!button->QPressed() && request == Action::none)
				original(handler, button);
		}
		static inline REL::Relocation<decltype(&Hook)> original;
		static void Install()
		{
			REL::Relocation<std::uintptr_t> table{REL::ID(ID)};
			original = table.write_vfunc(8, Hook); // UNVERIFIED BSInputEventUser::OnButtonEvent
		}
	};

	struct Move
	{
		static void Hook(Player* p, float dt, RE::NiPoint3& move, RE::NiPoint3& turn)
		{
			original(p, dt, move, turn);
			if (locked)
			{
				move.x *= speed.load();
				move.y *= speed.load();
			}
		}
		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// Debug-only observation. A contact in the room may be a miss or one of several
	// impacts for a shot. Keep the projectile ID so callers can distinguish them.
	struct Impacts
	{
		static std::uint32_t Hook(RE::MissileProjectile* projectile, const RE::Projectile::ImpactCreation& data)
		{
			auto player = Player::GetSingleton();
			if (debugLog && player)
			{
				const auto& origin = player->GetPosition();
				const auto& hit = data.contactPoint; // UNVERIFIED ImpactCreation +00, collidee +20
				const auto& dir = projectile->movementDirection; // UNVERIFIED Projectile +180
				const auto& velocity = projectile->velocity; // UNVERIFIED Projectile +18C
				REX::INFO("impact {:08X} player {} pos {:.2f} {:.2f} {:.2f} dir {:.4f} {:.4f} {:.4f} velocity {:.1f} {:.1f} {:.1f} yaw {:.3f} low {:.2f}",
					projectile->GetFormID(), data.collidee == player, hit.x-origin.x, hit.y-origin.y, hit.z-origin.z,
					dir.x,dir.y,dir.z,velocity.x,velocity.y,velocity.z,player->GetAngleZ(),Physics::amount.load());
			}
			return original(projectile,data);
		}
		static inline REL::Relocation<decltype(&Hook)> original;
		static void Install()
		{
			REL::Relocation<std::uintptr_t> table{RE::MissileProjectile::VTABLE[0]}; // UNVERIFIED ID 1432029
			original = table.write_vfunc(0xE4, Hook); // UNVERIFIED AddImpact, FC4410
		}
	};

	struct Sight
	{
		static RE::NiPoint3* Hook(Player* p, RE::NiPoint3* result, int which)
		{
			auto out = original(p, result, which);
			const float fraction = Physics::amount;
			if (fraction > 0 && which >= 1 && which <= 4)
			{
				const auto& pos = p->GetPosition();
				if (which == 3 && Physics::haveChest)
				{
					const auto chest = Physics::chest.load();
					static REL::Relocation<float*> units{REL::Offset(0x58CEAB0)}; // UNVERIFIED scale from 0x266C7
					out->x = Blend(out->x, pos.x + chest.x, fraction);
					out->y = Blend(out->y, pos.y + chest.y, fraction);
					out->z = Blend(out->z, pos.z + BodyHeight(false, *units) / *units, fraction);
				}
				else
					out->z = Blend(out->z, pos.z + (which == 3 ? 26.f : which == 4 ? 9.f : 34.f), fraction);
			}
			return out;
		}
		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// First-person rendering uses relative coordinates. Move the entire root for the
	// downward pass, preserving the gun-to-eye relationship even during iron sights.
	std::atomic<RE::NiAVObject*> firstRoot{};
	template <unsigned ID> struct Model
	{
		static void Hook(RE::NiAVObject* node, RE::NiUpdateData* data)
		{
			if (firstRoot.load() != node)
				return original(node, data);
			const float drop = 45.5f * Physics::amount.load();
			const float z = node->local.translate.z;
			node->local.translate.z -= drop;
			original(node, data);
			node->local.translate.z = z;
		}
		static inline REL::Relocation<decltype(&Hook)> original;
		static void Install()
		{
			REL::Relocation<std::uintptr_t> table{REL::ID(ID)};
			// Other threads may update models while this runs on a loading thread. So the game's own function has to be
			// known before ours is in the table, or a call in between goes to address 0.
			original = reinterpret_cast<const std::uintptr_t*>(table.address())[0x34];
			table.write_vfunc(0x34, Hook); // UNVERIFIED NiAVObject::UpdateWorldData
		}
	};

	class Events final : public RE::BSTEventSink<RE::MenuOpenCloseEvent>, public RE::BSTEventSink<RE::TESHitEvent>
	{
		RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent& e,
		                                      RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override
		{
			if (!e.opening && e.menuName == "PauseMenu"sv)
				Load();
			if (e.opening && (e.menuName == "LoadingMenu"sv || e.menuName == "MainMenu"sv))
				reset = true;
			return RE::BSEventNotifyControl::kContinue;
		}
		RE::BSEventNotifyControl ProcessEvent(const RE::TESHitEvent& e, RE::BSTEventSource<RE::TESHitEvent>*) override
		{
			if (debugLog && e.target && e.target.get() == Player::GetSingleton())
			{
				// UNVERIFIED DamageImpactData has position at offset zero (private in CommonLib).
				if (e.usesHitData)
					REX::INFO("hit height {:.2f}, damage {:.2f}",
					          reinterpret_cast<const RE::NiPoint3A*>(&e.hitData.impactData)->z - e.target->GetPosition().z,
					          e.hitData.healthDamage);
				else
					REX::INFO("hit without a contact point");
			}
			return RE::BSEventNotifyControl::kContinue;
		}
	};

	float pending{};

	bool ToggleSneak()
	{
		auto controls = RE::PlayerControls::GetSingleton();
		return controls && controls->DoAction(RE::DEFAULT_OBJECT::kActionSneak,
		                                      RE::ActionInput::ACTIONPRIORITY::kTry); // UNVERIFIED 818081, F4A130 handler
	}

	void Finish()
	{
		pending = 0;
		firstRoot = nullptr;
		Physics::root = nullptr;
		owner = nullptr;
		cell = nullptr;
		missed = 0;
		recovery = {};
		stance = {};
		action = Action::none;
		locked = false;
	}

	bool FirstPerson(RE::PlayerCamera* camera)
	{
		return camera &&
		       (camera->QCameraEquals(RE::CameraState::kFirstPerson) || camera->QCameraEquals(RE::CameraState::kIronSights));
	}

	bool SupportedModel(Player& p)
	{
		static REL::Relocation<std::uintptr_t> fade{REL::ID(93613)}; // UNVERIFIED BSFadeNode
		return p.firstPerson3D && *reinterpret_cast<std::uintptr_t*>(p.firstPerson3D.get()) == fade.address();
	}

	void Begin(Player& p, Physics::Controller* c, bool crouched, bool resume)
	{
		stance.Enter(crouched);
		owner = c;
		cell = p.GetParentCell();
		Physics::restored = false;
		Physics::haveChest = false;
		Physics::failed = false;
		Physics::writes = 0;
		if (resume)
		{
			stance.phase = Phase::prone;
			stance.amount = 1;
			firstRoot = p.firstPerson3D.get();
			Physics::Publish(p, 1);
		}
	}

	// On the player thread, before the normal update. Protect collision even if the camera
	// has not attached yet. Only publish a low pose once the protected view is available.
	void CheckLoadedShape(Player& p)
	{
		if (++loadFrames > 120)
		{
			checkLoad = false;
			REX::WARN("No compatible proxy for low save");
			return;
		}
		auto c = Physics::Get(p);
		auto proxy = Physics::ProxyOf(c);
		if (!proxy || !p.GetParentCell() || !Physics::Compatible(*c, *proxy) || !Physics::EnsureShapes(*proxy))
			return;
		const bool clear = Physics::Clear(*proxy, Physics::Original(*c));
		if (!clear && !Physics::Set(*c, *proxy, Physics::prone))
			return;
		checkLoad = false;
		Physics::shortened = !clear || proxy->m_shape == Physics::prone || proxy->m_shape == Physics::crouch;
		if (!clear && viewReady && viewReady() && FirstPerson(RE::PlayerCamera::GetSingleton()) && SupportedModel(p) &&
		    p.Get3D(false) && p.IsSneaking() && !p.IsDead(false))
		{
			locked = true;
			Begin(p, c, true, true);
		}
		if (debugLog)
			REX::INFO("loaded low save, full clearance {} pre-update pose {}", clear, stance.Low());
	}

	void Tick(Player& p, float dt)
	{
		Physics::tracePose = false;
		auto request = action.exchange(Action::none);
		if (!locked && !pending && !Physics::shortened && request == Action::none && !debugLog)
		{
			reset = false;
			return;
		}
		auto camera = RE::PlayerCamera::GetSingleton();
		auto ui = RE::UI::GetSingleton();
		auto c = Physics::Get(p);
		auto proxy = Physics::ProxyOf(c);
		bool interrupted = reset.exchange(false) || !camera || !ui || !p.GetParentCell() || !proxy;
		const bool active = stance.Locked();
		if (active && (owner != c || cell != p.GetParentCell()))
			interrupted = true;
		if (!c || !proxy)
		{
			pending = 0;
			Physics::shortened = false;
			if (active || locked)
			{
				Physics::Publish(p, 0);
				Finish();
			}
			return;
		}
		const bool ours = proxy->m_shape && (proxy->m_shape == Physics::prone || proxy->m_shape == Physics::crouch);

		Physics::shortened = ours;
		auto state = p.AsActorState();
		const auto first = FirstPerson(camera);
		const bool pip = ui && ui->GetMenuOpen("PipboyMenu");
		const bool blocked = !ui || ui->GetMenuOpen("LoadingMenu") || ui->GetMenuOpen("VATSMenu") ||
		                     ui->GetMenuOpen("DialogueMenu") || ui->GetMenuOpen("WorkshopMenu") ||
		                     ui->GetMenuOpen("TerminalMenu") || ui->GetMenuOpen("SitWaitMenu") || ui->GetMenuOpen("MainMenu");
		const bool grounded = static_cast<int>(c->context.m_currentState) == 0; // UNVERIFIED +2C0
		const float previousAir = stance.airborne;
		const bool supported = stance.Supported(grounded, dt);
		if (debugLog && stance.Low() &&
		    ((previousAir == 0 && !grounded) || (previousAir > 0 && grounded) || (previousAir < .30f && !supported)))
			REX::INFO("ground {} unsupported {:.3f} s grace {}", grounded, grounded ? previousAir : stance.airborne, supported);
		const Constraints constraints{first || (pip && active),
		                              viewReady && viewReady(),
		                              supported,
		                              state->IsSwimming(),
		                              RE::PowerArmor::ActorInPowerArmor(p),
		                              state->GetSitSleepState() != RE::SIT_SLEEP_STATE::kNormal,
		                              p.IsDead(false),
		                              blocked};
		const bool compatible = Physics::Compatible(*c, *proxy);
		const bool allowed = !interrupted && constraints.Allowed() && compatible && p.Get3D(false) && SupportedModel(p);
		const bool sneaking = p.IsSneaking();

		if (debugLog)
		{
			static float timer{};
			timer -= dt;
			if (timer <= 0 || request != Action::none)
			{
				timer = .5f;
				Physics::tracePose = stance.phase == Phase::prone;
				RE::NiPoint3 eye{}, dir{};
				p.GetEyeVector(eye, dir, true);
				const auto cam = eye.z - p.GetPosition().z;
				Physics::Report(*c, *proxy);
				auto torso = Sight::Hook(&p, &eye, 3);
				const auto& pos = p.GetPosition();
				REX::INFO("torso sample {:.2f} {:.2f} {:.2f} yaw {:.3f}", torso->x-pos.x, torso->y-pos.y, torso->z-pos.z, p.GetAngleZ());
				REX::INFO("phase {} camera {:.2f} collision {:.3f} ground {} sneak {} allowed {} view {} scene {} compatible {}",
				          static_cast<int>(stance.phase), cam, proxy->m_aabb.max[2] - proxy->m_aabb.min[2], grounded, sneaking,
				          allowed, constraints.protectedView, p.GetCurrentScene() != nullptr, compatible);
			}
		}
		if (!active)
		{
			if (!allowed || pip || ui->GameIsPaused())
			{
				if (pending)
					Finish();
				if (ours)
					Physics::Set(*c, *proxy, Physics::Original(*c));
				return;
			}
			// A marked save or a failed exit can leave a short controller without an active stance.
			const bool resume = ours && proxy->m_shape == Physics::prone && !Physics::Clear(*proxy, Physics::Original(*c));
			if (resume)
				request = Action::toggle;
			const bool fromStanding = pending > 0;
			if (fromStanding)
			{
				pending = std::max(0.f, pending - dt);
				if (!sneaking)
				{
					if (!pending)
						Finish();
					return;
				}
				pending = 0;
			}
			else if (request != Action::toggle)
			{
				if (ours)
				{
					if (!Physics::Set(*c, *proxy, Physics::Original(*c)) && !sneaking)
						ToggleSneak();
				}
				return;
			}
			if (!Physics::EnsureShapes(*proxy))
				return;
			if (!sneaking)
			{
				locked = true;
				if (ToggleSneak())
					pending = .75f;
				else
					Finish();
				return;
			}
			locked = true;
			if (!Physics::Set(*c, *proxy, Physics::prone))
			{
				Finish();
				return;
			}
			Begin(p, c, !fromStanding, resume);
			request = Action::none;
		}
		if (stance.phase == Phase::restoring)
		{
			const bool detached = interrupted || constraints.dead || !Physics::root || Physics::root != p.Get3D(false);
			if (recovery.Done(dt, detached || Physics::restored, Physics::busy != 0))
			{
				if (!detached && !Physics::restored)
					REX::WARN("Biped sync timed out after {} frames", recovery.frames);
				Finish();
			}
			return;
		}
		const auto writes = Physics::writes.exchange(0);
		if (writes || stance.amount == 0 || pip || (ui && ui->GameIsPaused()))
			missed = 0;
		else
			++missed;
		const bool forced = !allowed || Physics::failed || missed > 10 || !p.IsSneaking() || proxy->m_shape != Physics::prone;
		const bool check = forced || request != Action::none || stance.phase == Phase::rising;
		// Said once each time, also with logging off: without it a player who stands up by themself leaves no trace.
		static bool wasForced{};
		if (forced && !std::exchange(wasForced, true))
			REX::INFO("prone ended: allowed {} view {} ground {} compatible {} sneak {} failed {} missed {} scene {}", allowed,
			          constraints.protectedView && constraints.first, supported, compatible, p.IsSneaking(), Physics::failed.load(), missed,
			          p.GetCurrentScene() != nullptr);
		else if (!forced)
			wasForced = false;
		const bool wantCrouch = request == Action::crouch || (request != Action::jump && stance.stayDown);
		auto target = !forced && wantCrouch ? Physics::crouch : Physics::Original(*c);
		const bool detached = !ours || constraints.dead || owner != c || !p.Get3D(false);
		const bool clear = !check || detached || Physics::Clear(*proxy, target);
		if (debugLog && check && (!forced || clear || Physics::tracePose))
			REX::INFO("exit clear {} forced {} body updates {}", clear, forced, writes);
		stance.Advance(dt, request, clear, forced);
		if (!stance.Low() && ours)
		{
			auto next = Physics::Original(*c);
			if (!forced && stance.stayDown && !Physics::Clear(*proxy, next))
				next = Physics::crouch;
			if (!Physics::Set(*c, *proxy, next) && !detached)
			{
				// The gap may have closed while rising. Keep both the lock and the short shape.
				stance.phase = Phase::prone;
				stance.amount = 1;
			}
		}
		firstRoot = p.firstPerson3D.get();
		if (!stance.Low())
			Physics::restored = !Physics::root;
		Physics::Publish(p, stance.Ease());
		if (!stance.Low() && !forced && !stance.stayDown && p.IsSneaking())
			ToggleSneak();
	}

	struct Update
	{
		static void Hook(Player* p, float dt)
		{
			if (postLoad.exchange(false))
			{
				Physics::amount = 0;
				Physics::shortened = false;
				Finish();
				checkLoad = loadShort.exchange(false);
				loadFrames = 0;
			}
			if (checkLoad)
				CheckLoadedShape(*p);
			original(p, dt);
			Tick(*p, dt);
		}
		static inline REL::Relocation<decltype(&Hook)> original;
	};

	void Start()
	{
		Load();
		if (auto dll = REX::W32::GetModuleHandleA("EngineFixes.dll"))
			viewReady = reinterpret_cast<decltype(viewReady)>(REX::W32::GetProcAddress(dll, "EngineFixes_ProneViewReady"));
		if (!viewReady || !viewReady())
		{
			REX::WARN("Prone disabled until Engine Fixes protects input and idle view");
			if (!viewReady)
				return;
		}
		static Events events;
		static Keys listener;
		auto controls = RE::MenuControls::GetSingleton();
		auto ui = RE::UI::GetSingleton();
		if (!controls || !ui)
			return;
		controls->RegisterHandler(&listener);
		ui->RegisterSink<RE::MenuOpenCloseEvent>(&events);
		if (auto hits = RE::TESHitEvent::GetEventSource())
			hits->RegisterSink(&events); // UNVERIFIED
		if (debugLog) Impacts::Install();
		Physics::Install();
		REL::Relocation<std::uintptr_t> table{RE::PlayerCharacter::VTABLE[0]};
		Sight::original = table.write_vfunc(0x113, Sight::Hook); // UNVERIFIED EBA5F0 target selector
		Move::original = table.write_vfunc(0x125, Move::Hook);   // UNVERIFIED same as Weapon Strength

		Model<93613>::Install(); // UNVERIFIED BSFadeNode

		Button<1226874, Action::jump>::Install();                 // UNVERIFIED JumpHandler
		Button<695055, Action::crouch>::Install();                // UNVERIFIED SneakHandler
		Button<1095200, Action::none>::Install();                 // UNVERIFIED SprintHandler
		Update::original = table.write_vfunc(0xCF, Update::Hook); // UNVERIFIED E9D530 player update
	}

	void Message(F4SE::MessagingInterface::Message* message)
	{
		using M = F4SE::MessagingInterface;
		static bool started{};
		if (message->type == M::kGameDataReady && message->data && !std::exchange(started, true))
			Start();
		if (message->type == M::kPreLoadGame || message->type == M::kNewGame)
		{
			loadShort = false;
			postLoad = message->type == M::kNewGame;
			reset = true;
		}
		if (message->type == M::kPostLoadGame)
		{
			postLoad = true;
			reset = true;
		}
	}
}

extern "C" __declspec(dllexport) bool Prone_BlocksThirdPerson()
{
	return locked.load();
}
extern "C" __declspec(dllexport) float Prone_Sway()
{
	return Stance::Blend(1, sway, Physics::amount);
}
extern "C" __declspec(dllexport) float Prone_Recoil()
{
	return Stance::Blend(1, recoil, Physics::amount);
}

F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* f4se, F4SE::PluginInfo* info)
{
	info->infoVersion = F4SE::PluginInfo::kVersion;
	info->name = "Prone";
	info->version = 1;
	return !f4se->IsEditor() && f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}
F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* f4se)
{
	if (f4se->IsEditor() || f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163)
		return false;
	Startup::Init(f4se, {});
	auto io = F4SE::GetSerializationInterface();
	if (!io)
		return false;
	io->SetUniqueID(record);
	io->SetSaveCallback(Save);
	io->SetLoadCallback(ReadSave);
	io->SetRevertCallback([](const F4SE::SerializationInterface*) { loadShort = false; });
	return F4SE::GetMessagingInterface()->RegisterListener(Message);
}
