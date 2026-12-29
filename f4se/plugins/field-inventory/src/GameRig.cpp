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
		constexpr float        AWAY{ 200.0f };
		// Makes the game's picture come out as the glass of the page around it.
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
		bool                         woman = false;  // whose parts are in the scene

		RE::Interface3D::Renderer* Renderer() { return RE::Interface3D::Renderer::GetByName(GameItems::RENDERER_NAME); }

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
			if (const bool female = Models::Female(); !scene || female != woman) {
				woman = female;
				loaded = false;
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

		void Hide() { GameItems::Show(nullptr); }

		// "x y w h" in parts of the screen, or nothing to hide. Answers whether the game shows it.
		void OnFigure(const char* a_text, void*)
		{
			const std::scoped_lock guard{ lock };
			std::array<float, 4>   box{};
			const bool             asked = a_text && std::sscanf(a_text, "%f %f %f %f", &box[0], &box[1], &box[2], &box[3]) == 4;
			const bool             on = REX::W32::GetPrivateProfileIntA("Trial", "iRigFigure", 1, INI_FILE) == 1;
			bool                   shows = false;
			if (asked && on && Prepare() && Arrange(box)) {
				// The middle of what shows of the figure.
				const auto middle = scene->local * RE::NiPoint3{ 0.0f, 0.0f, (HIGH + LOW) / 2 };
				const auto got = GameItems::Show(scene.get(), &BACKGROUND,
					REX::W32::GetPrivateProfileIntA("Trial", "iRigLightFront", 1, INI_FILE) == 1 ? std::addressof(middle) : nullptr);
				shows = got.shows;
				if (shows && !got.lit) {
					// No item has been drawn yet, so there is no light. In tenths.
					const auto strength = static_cast<std::int32_t>(REX::W32::GetPrivateProfileIntA("Trial", "iRigLightStrength", 45, INI_FILE)) / 10.0f;
					Renderer()->Offscreen_SetDirectionalLight(0.3f, 0.3f, { 1.0f, 0.95f, 0.86f }, strength);
				}
				REX::INFO("game rig: {} at {}{}", shows ? "shows" : "no game pictures to join", a_text, got.lit ? ", lit by the items' lights" : "");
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
