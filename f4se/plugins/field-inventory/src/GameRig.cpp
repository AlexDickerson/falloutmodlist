#include "GameRig.h"

#include "GameItems.h"
#include "GameModel.h"
#include "Models.h"
#include "PrismaUI_F4_API.h"

#include <cstdio>
#include <mutex>

namespace GameRig
{
	namespace
	{
		constexpr const char*  INI_FILE{ "Data\\F4SE\\Plugins\\FieldInventory.ini" };
		constexpr const char*  RENDERER{ "FieldInventoryRig" };
		constexpr const char*  SCREEN{ "Interface/GunModMenu/ModMenuRenderMesh.nif" };
		constexpr const char*  SCREEN_SHAPE{ "ModMenuRenderMesh:0" };
		constexpr float        SCREEN_AWAY{ 375.0f };
		constexpr float        AWAY{ 200.0f };
		constexpr RE::NiColorA BACKGROUND{ 0.0008f, 0.0049f, 0.0014f, 1.0f };
		// The part of the character that fills the place on the page, in the units of its models: from the hips to the
		// top of the helmet. panel.css places the names by the same numbers.
		constexpr float LOW{ -46.0f };
		constexpr float HIGH{ 13.5f };

		PRISMA_UI_API::IVPrismaUI11* prisma = nullptr;
		std::uint64_t                view = 0;
		std::mutex                   lock;
		RE::NiPointer<RE::NiNode>    scene;
		bool                         loaded = false;
		bool                         shown = false;  // since the last Hide

		RE::Interface3D::Renderer* Renderer() { return RE::Interface3D::Renderer::GetByName(RENDERER); }

		RE::NiPointer<RE::NiAVObject> Load(const char* a_path)
		{
			RE::BSModelDB::DBTraits::ArgsType args{};
			args.prepareAfterLoad = 1;
			args.useErrorMarker = 0;
			args.performProcess = 1;
			args.createFadeNode = 1;
			args.loadTextures = 1;
			RE::NiPointer<RE::NiNode> source;
			const auto                error = RE::BSModelDB::Demand(a_path, std::addressof(source), args);
			// Demand hands out the cached model, so the copy is what gets moved.
			RE::NiPointer<RE::NiAVObject> copy(source ? static_cast<RE::NiAVObject*>(source->Clone()) : nullptr);
			if (error != RE::BSResource::ErrorCode::kNone || !copy) {
				REX::WARN("game rig: {} didn't load (error {})", a_path, std::to_underlying(error));
				return nullptr;
			}
			return copy;
		}

		bool Prepare()
		{
			if (!Renderer()) {
				// Its own copy of the screen: the item pictures use the same file, and went blank after this renderer had
				// shown. That the two shared one screen's shader is a guess.
				const auto apart = Models::Apart(SCREEN);
				const auto screen = Load(apart.empty() ? SCREEN : apart.c_str());
				auto*      renderer = screen ? RE::Interface3D::Renderer::Create(RENDERER, RE::UI_DEPTH_PRIORITY::kStandard3DModel, 0.0f, false) : nullptr;
				if (!renderer) {
					REX::WARN("game rig: no renderer");
					return false;
				}
				screen->local.translate = { 0.0f, SCREEN_AWAY, 0.0f };
				RE::NiUpdateData data;
				screen->Update(data);
				renderer->bgmode = RE::Interface3D::BackgroundMode::kLive;
				renderer->MainScreen_SetScreenAttached3D(screen.get());
				renderer->MainScreen_RegisterGeometryRequiringFullViewport(screen.get());
				renderer->Offscreen_SetRenderTargetSize(RE::Interface3D::OffscreenMenuSize::kFullFrame);
				renderer->Offscreen_SetDisplayMode(RE::Interface3D::ScreenMode::kScreenAttached, SCREEN_SHAPE, nullptr);
				renderer->Offscreen_SetPostEffect(RE::Interface3D::PostEffect::kNone);
				renderer->Offscreen_SetBackgroundColor(BACKGROUND);
				renderer->useFullPremultAlpha = true;
				renderer->offscreen3DEnabled = true;
			}
			if (!scene) {
				scene.reset(new RE::NiNode(32));
				scene->local = RE::NiTransform::IDENTITY;
			}
			if (!loaded) {
				std::size_t count = 0;
				for (const auto& file : Models::RigStatic()) {
					if (const auto part = Load(file.c_str())) {
						scene->AttachChild(part.get(), true);
						++count;
					}
				}
				loaded = count > 0;
				REX::INFO("game rig: {} parts loaded", count);
			}
			return loaded;
		}

		// Puts the character in a place on the screen, given in parts of the screen. The camera stands at the origin,
		// looks along y, and z is up.
		bool Arrange(const std::array<float, 4>& a_box)
		{
			const auto* const renderer = Renderer();
			const auto* const camera = renderer ? renderer->nativeAspect.get() : nullptr;
			if (!camera || !(a_box[2] > 0) || !(a_box[3] > 0)) {
				return false;
			}
			const auto& seen = camera->viewFrustum;
			const float wide = seen.right - seen.left, high = seen.top - seen.bottom;
			const float across = seen.left + (0.5f + (a_box[0] + a_box[2] / 2 - 0.5f) / GameModel::STRETCH) * wide;
			const float up = seen.top - (a_box[1] + a_box[3] / 2) * high;
			const float scale = a_box[3] * high * AWAY / (HIGH - LOW);
			// Turned to face the camera, and slanted so that it is seen from the front away from the screen's middle.
			RE::NiMatrix3 turn = RE::NiMatrix3::IDENTITY;
			turn.entry[0] = { -1.0f, 0.0f, 0.0f, 0.0f };
			turn.entry[1] = { 0.0f, -1.0f, 0.0f, 0.0f };
			for (auto& column : turn.entry) {
				column.x = column.x / GameModel::STRETCH + across * column.y;
				column.z += up * column.y;
			}
			scene->local = RE::NiTransform{ turn, RE::NiPoint3{ across * AWAY, AWAY, up * AWAY - (HIGH + LOW) / 2 * scale }, scale };
			RE::NiUpdateData data;
			scene->Update(data);
			return true;
		}

		void Hide()
		{
			if (auto* const renderer = Renderer()) {
				renderer->Disable();
				renderer->Offscreen_Clear3D();
				// Given back too, in case the item pictures go blank only because it exists. It is made again when needed.
				if (REX::W32::GetPrivateProfileIntA("Trial", "iRigRelease", 1, INI_FILE) == 1) {
					renderer->Release();
				}
				if (std::exchange(shown, false)) {
					GameItems::Reset();
				}
			}
		}

		// "x y w h" in parts of the screen, or nothing to hide. Answers whether the game shows it.
		void OnFigure(const char* a_text, void*)
		{
			const std::scoped_lock guard{ lock };
			std::array<float, 4>   box{};
			const bool             asked = a_text && std::sscanf(a_text, "%f %f %f %f", &box[0], &box[1], &box[2], &box[3]) == 4;
			const bool             on = REX::W32::GetPrivateProfileIntA("Trial", "iRigFigure", 0, INI_FILE) == 1;
			bool                   shows = false;
			if (asked && on && Prepare() && Arrange(box)) {
				auto* const renderer = Renderer();
				renderer->Offscreen_Set3D(scene.get());
				// Which way of lighting the game obeys is a trial: add 1 for two lamps, 2 for the game's own setup pass,
				// 4 for one light from a direction.
				const auto how = REX::W32::GetPrivateProfileIntA("Trial", "iRigLights", 5, INI_FILE);
				renderer->Enable();
				renderer->Offscreen_ClearLights();
				if (how & 1) {
					renderer->Offscreen_AddLight({ -120.0f, 40.0f, 110.0f }, { 1.0f, 0.95f, 0.86f }, { 0.4f, 0.4f, 0.4f }, 1.6f);
					renderer->Offscreen_AddLight({ 130.0f, 80.0f, 10.0f }, { 0.75f, 0.82f, 0.9f }, { 0.1f, 0.1f, 0.1f }, 0.8f);
				}
				if (how & 2) {
					renderer->needsLightSetupOffscreen = true;
				}
				if (how & 4) {
					// In tenths, so that the light can be tried without a new build.
					const auto tenths = [](const char* a_key, int a_usual) {
						return static_cast<std::int32_t>(REX::W32::GetPrivateProfileIntA("Trial", a_key, a_usual, INI_FILE)) / 10.0f;
					};
					renderer->Offscreen_SetDirectionalLight(tenths("iRigLightAround", 3), tenths("iRigLightUp", 3), { 1.0f, 0.95f, 0.86f }, tenths("iRigLightStrength", 27));
				}
				shows = shown = true;
				REX::INFO("game rig: shows at {}", a_text);
			} else {
				Hide();
			}
			if (prisma && prisma->IsValid(view)) {
				prisma->InteropCall(view, "showGameRig", shows ? "1" : "");
			}
		}
	}

	void Bind(PRISMA_UI_API::IVPrismaUI11& a_prisma, std::uint64_t a_view)
	{
		prisma = &a_prisma;
		view = a_view;
		prisma->BindGameThreadUIEvent(a_view, "gameRigFigure", OnFigure, nullptr);
	}

	void Close()
	{
		const std::scoped_lock guard{ lock };
		if (scene) {
			Hide();
		}
	}
}
