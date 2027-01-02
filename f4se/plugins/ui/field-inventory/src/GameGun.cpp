#include "GameGun.h"

#include "GameModel.h"
#include "Models.h"
#include "PartMap.h"
#include "Parts.h"

#include <FeatureLink.h>

#include <atomic>
#include <charconv>
#include <chrono>
#include <map>
#include <mutex>
#include <set>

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
		using GameModel::Box, GameModel::Measure, GameModel::Points, GameModel::Solid, GameModel::STRETCH;

		constexpr const char* INI_FILE{ ".\\Data\\F4SE\\Plugins\\FieldInventory.ini" };
		constexpr const char* RENDERER{ "WorkbenchItem3D" };
		constexpr float       ALONG{ 0.9f };    // how much of the box a gun may fill, as in models.js
		constexpr float       ACROSS{ 0.86f };
		constexpr float       STANDING{ 0.94f };  // the same for a person's height
		constexpr float       AWAY{ 200 };        // how far from the camera a person stands, about as far as the guns
		constexpr std::string_view COPY{ "IronManWornPreview " };  // how Worn Preview names its copy of the player
		constexpr int         FRAMES{ 120 };    // to average the frame rate over
		constexpr float       WAIT{ 3000 };     // ms to go on showing the last gun while the game loads the next
		constexpr int         MAP_WIDTH{ 960 }; // cells across the box, to tell which part is under the mouse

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
		bool                     worn{ false };   // the armor bench
		bool                     able{ true };    // the game has the right model to show
		bool                     wish{ false };   // the game's picture is wanted
		std::array<float, 4>     hole{};      // left, top, width and height, in parts of the screen
		float                    distance{ 0 };  // where the game had put the model
		std::optional<Fit>       fit;
		RE::NiPointer<RE::NiAVObject> placed;
		RE::NiTransform          wanted;
		std::optional<RE::NiColorA> oldColor;
		std::optional<RE::Interface3D::PostEffect> oldEffect;
		std::optional<Clock::time_point> asked;
		std::string              askedFor;
		RE::NiPointer<RE::NiAVObject>                       shown;  // the last model drawn, and what lit it
		std::vector<RE::Interface3D::Renderer::LightParams> lights;
		std::optional<Clock::time_point>                    gone;   // since when the game has had none

		std::atomic<bool> watching{ false };
		std::atomic<bool> mapping{ false };  // the gun has a new place, so the page needs a new map of its parts

		using PlaceModel = void(RE::Inventory3DManager*, RE::BaseLoadedInventoryModel*, float);
		PlaceModel* placeModel{ nullptr };

		using Draw = void(RE::Interface3D::Renderer*);
		Draw* draw{ nullptr };

		float Since(Clock::time_point a_time) { return std::chrono::duration<float, std::milli>(Clock::now() - a_time).count(); }

		RE::Interface3D::Renderer* Renderer() { return RE::Interface3D::Renderer::GetByName(RENDERER); }

		// How much of the camera's view the hole is, at a distance of 1.
		struct Window
		{
			float across, up, width, height;
		};
		Window Seen(const RE::NiFrustum& a_view)
		{
			const float wide = a_view.right - a_view.left, high = a_view.top - a_view.bottom;
			const float middle = 0.5f + (hole[0] + hole[2] / 2 - 0.5f) / STRETCH;
			return { a_view.left + middle * wide, a_view.top - (hole[1] + hole[3] / 2) * high, hole[2] / STRETCH * wide, hole[3] * high };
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

		// The part of the body that has to fit, if this is Worn Preview's copy of the player. The name says it.
		std::optional<Box> Person(const RE::NiAVObject& a_model)
		{
			std::string_view name{ a_model.name.c_str() };
			if (!worn || !name.starts_with(COPY)) {
				return std::nullopt;
			}
			name.remove_prefix(COPY.size());
			float      bottom = 0, top = 0;
			const auto end = name.data() + name.size();
			const auto first = std::from_chars(name.data(), end, bottom);
			if (first.ec != std::errc{} || first.ptr == end || std::from_chars(first.ptr + 1, end, top).ec != std::errc{} || top <= bottom) {
				return std::nullopt;
			}
			const float aside = (std::min)((top - bottom) / 2, 34.0f);  // the hands, or the ears
			Box         box;
			box.low = { -aside, -12, bottom };
			box.high = { aside, 12, top };
			return box;
		}

		// Puts the model into the hole. With the lock held.
		void Place(RE::NiAVObject& a_model)
		{
			const auto started = Clock::now();
			auto* const renderer = Renderer();
			const auto* const camera = renderer ? (renderer->useLongRangeCamera ? renderer->nativeAspectLongRange : renderer->nativeAspect).get() : nullptr;
			if (!camera || hole[2] <= 0 || hole[3] <= 0 || (distance <= 0 && !Person(a_model))) {
				return;
			}
			const auto window = Seen(camera->viewFrustum);
			RE::NiUpdateData data;
			a_model.local = RE::NiTransform{ RE::NiMatrix3::IDENTITY, RE::NiPoint3{}, 1.0f };
			a_model.Update(data);
			Box        box;
			const auto person = Person(a_model);
			if (person) {
				box = *person;
			} else {
				Measure(box, a_model.world.Invert(), a_model);
			}
			if (box.Empty() || !(window.width > 0) || !(window.height > 0)) {
				REX::WARN("game gun: nothing to measure, so it isn't shown right");
				placed.reset(&a_model);  // don't try again every frame
				wanted = a_model.local;
				return;
			}
			const bool kept = fit && Fits(*fit, box, window);
			if (!kept) {
				Fit         next;
				const float away = person ? AWAY : distance;
				if (person) {
					// A body looks along y, away from the camera, so half a turn around the upright axis.
					next.turn = RE::NiMatrix3::ZERO;
					next.turn.entry[0].x = -1;
					next.turn.entry[1].y = -1;
					next.turn.entry[2].z = 1;
				} else {
					next.turn = GameModel::Flat(box, muzzleLeft);
				}
				for (auto& column : next.turn.entry) {
					column.x /= STRETCH;  // so that it isn't drawn too long
				}
				next.middle = (box.low + box.high) * 0.5f;
				next.away = away;
				const auto  turned = next.turn * (box.high - box.low);
				const float along = std::abs(turned.x) / 2, deep = std::abs(turned.y) / 2, across = std::abs(turned.z) / 2;
				const auto  largest = [&](float a_room, float a_half) { return a_room * away / (2 * a_half + a_room * deep); };  // for the side nearest to the camera
				next.scale = (std::min)(largest(window.width * ALONG, along), largest(window.height * (person ? STANDING : ACROSS), across));
				fit = next;
			}
			// The camera stands at the origin and looks along y.
			const RE::NiPoint3 at{ window.across * fit->away, fit->away, window.up * fit->away };
			wanted = RE::NiTransform{ fit->turn, at - (fit->turn * fit->middle) * fit->scale, fit->scale };
			a_model.local = wanted;
			a_model.Update(data);
			placed.reset(&a_model);
			mapping = !worn;
			REX::INFO("game gun: {} x {} x {}, scale {:.3f}, distance {:.1f}, {}, view {:.3f} {:.3f} {:.3f} {:.3f} near {} far {}, {:.2f} ms",
				box.high.x - box.low.x, box.high.y - box.low.y, box.high.z - box.low.z, fit->scale, fit->away, kept ? "kept its place" : "new place",
				camera->viewFrustum.left, camera->viewFrustum.right, camera->viewFrustum.top, camera->viewFrustum.bottom, camera->viewFrustum.near, camera->viewFrustum.far, Since(started));
		}

		void Dress(bool a_on);
		void Tell(bool a_on);

		// At the armor bench only Worn Preview's copy will do: the game's own model is the armor as it lies on the
		// ground. For anything else PrismaUI's picture shows. With the lock held.
		void Judge(const RE::NiAVObject& a_model)
		{
			const bool fine = !worn || Person(a_model);
			if (fine == std::exchange(able, fine)) {
				return;
			}
			REX::INFO("game gun: {}", fine ? "the armor is on the player's copy" : "no copy of the player, so PrismaUI draws the armor");
			if (on == (able && wish)) {
				return;
			}
			on = able && wish;
			fit.reset();
			placed.reset();
			Dress(on);
			F4SE::GetTaskInterface()->AddTask([] {
				bool show = false;
				{
					const std::scoped_lock guard{ lock };
					if (!open) {
						return;
					}
					show = on;
				}
				Tell(show);
			});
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
			Judge(*a_loaded->model);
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
					// Near #glass in panel.css. The place's color grading changes it (one value came out as 17 21 20 and as
					// 19 23 22), so it can't match everywhere: trial.js fades the picture's edge into the page.
					renderer->Offscreen_SetBackgroundColor({ 0.0f, 0.005f, 0.0f, 1.0f });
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

		// Draws what is below a_object into the map. A part belongs to the nearest slot above it.
		struct Mapper
		{
			PartMap&                                    map;
			const RE::NiFrustum&                        view;
			const std::map<RE::NiAVObject*, std::uint8_t>& slots;
			const std::set<const RE::BSTriShape*>&      hidden;
			std::map<std::string, std::uint8_t>         names;  // slots by the points that their parts plug into, see Parts::PointName
			std::map<std::uint8_t, std::string>         parts;  // the shapes of each slot, for the log
			int                                         shapes{ 0 };
			int                                         unread{ 0 };
			int                                         unseen{ 0 };

			PartMap::Point Seen(const RE::NiPoint3& a_point) const
			{
				const float wide = view.right - view.left, high = view.top - view.bottom;
				const float across = 0.5f + ((a_point.x / a_point.y - view.left) / wide - 0.5f) * STRETCH, down = (view.top - a_point.z / a_point.y) / high;
				return { (across - hole[0]) / hole[2] * map.width, (down - hole[1]) / hole[3] * map.height, a_point.y };
			}

			// The game hangs a part on the node "P-" and the last word of its slot's keyword, such as "P-Barrel", and its
			// bench looks for a slot's node by that name (1.10.163 disassembly, ID 1036948).
			static bool IsSocket(const RE::NiAVObject& a_object)
			{
				const char* const name = a_object.name.c_str();
				return name && (name[0] == 'P' || name[0] == 'p') && name[1] == '-';
			}

			void Add(RE::NiAVObject& a_object, std::uint8_t a_part)
			{
				if (a_object.GetAppCulled()) {
					return;
				}
				if (const auto slot = slots.find(&a_object); slot != slots.end()) {
					a_part = slot->second;
				} else if (IsSocket(a_object)) {
					// Not the node that the bench lists for a slot. Our shared parts bring their own, such as "P-IM_Stock" for
					// a stock whose slot the bench has at "P-Grip". A name that no part on the gun plugs into and no slot has
					// is a slot that the bench doesn't list, such as a receiver without a choice: what sits in it must not
					// glow with the part it hangs on.
					const auto same = names.find(Parts::PointName(a_object.name.c_str()));
					a_part = same != names.end() ? same->second : PartMap::NOTHING;
					parts[a_part] += std::format("{}[{} on {}]", parts[a_part].empty() ? "" : ", ", a_object.name.c_str(), a_object.parent ? a_object.parent->name.c_str() : "nothing");
				}
				if (auto* const shape = a_object.IsTriShape()) {
					if (Solid(*shape)) {
						Add(*shape, a_part);
					}
				} else if (auto* const node = a_object.IsNode()) {
					for (const auto& child : node->GetChildren()) {
						if (child) {
							Add(*child, a_part);
						}
					}
				}
			}

			void Add(RE::BSTriShape& a_shape, std::uint8_t a_part)
			{
				++shapes;
				const char* const name = a_shape.name.c_str();
				parts[a_part] += std::format("{}{}", parts[a_part].empty() ? "" : ", ", name ? name : "?");
				if (hidden.contains(&a_shape)) {
					++unseen;
					return;
				}
				const auto        points = Points(a_shape);
				const auto* const buffers = static_cast<RE::BSGraphics::TriShape*>(a_shape.rendererData);
				const auto* const indices = buffers && buffers->indexBuffer ? static_cast<const std::uint16_t*>(buffers->indexBuffer->data) : nullptr;
				if (points.empty() || !indices) {
					++unread;
					return;
				}
				std::vector<PartMap::Point> seen;
				seen.reserve(points.size());
				for (const auto& point : points) {
					seen.push_back(Seen(a_shape.world * point));
				}
				for (std::uint32_t i = 0; i < a_shape.numTriangles; ++i) {
					const auto* const corner = indices + static_cast<std::size_t>(i) * 3;
					if (corner[0] < seen.size() && corner[1] < seen.size() && corner[2] < seen.size()) {
						map.Add(seen[corner[0]], seen[corner[1]], seen[corner[2]], a_part);
					}
				}
			}
		};

		// Tells the page which part shows where. In the game's own tasks, once a new model is ready.
		void SendMap()
		{
			const auto ui = RE::UI::GetSingleton();
			const auto menu = ui ? ui->GetMenu<RE::ExamineMenu>() : nullptr;
			// While a model loads, the slots are still those of the gun before it.
			if (!mapping || !menu || menu->queueItemHighlight || !menu->GetCurrent3DLoaded()) {
				return;
			}
			RE::NiPointer<RE::NiAVObject> model;
			bool gun = false;
			{
				const std::scoped_lock guard{ lock };
				model = placed;
				gun = !worn;
			}
			// What each part on the gun plugs into, with the attach point of its slot.
			std::vector<std::pair<std::uint16_t, std::string>> needs;
			if (const auto parts = gun ? menu->GetObjectInstanceExtra() : nullptr) {
				for (const auto& part : parts->GetIndexData()) {
					const auto form = part.disabled ? nullptr : RE::TESForm::GetFormByID(part.objectID);
					if (form && form->Is(RE::ENUM_FORM_ID::kOMOD)) {
						const auto mod = static_cast<RE::BGSMod::Attachment::Mod*>(form);
						const auto file = static_cast<RE::TESModel*>(mod)->GetModel();
						for (const auto& need : file && *file ? Models::Needs(file) : std::vector<std::string>{}) {
							needs.emplace_back(mod->attachPoint.keywordIndex, need);
						}
					}
				}
			}
			// Without our lock: this may wait for the graphics card, and the game may be drawing and waiting for the lock.
			std::set<const RE::BSTriShape*> hidden;
			if (model) {
				GameModel::SeeThrough(hidden, *model);
			}
			std::string json;
			{
				const std::scoped_lock guard{ lock };
				const auto             started = Clock::now();
				auto* const            renderer = open && on ? Renderer() : nullptr;
				const auto* const      camera = renderer ? (renderer->useLongRangeCamera ? renderer->nativeAspectLongRange : renderer->nativeAspect).get() : nullptr;
				if (!camera || !placed || placed != model || hole[2] <= 0 || hole[3] <= 0) {
					return;
				}
				mapping = false;
				std::map<RE::NiAVObject*, std::uint8_t> slots;
				std::map<std::uint16_t, std::uint8_t>   numbers;  // the slots by attach point
				std::string                             points;
				for (const auto& [object, keyword] : menu->slotObjects) {
					if (object && keyword && slots.size() < 250) {
						const auto number = static_cast<std::uint8_t>(slots.size() + 1);
						const auto [slot, added] = slots.emplace(object, number);
						// Which node the game names for the slot, and what it hangs on: a slot whose node holds other parts
						// glows with them.
						std::string above;
						for (const RE::NiAVObject* node = object->parent; node && node != placed->parent; node = node->parent) {
							above += std::format(" < {}", node->name.c_str());
						}
						REX::INFO("game gun: slot {} {:08X} {}{}{}", slot->second, keyword->GetFormID(), object->name.c_str(), above, added ? "" : ", a node that the slot shares");
						const auto point = RE::detail::BGSKeywordGetIndexForTypedKeyword(const_cast<RE::BGSKeyword*>(keyword), RE::KeywordType::kAttachPoint);
						numbers.emplace(point, slot->second);
						if (added) {
							points += std::format("{}{}", points.empty() ? "" : ",", point);
						}
					}
				}
				const auto& view = camera->viewFrustum;
				// The box's shape in pixels, from the camera's.
				const auto height = static_cast<int>(MAP_WIDTH * hole[3] * (view.top - view.bottom) / (hole[2] * (view.right - view.left)));
				PartMap    map{ MAP_WIDTH, std::clamp(height, 1, MAP_WIDTH * 2) };
				Mapper     mapper{ map, view, slots, hidden };
				for (const auto& [point, need] : needs) {
					const auto slot = numbers.find(point);
					mapper.names.emplace(need, slot != numbers.end() ? slot->second : PartMap::NOTHING);
				}
				for (const auto& [object, number] : slots) {
					mapper.names.emplace(Parts::PointName(object->name.c_str()), number);
				}
				mapper.Add(*placed, PartMap::NOTHING);
				std::string outlines;
				for (std::size_t number = 1; number <= slots.size(); ++number) {
					outlines += std::format("{}\"{}\"", outlines.empty() ? "" : ",", map.Outline(static_cast<std::uint8_t>(number)));
				}
				json = std::format("{{\"w\":{},\"h\":{},\"points\":[{}],\"outlines\":[{}],\"runs\":[{}]}}", map.width, map.height, points, outlines, map.Runs());
				for (const auto& [number, shapes] : mapper.parts) {
					REX::INFO("game gun: slot {} has {}", number, shapes);
				}
				REX::INFO("game gun: map of {} slots, {} shapes, {} of them unread, {} see-through, {} bytes, {:.1f} ms", slots.size(), mapper.shapes, mapper.unread, mapper.unseen, json.size(), Since(started));
			}
			if (prisma && prisma->IsValid(view)) {
				prisma->InteropCall(view, "showGunMap", json.c_str());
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

		// With another part on, the game takes the model and its lights away before it has the new one, and in between it
		// draws nothing: the world showed through the hole. So the last model stays for those frames. True if it does.
		bool Bridge(RE::Interface3D::Renderer& a_renderer)
		{
			const std::scoped_lock guard{ lock };
			if (!open || !on) {
				return false;
			}
			auto& now = a_renderer.offscreenLights;
			if (a_renderer.offscreenElement) {
				if (gone) {
					REX::INFO("game gun: showed the last model for {:.0f} ms", Since(*gone));
					gone.reset();
				}
				if (shown != a_renderer.offscreenElement || lights.size() != now.size()) {
					shown = a_renderer.offscreenElement;
					lights.assign(now.begin(), now.end());
				}
				return false;
			}
			if (!shown) {
				return false;
			}
			if (!gone) {
				gone = Clock::now();
			}
			if (Since(*gone) > WAIT) {
				return false;
			}
			if (now.empty()) {
				for (const auto& light : lights) {
					now.push_back(light);
				}
			}
			a_renderer.offscreenElement = shown;
			a_renderer.needsLightSetupOffscreen = true;
			return true;
		}

		void OnDraw(RE::Interface3D::Renderer* a_renderer)
		{
			if (!watching || std::string_view{ a_renderer->name.c_str() } != RENDERER) {
				draw(a_renderer);
				return;
			}
			Keep(*a_renderer);
			const bool lent = Bridge(*a_renderer);
			draw(a_renderer);
			if (lent) {
				a_renderer->Offscreen_Clear3D();
				a_renderer->Offscreen_ClearLights();
			}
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
				if (text != "switch" || !able) {
					return;
				}
				wish = !on;
				show = on = wish;
				fit.reset();
				placed.reset();
				Dress(on);
				REX::INFO("game gun: now the picture is {}", on ? "the game's" : "PrismaUI's");
			}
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
		REX::INFO("game gun: on");
	}

	void Bind(PRISMA_UI_API::IVPrismaUI11& a_prisma, std::uint64_t a_view)
	{
		if (installed) {
			prisma = &a_prisma;
			view = a_view;
			prisma->BindGameThreadUIEvent(view, "gameGun", OnPage, nullptr);
		}
	}

	void Open(bool a_worn)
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
			worn = a_worn;
			able = !a_worn || FeatureLink::Find(L"IronManUI.dll", "WornPreview");
			wish = setting == 2;
			on = show = able && wish;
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
			shown.reset();
			lights.clear();
			gone.reset();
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
		if (watching && mapping) {
			F4SE::GetTaskInterface()->AddTask(SendMap);
		}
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
