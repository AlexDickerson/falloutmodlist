#include "GameGun.h"

#include <DirectXPackedVector.h>

#include <atomic>
#include <charconv>
#include <chrono>
#include <mutex>

// The PrismaUI header brings in Windows.h. Without this its ERROR macro breaks REX::ERROR.
#define NOGDI
#include "PrismaUI_F4_API.h"
// NiFrustum has members of these names.
#undef near
#undef far

namespace GameGun
{
	namespace
	{
		using Clock = std::chrono::steady_clock;
		using Vertex = RE::BSGraphics::Vertex;

		constexpr const char* INI_FILE{ ".\\Data\\F4SE\\Plugins\\FieldInventory.ini" };
		constexpr const char* RENDERER{ "WorkbenchItem3D" };
		constexpr float       ALONG{ 0.9f };    // how much of the box a gun may fill, as in models.js
		constexpr float       ACROSS{ 0.86f };
		constexpr int         FRAMES{ 120 };    // to average the frame rate over

		struct Box
		{
			RE::NiPoint3 low{ 1e30f, 1e30f, 1e30f };
			RE::NiPoint3 high{ -1e30f, -1e30f, -1e30f };

			void Add(const RE::NiPoint3& a_point)
			{
				low = { (std::min)(low.x, a_point.x), (std::min)(low.y, a_point.y), (std::min)(low.z, a_point.z) };
				high = { (std::max)(high.x, a_point.x), (std::max)(high.y, a_point.y), (std::max)(high.z, a_point.z) };
			}
			bool Empty() const { return low.x > high.x; }
		};

		// How the page's box shows a gun. Parts being tried keep it as long as they fit in.
		struct Fit
		{
			RE::NiMatrix3 turn;
			RE::NiPoint3  middle;
			float         scale{ 0 };
			float         away{ 0 };  // from the camera to the middle
		};

		PRISMA_UI_API::IVPrismaUI11* prisma{ nullptr };
		PrismaView                   view{ 0 };

		std::mutex               lock;  // for all below
		bool                     installed{ false };
		bool                     open{ false };
		bool                     on{ false };  // the game's picture shows
		int                      setting{ 0 };
		int                      effect{ -1 };
		bool                     background{ true };
		bool                     muzzleLeft{ false };
		std::array<float, 4>     hole{};      // left, top, width and height, in parts of the screen
		float                    distance{ 0 };  // where the game had put the model
		std::optional<Fit>       fit;
		RE::NiPointer<RE::NiAVObject> placed;
		RE::NiTransform          wanted;
		std::optional<RE::NiColorA> oldColor;
		std::optional<RE::Interface3D::PostEffect> oldEffect;
		std::optional<Clock::time_point> asked;
		std::string              askedFor;

		std::atomic<bool> watching{ false };

		using PlaceModel = void(RE::Inventory3DManager*, RE::BaseLoadedInventoryModel*, float);
		PlaceModel* placeModel{ nullptr };

		using Draw = void(RE::Interface3D::Renderer*);
		Draw* draw{ nullptr };

		float Since(Clock::time_point a_time) { return std::chrono::duration<float, std::milli>(Clock::now() - a_time).count(); }

		RE::Interface3D::Renderer* Renderer() { return RE::Interface3D::Renderer::GetByName(RENDERER); }

		// The corners of a sphere's box, for shapes whose points can't be read.
		void AddSphere(Box& a_box, const RE::NiTransform& a_to, const RE::NiBound& a_bound)
		{
			for (int corner = 0; corner < 8; ++corner) {
				const auto side = [&](int a_bit) { return corner & a_bit ? a_bound.fRadius : -a_bound.fRadius; };
				a_box.Add(a_to * (a_bound.center + RE::NiPoint3{ side(1), side(2), side(4) }));
			}
		}

		void AddShape(Box& a_box, const RE::NiTransform& a_to, RE::BSTriShape& a_shape)
		{
			auto* const buffers = static_cast<RE::BSGraphics::TriShape*>(a_shape.rendererData);
			const auto* data = buffers && buffers->vertexBuffer ? static_cast<const std::uint8_t*>(buffers->vertexBuffer->data) : nullptr;
			const auto& bound = a_shape.modelBound;
			if (data && !a_shape.skinInstance && a_shape.type != std::to_underlying(RE::BSGeometry::Type::kDynamicTriShape)) {
				auto       desc = buffers->vertexDesc;
				const auto stride = desc.GetSize();
				const bool full = desc.HasFlag(Vertex::VF_FULLPREC);
				Box        box;
				bool       sane = stride >= (full ? 12u : 6u);
				for (std::uint32_t i = 0; sane && i < a_shape.numVertices; ++i) {
					RE::NiPoint3 point;
					if (full) {
						std::memcpy(&point, data + i * stride, sizeof(point));
					} else {
						std::array<std::uint16_t, 3> half;
						std::memcpy(half.data(), data + i * stride, sizeof(half));
						point = { DirectX::PackedVector::XMConvertHalfToFloat(half[0]), DirectX::PackedVector::XMConvertHalfToFloat(half[1]), DirectX::PackedVector::XMConvertHalfToFloat(half[2]) };
					}
					const auto from = point - bound.center;
					// False also for what isn't a number.
					sane = std::sqrt(from.x * from.x + from.y * from.y + from.z * from.z) <= bound.fRadius * 1.1f + 0.1f;
					box.Add(a_to * point);
				}
				if (sane && !box.Empty()) {
					a_box.Add(box.low);
					a_box.Add(box.high);
					return;
				}
			}
			AddSphere(a_box, a_to, bound);
		}

		// What shows of a_object and below, as seen from a_root.
		void Measure(Box& a_box, const RE::NiTransform& a_root, RE::NiAVObject& a_object)
		{
			if (a_object.GetAppCulled()) {
				return;
			}
			if (auto* const shape = a_object.IsTriShape()) {
				const auto* const shader = shape->properties[1].get();
				const bool        light = shader && std::string_view{ shader->GetRTTI()->name }.starts_with("BSEffect");  // laser beams, glows
				if (!light && shape->numVertices > 0 && shape->modelBound.fRadius > 0) {
					AddShape(a_box, a_root * shape->world, *shape);
				}
			} else if (auto* const node = a_object.IsNode()) {
				for (const auto& child : node->GetChildren()) {
					if (child) {
						Measure(a_box, a_root, *child);
					}
				}
			}
		}

		// Turns the longest side across the picture and the thinnest away from it, as Parts::Framed does.
		RE::NiMatrix3 Flat(const Box& a_box)
		{
			const auto        size = a_box.high - a_box.low;
			const std::array  e{ size.x, size.y, size.z };
			const std::size_t longest = e[0] >= e[1] && e[0] >= e[2] ? 0 : (e[1] >= e[2] ? 1 : 2);
			std::size_t       thinnest = e[0] <= e[1] && e[0] <= e[2] ? 0 : (e[1] <= e[2] ? 1 : 2);
			if (thinnest == longest) {
				thinnest = (longest + 1) % 3;
			}
			const float   way = muzzleLeft ? -1.0f : 1.0f;
			RE::NiMatrix3 turn = RE::NiMatrix3::ZERO;
			turn.entry[longest].x = way;
			turn.entry[thinnest].y = ((thinnest + 3 - longest) % 3 == 1 ? 1.0f : -1.0f) * way;  // never mirrored
			turn.entry[3 - longest - thinnest].z = 1.0f;
			return turn;
		}

		// How much of the camera's view the hole is, at a distance of 1.
		struct Window
		{
			float across, up, width, height;
		};
		Window Seen(const RE::NiFrustum& a_view)
		{
			const float wide = a_view.right - a_view.left, high = a_view.top - a_view.bottom;
			return { a_view.left + (hole[0] + hole[2] / 2) * wide, a_view.top - (hole[1] + hole[3] / 2) * high, hole[2] * wide, hole[3] * high };
		}

		bool Fits(const Fit& a_fit, const Box& a_box, const Window& a_window)
		{
			for (int corner = 0; corner < 8; ++corner) {
				const RE::NiPoint3 point{ corner & 1 ? a_box.high.x : a_box.low.x, corner & 2 ? a_box.high.y : a_box.low.y, corner & 4 ? a_box.high.z : a_box.low.z };
				const auto         at = (a_fit.turn * (point - a_fit.middle)) * a_fit.scale;
				const float        depth = a_fit.away + at.y;
				if (depth <= 0 || std::abs(at.x) / depth > a_window.width / 2 || std::abs(at.z) / depth > a_window.height / 2) {
					return false;
				}
			}
			return true;
		}

		// Puts the model into the hole. With the lock held.
		void Place(RE::NiAVObject& a_model)
		{
			const auto started = Clock::now();
			auto* const renderer = Renderer();
			const auto* const camera = renderer ? (renderer->useLongRangeCamera ? renderer->nativeAspectLongRange : renderer->nativeAspect).get() : nullptr;
			if (!camera || hole[2] <= 0 || hole[3] <= 0 || distance <= 0) {
				return;
			}
			const auto window = Seen(camera->viewFrustum);
			Box        box;
			Measure(box, a_model.world.Invert(), a_model);
			if (box.Empty() || !(window.width > 0) || !(window.height > 0)) {
				REX::WARN("game gun: nothing to measure, so it stays where the game put it");
				return;
			}
			const bool kept = fit && Fits(*fit, box, window);
			if (!kept) {
				Fit next;
				next.turn = Flat(box);
				next.middle = (box.low + box.high) * 0.5f;
				next.away = distance;
				const auto  turned = next.turn * (box.high - box.low);
				const float along = std::abs(turned.x) / 2, deep = std::abs(turned.y) / 2, across = std::abs(turned.z) / 2;
				const auto  largest = [&](float a_room, float a_half) { return a_room * distance / (2 * a_half + a_room * deep); };  // for the side nearest to the camera
				next.scale = (std::min)(largest(window.width * ALONG, along), largest(window.height * ACROSS, across));
				fit = next;
			}
			// The camera stands at the origin and looks along y.
			const RE::NiPoint3 at{ window.across * fit->away, fit->away, window.up * fit->away };
			wanted = RE::NiTransform{ fit->turn, at - (fit->turn * fit->middle) * fit->scale, fit->scale };
			a_model.local = wanted;
			RE::NiUpdateData data;
			a_model.Update(data);
			placed.reset(&a_model);
			REX::INFO("game gun: {} x {} x {}, scale {:.3f}, distance {:.1f}, {}, view {:.3f} {:.3f} {:.3f} {:.3f} near {} far {}, {:.2f} ms",
				box.high.x - box.low.x, box.high.y - box.low.y, box.high.z - box.low.z, fit->scale, fit->away, kept ? "kept its place" : "new place",
				camera->viewFrustum.left, camera->viewFrustum.right, camera->viewFrustum.top, camera->viewFrustum.bottom, camera->viewFrustum.near, camera->viewFrustum.far, Since(started));
		}

		// The game puts a model it has just loaded in its place, right before it shows it.
		void OnPlace(RE::Inventory3DManager* a_manager, RE::BaseLoadedInventoryModel* a_loaded, float a_size)
		{
			placeModel(a_manager, a_loaded, a_size);
			if (!a_loaded || !a_loaded->model || std::string_view{ a_manager->str3DRendererName.c_str() } != RENDERER) {
				return;
			}
			const std::scoped_lock guard{ lock };
			// With another part on, the game starts from where the last model was, which may be our own place.
			if (!fit) {
				distance = a_loaded->model->worldBound.center.y;
			}
			if (!open) {
				return;
			}
			if (asked) {
				REX::INFO("game gun: the game had the model {:.0f} ms after \"{}\"", Since(*asked), askedFor);
				asked.reset();
			}
			if (on) {
				Place(*a_loaded->model);
			}
		}

		// The game's own look comes back when ours goes. With the lock held.
		void Dress(bool a_on)
		{
			auto* const renderer = Renderer();
			if (!renderer) {
				oldColor.reset();
				oldEffect.reset();
				return;
			}
			if (a_on) {
				REX::INFO("game gun: enabled {}, effect {}, background {}, size {}, screen {}, blend {}, target {}, color {} {} {} {}, clears {}, after edges {}", renderer->enabled,
					std::to_underlying(renderer->postfx.get()), std::to_underlying(renderer->bgmode.get()), std::to_underlying(renderer->omsize.get()), std::to_underlying(renderer->screenmode.get()),
					std::to_underlying(renderer->menuBlend.get()), renderer->customRenderTarget, renderer->clearColor.r, renderer->clearColor.g, renderer->clearColor.b, renderer->clearColor.a,
					renderer->clearRenderTarget, renderer->postAA);
				if (background && !oldColor) {
					oldColor = renderer->clearColor;
					// #glass in panel.css. The game takes light, not screen values, and shows 0.72 of it (measured on a picture).
					renderer->Offscreen_SetBackgroundColor({ 0.0027f, 0.0076f, 0.0037f, 1.0f });
				}
				if (effect >= 0 && !oldEffect) {
					oldEffect = renderer->postfx.get();
					renderer->Offscreen_SetPostEffect(static_cast<RE::Interface3D::PostEffect>(effect));
				}
			} else {
				if (oldColor) {
					renderer->Offscreen_SetBackgroundColor(*oldColor);
				}
				if (oldEffect) {
					renderer->Offscreen_SetPostEffect(*oldEffect);
				}
				oldColor.reset();
				oldEffect.reset();
			}
		}

		// Which parts the game says the slots stand for, to find out whether the page could mark them.
		void LogSlots()
		{
			const auto ui = RE::UI::GetSingleton();
			const auto menu = ui ? ui->GetMenu<RE::ExamineMenu>() : nullptr;
			// While a model loads, these are still those of the gun before it.
			if (!menu || menu->queueItemHighlight || !menu->GetCurrent3DLoaded()) {
				return;
			}
			for (const auto& slot : menu->slotObjects) {
				REX::INFO("game gun: slot {} is {}", slot.second ? slot.second->formEditorID.c_str() : "?", slot.first ? slot.first->name.c_str() : "nothing");
			}
		}

		// The game moves a model for a frame or two after it has loaded, and the mouse may turn it. So this runs right
		// before the game draws, and no frame shows it anywhere else.
		void Keep(RE::Interface3D::Renderer& a_renderer)
		{
			const std::scoped_lock guard{ lock };
			auto* const model = open && on ? a_renderer.offscreenElement.get() : nullptr;
			if (!model) {
				return;
			}
			if (model != placed.get()) {
				Place(*model);
			} else if (model->local != wanted) {
				model->local = wanted;
				RE::NiUpdateData data;
				model->Update(data);
			}
		}

		void OnDraw(RE::Interface3D::Renderer* a_renderer)
		{
			if (watching && std::string_view{ a_renderer->name.c_str() } == RENDERER) {
				Keep(*a_renderer);
			}
			draw(a_renderer);
		}

		void Tell(bool a_on)
		{
			if (prisma && prisma->IsValid(view)) {
				prisma->InteropCall(view, "setGameGun", a_on ? "1" : "0");
			}
		}

		// "switch", or "box" with the hole's left, top, width and height
		void OnPage(const char* a_text, void*)
		{
			std::string_view text{ a_text ? a_text : "" };
			bool             show = false;
			{
				const std::scoped_lock guard{ lock };
				if (!open) {
					return;
				}
				if (text.starts_with("box ")) {
					std::array<float, 4> next{};
					const char*          at = text.data() + 4;
					const char* const    end = text.data() + text.size();
					for (auto& number : next) {
						while (at < end && *at == ' ') {
							++at;
						}
						const auto result = std::from_chars(at, end, number);
						if (result.ec != std::errc{}) {
							return;
						}
						at = result.ptr;
					}
					if (next != hole) {
						hole = next;
						fit.reset();
						placed.reset();  // Keep places it anew
						REX::INFO("game gun: box {:.3f} {:.3f} {:.3f} {:.3f}", hole[0], hole[1], hole[2], hole[3]);
					}
					return;
				}
				if (text != "switch") {
					return;
				}
				on = !on;
				show = on;
				fit.reset();
				placed.reset();
				Dress(on);
				REX::INFO("game gun: now the picture is {}", on ? "the game's" : "PrismaUI's");
			}
			LogSlots();
			Tell(show);
		}
	}

	void Install()
	{
		setting = REX::W32::GetPrivateProfileIntA("Trial", "iGunPicture", 0, INI_FILE);
		if (setting == 0) {
			return;
		}
		// In the function that shows a model (1.10.163 disassembly): the call that gives it its place.
		// And in the one that draws all such pictures: the call that draws one.
		const auto call = REL::ID(1006347).address() + 0x3FB;
		const auto target = REL::ID(139664).address();
		const auto drawCall = REL::ID(1030129).address() + 0x92;
		const auto goesTo = [](std::uintptr_t a_call, std::uintptr_t a_target) {
			std::int32_t away = 0;
			std::memcpy(&away, reinterpret_cast<const void*>(a_call + 1), sizeof(away));
			return *reinterpret_cast<const std::uint8_t*>(a_call) == 0xE8 && a_call + 5 + away == a_target;
		};
		if (!goesTo(call, target) || !goesTo(drawCall, REL::ID(1189309).address())) {
			REX::ERROR("game gun: the preview code is not as expected; another plugin may have changed it");
			return;
		}
		placeModel = reinterpret_cast<PlaceModel*>(target);
		REL::GetTrampoline().write_call<5>(call, OnPlace);
		draw = reinterpret_cast<Draw*>(REL::GetTrampoline().write_call<5>(drawCall, OnDraw));
		installed = true;
		REX::INFO("game gun: the trial is on");
	}

	void Bind(PRISMA_UI_API::IVPrismaUI11& a_prisma, std::uint64_t a_view)
	{
		if (installed) {
			prisma = &a_prisma;
			view = a_view;
			prisma->BindGameThreadUIEvent(view, "gameGun", OnPage, nullptr);
		}
	}

	void Open()
	{
		if (!installed) {
			return;
		}
		bool show = false;
		{
			const std::scoped_lock guard{ lock };
			// Read at every opening, so that a test needs no new start of the game.
			setting = REX::W32::GetPrivateProfileIntA("Trial", "iGunPicture", 0, INI_FILE);
			effect = REX::W32::GetPrivateProfileIntA("Trial", "iEffect", -1, INI_FILE);
			background = REX::W32::GetPrivateProfileIntA("Trial", "bBackground", 1, INI_FILE) != 0;
			muzzleLeft = REX::W32::GetPrivateProfileIntA("Trial", "bMuzzleLeft", 0, INI_FILE) != 0;
			open = true;
			on = show = setting == 2;
			fit.reset();
			placed.reset();
			hole = {};
			if (on) {
				Dress(true);
			}
		}
		watching = true;
		Tell(show);
	}

	void Hide()
	{
		watching = false;
		const std::scoped_lock guard{ lock };
		if (std::exchange(open, false)) {
			if (std::exchange(on, false)) {
				Dress(false);
			}
			fit.reset();
			placed.reset();
			asked.reset();
		}
	}

	void Asked(std::string_view a_text)
	{
		if (!watching || !(a_text.starts_with("gun ") || a_text.starts_with("mod ") || a_text == "revert")) {
			return;
		}
		const std::scoped_lock guard{ lock };
		asked = Clock::now();
		askedFor = a_text;
		if (a_text.starts_with("gun ")) {
			fit.reset();
		}
	}

	void Update()
	{
		static Clock::time_point last;
		static int               frames = 0;
		static float             all = 0, longest = 0;
		if (!watching) {
			frames = 0;
			return;
		}
		if (const auto now = Clock::now(); frames++ == 0) {
			all = longest = 0;
			last = now;
		} else {
			const auto took = std::chrono::duration<float, std::milli>(now - std::exchange(last, now)).count();
			all += took;
			longest = (std::max)(longest, took);
			if (frames > FRAMES) {
				const std::scoped_lock guard{ lock };
				REX::INFO("game gun: {:.1f} ms per frame, longest {:.1f}, with {}", all / FRAMES, longest, on ? "the game's picture" : "PrismaUI's picture");
				frames = 0;
			}
		}
	}
}
