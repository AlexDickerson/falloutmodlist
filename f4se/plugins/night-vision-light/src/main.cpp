#include "Offset.h"
#include "Rules.h"

#include "Switch.h"
#include "../include/NightVisionAPI.h"

#include <GameThread.h>
#include <RE/A/ActiveEffectList.h>
#include <Startup.h>

namespace
{
	float Read(const char* a_name, float a_default, float a_min, float a_max)
	{
		for (const auto path : { ".\\Data\\MCM\\Config\\NightVisionLight\\settings.ini", ".\\Data\\MCM\\Settings\\NightVisionLight.ini" }) {
			std::array<char, 32> text{};
			REX::W32::GetPrivateProfileStringA("Light", a_name, "", text.data(), 32, path);
			const auto end = text.data() + std::strlen(text.data());
			float value{};
			const auto result = std::from_chars(text.data(), end, value);
			if (result.ec == std::errc{} && result.ptr == end && value >= a_min && value <= a_max) {
				a_default = value;
			}
		}
		return a_default;
	}

	struct Settings
	{
		int key = Vision::Key(Read("iVisionKey", 1, 0, 8));
		bool enabled = Read("bEnabled", 1, 0, 1) != 0;
		float brightness = Read("fBrightness", 0.65f, 0.05f, 4);
		float range = Read("fRange", 1400, 200, 4000);
		float width = Read("fWidth", 120, 60, 150);
		float side = Read("fSideCm", 8, -40, 40);
		float up = Read("fUpCm", 8, 0, 40);
		bool shadows = Read("bShadows", 0, 0, 1) != 0;
		bool measure = Read("bMeasure", 0, 0, 1) != 0;
	};

	Rules::Filters Active()
	{
		Rules::Filters result;
		if (const auto tes = RE::TES::GetSingleton()) {  // UNVERIFIED: Gun Lights, TES + A0
			for (const auto& filter : tes->activeImageSpaceModifiers) {  // UNVERIFIED
				const auto form = filter ? filter->IsForm() : nullptr;  // UNVERIFIED: ImageSpaceModifierInstance
				const auto name = form && form->imageSpaceMod ? form->imageSpaceMod->GetFormEditorID() : nullptr;  // UNVERIFIED
				if (name) {
					result.Add(name, filter->flags.any(RE::ImageSpaceModifierInstance::FLAGS::kStopped));  // UNVERIFIED
				}
			}
		}
		return result;
	}

	// ID 384264 dereferences the root without a null check. Check it first.
	const RE::NiCamera* View(RE::PlayerCharacter& a_player)
	{
		const auto camera = RE::PlayerCamera::GetSingleton();  // UNVERIFIED: Console Bridge
		if (!camera || !camera->cameraRoot || !a_player.GetParentCell()) {  // UNVERIFIED
			return nullptr;
		}
		const bool first = camera->QCameraEquals(RE::CameraState::kFirstPerson) || camera->QCameraEquals(RE::CameraState::kIronSights);  // UNVERIFIED
		if (first ? !a_player.firstPersonEye : !camera->QCameraEquals(RE::CameraState::k3rdPerson)) {  // UNVERIFIED
			return nullptr;
		}
		const auto root = RE::Main::GetWorldRootNode();  // UNVERIFIED: ID 569647
		return root ? root->camera.get() : nullptr;  // UNVERIFIED: BSSceneGraph + 140
	}

	RE::NiNode* Scene()
	{
		static const REL::Relocation<RE::NiNode**> scene{ REL::ID(1327069) };  // UNVERIFIED: 30546 + 968
		return *scene;
	}

	// A single process-lifetime template. Never touch a gameplay form, including a gun's light.
	RE::TESObjectLIGH* Template()
	{
		const auto factory = RE::IFormFactory::GetFormFactories()[std::to_underlying(RE::ENUM_FORM_ID::kLIGH)];  // UNVERIFIED: 228366
		const auto form = factory ? factory->DoCreate() : nullptr;  // UNVERIFIED: LIGH factory slot 1
		return form && form->Is(RE::ENUM_FORM_ID::kLIGH) ? static_cast<RE::TESObjectLIGH*>(form) : nullptr;  // UNVERIFIED
	}

	// UNVERIFIED here: Site Markers Look uses this pick and projectile layer.
	float Probe(RE::PlayerCharacter& player, const RE::NiPoint3& eye, Offset::Vec ray, unsigned& selfHits, int& closeLayer)
	{
		const auto cell = player.GetParentCell();
		if (!cell) {
			return 0;
		}
		const RE::NiPoint3 end{ eye.x + ray.x, eye.y + ray.y, eye.z + ray.z };
		const float length = ray.Length();
		float start = 0;
		// Site Markers skips the player. Use shorter steps here so we still test
		// for a wall immediately behind the player mesh. Fail closed on repeats.
		for (int i = 0; i < 4; ++i) {
			const auto step = ray * start;
			RE::bhkPickData pick;  // UNVERIFIED
			pick.SetStartEnd({ eye.x + step.x, eye.y + step.y, eye.z + step.z }, end);  // UNVERIFIED
			pick.castQuery.m_filterData.m_collisionFilterInfo.storage = std::to_underlying(RE::COL_LAYER::kProjectile);  // UNVERIFIED
			const auto object = cell->Pick(pick);  // UNVERIFIED
			if (!pick.HasHit()) {  // UNVERIFIED
				return 1;
			}
			const float fraction = pick.GetHitFraction();  // UNVERIFIED
			if (!(fraction >= 0 && fraction <= 1)) {
				return 0;
			}
			const float hit = start + fraction * (1 - start);
			const auto layer = pick.result.hitBodyInfo.shapeCollisionFilterInfo.storage.GetCollisionLayer();  // UNVERIFIED: Site Markers Look
			if (hit * length < Offset::clearance) {
				closeLayer = static_cast<int>(layer);
			}
			if (layer != RE::COL_LAYER::kCameraSphere &&  // UNVERIFIED: layer 36 at eye during wall strafe
					(!object || RE::TESObjectREFR::FindReferenceFor3D(object) != &player)) {  // UNVERIFIED: Site Markers Look
				return hit;
			}
			++selfHits;
			start = hit + 0.5f / length;
			if (start >= 1) {
				return hit;
			}
		}
		return 0;
	}

	class Lamp
	{
	public:
		bool Lit() const { return bool(source); }

		void Remove()
		{
			if (source) {
				using RemoveFn = void(RE::NiNode*, RE::NiLight*);
				static const REL::Relocation<RemoveFn*> remove{ REL::ID(1158402) };  // UNVERIFIED: searches by source
				source->dimmer = 0;  // UNVERIFIED: also dark while removal is queued
				if (scene && scene == Scene()) {
					remove(scene, source.get());
				}
				REX::INFO("IR off");
			}
			wrapper.reset();
			source.reset();
			node.reset();
			scene = nullptr;
			reach = 0;
			scale = 0;
		}

		void Follow(RE::PlayerCharacter& player, const RE::NiCamera& a_view, const Settings& a_settings, float dt)
		{
			if (!Scene() || Scene() != scene) {
				Remove();
			}
			if (!Scene() || failed) {
				return;
			}
			if (!node) {
				scene = Scene();
				node.reset(new RE::NiNode());  // UNVERIFIED: Gun Lights detached node
			}
			// The world camera already includes player translation, even with the first-person rig at zero.
			node->local.rotate = a_view.world.rotate;  // UNVERIFIED: both point down column 0
			eye = a_view.world.translate;  // UNVERIFIED
			const auto mount = Offset::Requested(a_view.worldToCam, a_settings.side, a_settings.up);  // UNVERIFIED: Site Markers ViewOf
			const float length = mount.Length();
			hit = length > 0 ? Probe(player, eye, mount * ((length + Offset::extra) / length), selfHits, closeLayer) : 1.0f;
			minFraction = std::min(minFraction, hit);
			reach = Offset::Reach(length, hit, reach, dt);
			scale = length > 0 ? reach / length : 0;
			const auto offset = mount * scale;
			node->local.translate = RE::NiPoint3{ eye.x + offset.x, eye.y + offset.y, eye.z + offset.z };  // UNVERIFIED
			Update();
			if (!source) {
				Create(a_settings);
				if (!source || !wrapper || wrapper->light.get() != source.get() ||  // UNVERIFIED: +B8
					wrapper->IsShadowLight() != a_settings.shadows) {  // UNVERIFIED: pinned BSLight slot 03
					Remove();
					failed = true;
					REX::ERROR("no matching scene light, disabled");
					return;
				}
				wrapper->excludeFromPointLuminance = true;  // UNVERIFIED: +17E, ID 170662
				source->dimmer = a_settings.brightness;  // UNVERIFIED: +144, only after exclusion
				Update();
				REX::INFO("IR on, brightness {}, range {}, width {}, shadows {}", a_settings.brightness, a_settings.range, a_settings.width, a_settings.shadows);
			}
		}

		void Measure(RE::PlayerCharacter& a_player, const Rules::Filters& a_filters, const Settings& config)
		{
			const auto process = a_player.currentProcess;  // UNVERIFIED: +300
			const auto high = process ? process->high : nullptr;  // UNVERIFIED: +10
			const auto value = high ? high->lightLevel : -1.0f;  // UNVERIFIED: +490
			const auto pip = a_player.IsPipboyLightOn();  // UNVERIFIED: 426550
			REX::INFO("NV {} thermal {} IR {} pip {} player light {}", a_filters.night, a_filters.thermal, bool(source), pip, value);
			if (source && wrapper) {
				auto point = source->world.translate;  // UNVERIFIED
				const auto contribution = wrapper->GetLuminanceAtPoint(point, nullptr);  // UNVERIFIED: 170662
				REX::INFO("eye {} {} {} source {} {} {} radius {} dimmer {} excluded {} contribution {} offset cm right {} up {} probe fraction {} shadows {} self hits {} near layer {} min fraction {}",
					eye.x, eye.y, eye.z, point.x, point.y, point.z, source->GetRadius(), source->dimmer, wrapper->excludeFromPointLuminance, contribution,  // UNVERIFIED
					config.side * scale, config.up * scale, hit, wrapper->IsShadowLight(), selfHits, closeLayer, minFraction);  // UNVERIFIED
				selfHits = 0;
				closeLayer = -1;
				minFraction = 1;
			}
		}

	private:
		void Update()
		{
			RE::NiUpdateData update{};
			node->Update(update);  // UNVERIFIED: Gun Lights
		}

		void Create(const Settings& a_settings)
		{
			static const auto form = Template();
			if (!form) {
				return;
			}
			using Flag = RE::OBJ_LIGH::Flag;
			auto& data = form->data;  // UNVERIFIED: LIGH +148, ID 30546
			data = {};
			data.flags.set(a_settings.shadows ? Flag::kShadowSpotlight : Flag::kNonShadowSpotlight);  // UNVERIFIED
			data.radius = static_cast<std::uint32_t>(a_settings.range);  // UNVERIFIED
			data.color = 0xFFFFFF;  // UNVERIFIED
			data.fov = a_settings.width;  // UNVERIFIED
			data.fallOffExponent = 2.0f;  // UNVERIFIED
			data.nearDistance = 5.0f;  // UNVERIFIED
			data.attenScalar = 1.0f;  // UNVERIFIED
			data.attenExponent = 1.0f;  // UNVERIFIED
			form->fade = 0;  // UNVERIFIED: create dark
			using MakeFn = RE::NiLight*(RE::TESObjectLIGH*, RE::TESObjectREFR*, RE::NiNode*, bool, bool, bool, RE::NiPointer<RE::BSLight>*, float, bool);
			static const REL::Relocation<MakeFn*> make{ REL::ID(30546) };  // UNVERIFIED: argument seven receives the BSLight
			source.reset(make(form, nullptr, node.get(), true, true, false, &wrapper, 0.0f, !a_settings.shadows));
		}

		RE::NiPointer<RE::NiNode> node;
		RE::NiPointer<RE::NiLight> source;
		RE::NiPointer<RE::BSLight> wrapper;
		RE::NiNode* scene{};
		RE::NiPoint3 eye{};
		float reach{};
		float scale{};
		float hit{};
		float minFraction{ 1 };
		unsigned selfHits{};
		int closeLayer{ -1 };
		bool failed{};
	};

	// Never run NiPointer destructors after renderer shutdown.
	auto& lamp = *new Lamp;
	std::mutex gate;
	Settings* settings{};
	bool loading{};

	constexpr std::string_view menus[]{ "PauseMenu", "LoadingMenu", "MainMenu", "PipboyMenu", "Console", "DialogueMenu",
		"ContainerMenu", "BarterMenu", "WorkshopMenu", "ExamineMenu", "TerminalMenu", "VATSMenu", "FavoritesMenu", "LockpickingMenu" };

	Vision::Choice choice;
	RE::TESGlobal* control{};
	std::array<std::uint32_t, 5> sources{};
	unsigned generation{};

	void Apply()
	{
		if (control) {
			// UNVERIFIED: TESGlobal +30. The F4SE record owns persistence.
			control->value = choice.enabled ? 1.0f : 0.0f;
		}
	}

	void Resolve(RE::TESDataHandler& data)
	{
		control = data.LookupForm<RE::TESGlobal>(0x800, "IronManRiotVision.esp");
		if (control) {
			const auto name = control->GetFormEditorID();
			if (!name || std::string_view(name) != "IMWornNightVision") {
				control = nullptr;
			}
		}
		sources = {
			data.LookupFormID(0xABE, "BPDRiot.esp"), data.LookupFormID(0xAB3, "BPDRiot.esp"),
			data.LookupFormID(0x8E6, "WestTekTacticalOptics.esp"), data.LookupFormID(0x84B, "WestTekTacticalOptics.esp"),
			data.LookupFormID(0x84C, "WestTekTacticalOptics.esp")
		};
		Apply();
		REX::INFO("Worn night vision switch available {}", control != nullptr);
	}

	// A false condition can leave an inactive effect on the actor. Its source
	// still counts. Never add back an ability West Tek removed to raise the goggles.
	unsigned Worn(RE::PlayerCharacter& player, bool trace = false)
	{
		unsigned count = 0;
		if (auto list = player.GetActiveEffectList()) {  // UNVERIFIED: MagicTarget +110 slot 07
			for (const auto& effect : list->data) {  // UNVERIFIED: ActiveEffectList +00
				if (!effect || !effect->spell) {  // UNVERIFIED: ActiveEffect +48
					continue;
				}
				using Flag = RE::ActiveEffect::Flags;
				const auto flags = effect->flags;  // UNVERIFIED: +84
				const auto id = effect->spell->GetFormID();
				if (Vision::Matches(id, sources, flags.any(Flag::kDispelled) || flags.any(Flag::kWornOff))) {
					++count;
					if (trace) {
						REX::INFO("Worn source {:08X} effect {} inactive {}", id, effect->uniqueID, flags.any(Flag::kInactive));  // UNVERIFIED: +8C
					}
				}
			}
		}
		return count;
	}

	void Save(const F4SE::SerializationInterface* save)
	{
		std::scoped_lock lock{ gate };
		if (save->OpenRecord('WNVG', 1)) {
			save->WriteRecordData(static_cast<std::uint32_t>(choice.enabled));
		}
	}

	void Reset(const F4SE::SerializationInterface*)
	{
		std::scoped_lock lock{ gate };
		++generation;
		choice = {};
		Apply();
	}

	void Restore(const F4SE::SerializationInterface* save)
	{
		Vision::Choice restored;
		std::uint32_t type{}, version{}, size{}, value{};
		while (save->GetNextRecordInfo(type, version, size)) {
			if (type == 'WNVG' && version == 1 && size == sizeof(value) && save->ReadRecordData(value) == size) {
				restored.Restore(version, size, value);
			}
		}
		std::scoped_lock lock{ gate };
		choice = restored;
		Apply();
	}

	bool CanPress()
	{
		const auto ui = RE::UI::GetSingleton();
		const auto keys = RE::ControlMap::GetSingleton();
		const auto player = RE::PlayerCharacter::GetSingleton();
		const auto main = RE::Main::GetSingleton();
		return main && !main->quitGame && keys && keys->byTextEntryCount == 0 &&  // UNVERIFIED: F4SE GameInput +140
			ui && !ui->GameIsPaused() && player && !player->IsDead(false) &&
			std::ranges::none_of(menus, [&](auto name) { return ui->GetMenuOpen(name.data()); }) &&
			!ui->GetMenuOpen("MessageBoxMenu") && !ui->GetMenuOpen("BookMenu") &&
			!ui->GetMenuOpen("Workshop_CaravanMenu") && !ui->GetMenuOpen("LooksMenu") &&
			!ui->GetMenuOpen("LevelUpMenu") && !ui->GetMenuOpen("HolotapeMenu");
	}

	class KeyHandler : public RE::BSInputEventUser
	{
		bool ShouldHandleEvent(const RE::InputEvent* event) override
		{
			const auto button = event ? event->As<RE::ButtonEvent>() : nullptr;
			if (!button || button->device != RE::INPUT_DEVICE::kKeyboard || !button->idCode || !button->QJustPressed()) {
				return false;
			}
			unsigned stamp;
			{
				std::scoped_lock lock{ gate };
				if (!settings || loading || button->idCode != settings->key) {
					return false;
				}
				stamp = generation;
			}
			if (CanPress()) {
				GameThread::AddTask("worn night vision", [stamp] {
					if (!CanPress()) {
						return;
					}
					const auto player = RE::PlayerCharacter::GetSingleton();
					{
						std::scoped_lock lock{ gate };
						if (loading || stamp != generation || !player || !View(*player)) {
							return;
						}
						const auto worn = Worn(*player);
						if (settings->measure) {
							REX::INFO("Night vision key, worn effects {}, gate {}", worn, control != nullptr);
						}
						if (control && choice.Press(worn != 0)) {
							Apply();
							return;
						}
						if (worn) {
							return;
						}
					}
					RE::SendHUDMessage::ShowHUDMessage("No night vision gear worn", nullptr, false, false);
				});
			}
			return false;
		}
	};

	// The hooks go in from a loading thread while the main thread may already call these functions. The game's own
	// function has to be stored before the hook is in the table, or a call in between goes to address 0.
	template <class Hooked>
	void Install(REL::ID a_vtable, std::size_t a_slot)
	{
		REL::Relocation<std::uintptr_t> table{ a_vtable };
		Hooked::original = reinterpret_cast<const std::uintptr_t*>(table.address())[a_slot];
		table.write_vfunc(a_slot, Hooked::Hook);
	}

	struct PlayerUpdate
	{
		static void Hook(RE::PlayerCharacter* a_player, float a_delta)
		{
			original(a_player, a_delta);
			const auto ui = RE::UI::GetSingleton();
			const auto main = RE::Main::GetSingleton();  // UNVERIFIED
			const bool playing = main && !main->quitGame && ui && !ui->GameIsPaused() &&  // UNVERIFIED: Main +24
				std::ranges::none_of(menus, [&](auto name) { return ui->GetMenuOpen(name.data()); });
			std::scoped_lock lock{ gate };
			if (loading || !playing || !settings || (!settings->enabled && !settings->measure)) {
				lamp.Remove();
				return;
			}
			const auto filters = Active();
			const auto view = filters.night ? View(*a_player) : nullptr;
			if (filters.Wanted(settings->enabled, playing, view != nullptr)) {
				lamp.Follow(*a_player, *view, *settings, a_delta);
			} else {
				lamp.Remove();
			}
			static float elapsed{};
			if (settings->measure && (elapsed += a_delta) >= 1.0f) {
				elapsed = 0;
				lamp.Measure(*a_player, filters, *settings);
				const auto worn = Worn(*a_player, true);
				REX::INFO("Vision switch {} key {} worn effects {}", choice.enabled, settings->key, worn);
			}
		}
		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// Free camera can suspend PlayerUpdate entirely. Site Markers uses this same
	// receiver while the camera is detached. Only the player update can create a light.
	struct MenuInput
	{
		static void Hook(RE::BSInputEventReceiver* a_receiver, const RE::InputEvent* a_queue)
		{
			original(a_receiver, a_queue);
			std::scoped_lock lock{ gate };
			if (!lamp.Lit()) {
				return;
			}
			const auto main = RE::Main::GetSingleton();  // UNVERIFIED
			const auto ui = RE::UI::GetSingleton();
			const auto player = RE::PlayerCharacter::GetSingleton();
			if (loading || !main || main->quitGame || !ui || ui->GameIsPaused() || !player || !View(*player)) {  // UNVERIFIED: Main +24
				lamp.Remove();
			}
		}
		static inline REL::Relocation<decltype(&Hook)> original;
	};

	class MenuSink : public RE::BSTEventSink<RE::MenuOpenCloseEvent>
	{
		RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent& a_event, RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override
		{
			// Player updates stop in paused menus.
			if (a_event.opening && a_event.menuName.c_str() && std::ranges::find(menus, std::string_view{ a_event.menuName.c_str() }) != std::end(menus)) {  // UNVERIFIED
				std::scoped_lock lock{ gate };
				lamp.Remove();
			} else if (!a_event.opening && a_event.menuName == std::string_view{ "PauseMenu" }) {
				std::scoped_lock lock{ gate };
				lamp.Remove();
				++generation;
				*settings = Settings{};
			}
			return RE::BSEventNotifyControl::kContinue;
		}
	};

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		switch (a_message->type) {
		case F4SE::MessagingInterface::kGameDataReady:
			if (a_message->data && !settings) {
				static MenuSink sink;
				static Settings initial;
				const auto ui = RE::UI::GetSingleton();
				if (!ui) {
					return;
				}
				{
					std::scoped_lock lock{ gate };
					settings = &initial;
					if (const auto data = RE::TESDataHandler::GetSingleton()) {
						Resolve(*data);
					}
				}
				static KeyHandler keys;
				if (const auto controls = RE::MenuControls::GetSingleton()) {
					controls->RegisterHandler(&keys);
				}
				if (settings->measure) {
					if (const auto data = RE::TESDataHandler::GetSingleton()) {  // UNVERIFIED: Item Card Info
						const auto fix = data->LookupModByName("Flashlight Stealth Fix.esp");  // UNVERIFIED
						REX::INFO("Flashlight Stealth Fix loaded {}", fix && fix->compileIndex != 0xFF);  // UNVERIFIED
					}
				}
				Install<MenuInput>(RE::VTABLE::MenuControls[0], 0);  // UNVERIFIED: 897854 -> 12A7E90
				ui->RegisterSink(&sink);  // UNVERIFIED: Gun Lights menu sink
				Install<PlayerUpdate>(RE::PlayerCharacter::VTABLE[0], 0xCF);  // UNVERIFIED: chained player update
			}
			break;
		case F4SE::MessagingInterface::kPreLoadGame:
		case F4SE::MessagingInterface::kPostLoadGame:
		case F4SE::MessagingInterface::kNewGame:
			{
				std::scoped_lock lock{ gate };
				++generation;
				if (a_message->type == F4SE::MessagingInterface::kNewGame) {
					choice = {};
				}
				loading = a_message->type == F4SE::MessagingInterface::kPreLoadGame;
				if (!loading) {
					Apply();
				}
				lamp.Remove();
			}
			break;
		default:
			break;
		}
	}
}

extern "C" __declspec(dllexport) bool NightVisionLight_Read(NightVisionAPI::State* state)
{
	const auto player = RE::PlayerCharacter::GetSingleton();
	std::scoped_lock lock{ gate };
	if (!state || !player || loading || !settings || !control || !Worn(*player)) {
		return false;
	}
	*state = { choice.enabled, settings->key };
	return true;
}

F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "NightVisionLight";
	a_info->version = 1;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se);
	const auto save = F4SE::GetSerializationInterface();
	save->SetUniqueID('IMNV');
	save->SetSaveCallback(Save);
	save->SetLoadCallback(Restore);
	save->SetRevertCallback(Reset);
	return F4SE::GetMessagingInterface()->RegisterListener(OnMessage);
}
