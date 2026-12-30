#include "GameItems.h"

#include "GameModel.h"

#include <charconv>
#include <chrono>
#include <map>
#include <mutex>

// The PrismaUI header brings in Windows.h. Without this its ERROR macro breaks REX::ERROR.
#define NOGDI
#include "PrismaUI_F4_API.h"
// NiFrustum has members of these names.
#undef near
#undef far

namespace GameItems
{
	const char* const RENDERER_NAME{ "FieldInventoryItems" };

	namespace
	{
		using Clock = std::chrono::steady_clock;
		using GameModel::Box, GameModel::Measure, GameModel::STRETCH;

		constexpr const char* INI_FILE{ ".\\Data\\F4SE\\Plugins\\FieldInventory.ini" };
		constexpr const char* RENDERER{ "FieldInventoryItems" };
		// The screen that the container menu shows its items on (1.10.163 disassembly, ID 638094).
		constexpr const char* SCREEN{ "Interface/GunModMenu/ModMenuRenderMesh.nif" };
		constexpr const char* SCREEN_SHAPE{ "ModMenuRenderMesh:0" };
		constexpr float       SCREEN_AWAY{ 375.0f };
		constexpr float       AWAY{ 200.0f };  // from the camera to each item, about as at the workbench
		// The gray of a slot (.slot in panel.css) on the page. The game takes light, not screen values, and shows 0.72 of
		// it (measured at the workbench).
		constexpr RE::NiColorA BACKGROUND{ 0.0211f, 0.0321f, 0.0245f, 1.0f };

		// What the page wants in one place.
		struct Wish
		{
			std::uint32_t        row{ 0 };
			bool                 gun{ false };      // flat from the side
			bool                 upright{ false };  // and then with the muzzle up
			std::array<float, 4> box{};             // left, top, width and height, in parts of the screen
			std::array<float, 2> room{};            // how much of that the item may fill

			bool operator==(const Wish&) const = default;
		};

		struct Place
		{
			RE::Inventory3DManager*       manager{ nullptr };  // stays for good
			bool                          started{ false };
			Wish                          wish;
			std::string                   key;  // the item that is shown or on its way
			std::optional<Item>           next;
			bool                          loading{ false };
			bool                          failed{ false };
			Clock::time_point             asked;
			int                           told{ 0 };  // how often the log says that it still loads
			RE::NiPointer<RE::NiAVObject> model;
			RE::NiMatrix3                 turn;  // as the game shows this kind of item
		};

		PRISMA_UI_API::IVPrismaUI11* prisma{ nullptr };
		PrismaView                   view{ 0 };
		LookUp*                      lookUp{ nullptr };

		bool                          open{ false };
		bool                          on{ false };
		std::uint32_t                 list{ 0 };
		std::map<std::uint32_t, Place> places;
		RE::NiPointer<RE::NiNode>     scene;
		RE::NiPointer<RE::NiAVObject> guest;  // see Show
		bool                          lit{ false };  // one manager has put up the lights
		std::string                   told;
		std::mutex                    lock;               // for all of the above: page events, and tasks if loading is stuck
		int                           heard{ 0 }, steps{ 0 };  // what the page has asked for, for the log
		bool                          viaTasks{ false };  // loading is stuck on the page events' thread, so the game's tasks move it on

		RE::Interface3D::Renderer* Renderer() { return RE::Interface3D::Renderer::GetByName(RENDERER); }

		void Update(RE::NiAVObject& a_object)
		{
			RE::NiUpdateData data;
			a_object.Update(data);
		}

		// Set up as the container menu does its own.
		bool Prepare()
		{
			if (Renderer()) {
				return scene != nullptr;
			}
			RE::BSModelDB::DBTraits::ArgsType args{};
			args.prepareAfterLoad = 1;
			args.useErrorMarker = 1;
			args.performProcess = 1;
			args.createFadeNode = 1;
			args.loadTextures = 1;
			RE::NiPointer<RE::NiNode> source;
			const auto                error = RE::BSModelDB::Demand(SCREEN, std::addressof(source), args);
			const RE::NiPointer<RE::NiAVObject> screen(source ? static_cast<RE::NiAVObject*>(source->Clone()) : nullptr);
			if (error != RE::BSResource::ErrorCode::kNone || !screen) {
				REX::ERROR("game items: {} didn't load (error {})", SCREEN, std::to_underlying(error));
				return false;
			}
			auto* const renderer = RE::Interface3D::Renderer::Create(RENDERER, RE::UI_DEPTH_PRIORITY::kStandard3DModel, 0.0f, false);
			if (!renderer) {
				REX::ERROR("game items: the game gave no renderer");
				return false;
			}
			screen->local.translate = { 0.0f, SCREEN_AWAY, 0.0f };
			Update(*screen);
			renderer->bgmode = RE::Interface3D::BackgroundMode::kLive;
			renderer->MainScreen_SetScreenAttached3D(screen.get());
			renderer->MainScreen_RegisterGeometryRequiringFullViewport(screen.get());
			renderer->Offscreen_SetRenderTargetSize(RE::Interface3D::OffscreenMenuSize::kFullFrame);
			renderer->Offscreen_SetDisplayMode(RE::Interface3D::ScreenMode::kScreenAttached, SCREEN_SHAPE, nullptr);
			renderer->Offscreen_SetPostEffect(RE::Interface3D::PostEffect::kNone);
			renderer->Offscreen_SetBackgroundColor(BACKGROUND);
			renderer->useFullPremultAlpha = true;
			renderer->offscreen3DEnabled = true;
			scene.reset(new RE::NiNode(16));
			scene->local = RE::NiTransform::IDENTITY;
			REX::INFO("game items: renderer made");
			return true;
		}

		void TakeAway(Place& a_place)
		{
			if (a_place.model) {
				if (a_place.model->parent == scene.get()) {
					scene->DetachChild(a_place.model.get());
				}
				a_place.model.reset();
			}
		}

		// Puts a place's model where the page has it. The camera stands at the origin and looks along y.
		bool Arrange(Place& a_place)
		{
			auto* const       renderer = Renderer();
			const auto* const camera = renderer ? renderer->nativeAspect.get() : nullptr;
			const auto&       box = a_place.wish.box;
			if (!camera || !(box[2] > 0) || !(box[3] > 0)) {
				return false;
			}
			auto&      model = *a_place.model;
			const auto measure = [&](const RE::NiMatrix3& a_turn) {
				model.local = RE::NiTransform{ a_turn, RE::NiPoint3{}, 1.0f };
				Update(model);
				Box out;
				Measure(out, RE::NiTransform::IDENTITY, model);
				return out;
			};
			RE::NiMatrix3 turn = a_place.turn;
			if (a_place.wish.gun) {
				turn = GameModel::Flat(measure(RE::NiMatrix3::IDENTITY), false);
				if (a_place.wish.upright) {
					for (auto& column : turn.entry) {
						column = RE::NiPoint4{ -column.z, column.y, column.x, 0.0f };
					}
				}
			}
			const auto size = measure(turn);
			if (size.Empty()) {
				return false;
			}
			// The place as the camera sees it, at a distance of 1.
			const auto& seen = camera->viewFrustum;
			const float wide = seen.right - seen.left, high = seen.top - seen.bottom;
			const float across = seen.left + (0.5f + (box[0] + box[2] / 2 - 0.5f) / STRETCH) * wide;
			const float up = seen.top - (box[1] + box[3] / 2) * high;
			const auto  half = (size.high - size.low) * 0.5f, middle = (size.high + size.low) * 0.5f;
			const auto  largest = [&](float a_room, float a_half) { return a_room * AWAY / (2 * a_half + a_room * half.y); };  // for the side nearest to the camera
			const float scale = (std::min)(largest(box[2] * a_place.wish.room[0] * wide, half.x), largest(box[3] * a_place.wish.room[1] * high, half.z));
			// Away from the middle of the screen the camera would see an item from the side. Slanting it by as much shows it
			// from the front everywhere.
			for (auto& column : turn.entry) {
				column.x = column.x / STRETCH + across * column.y;
				column.z += up * column.y;
			}
			const RE::NiPoint3 center{ middle.x / STRETCH + across * middle.y, middle.y, middle.z + up * middle.y };
			model.local = RE::NiTransform{ turn, RE::NiPoint3{ across * AWAY, AWAY, up * AWAY } - center * scale, scale };
			Update(model);
			return true;
		}

		// The model that a manager showed last. The library has loadedModels 8 bytes too early (it read the room for 7 as
		// the count, and no data) and only knows the first part of an entry. The game itself reads the list so (1.10.163
		// disassembly, ID 475804).
		RE::NiAVObject* Newest(const RE::Inventory3DManager& a_manager)
		{
			constexpr std::size_t DATA{ 0x30 }, COUNT{ 0x40 }, ENTRY{ 0xA0 };
			const auto* const     at = reinterpret_cast<const std::byte*>(std::addressof(a_manager));
			const auto* const     first = *reinterpret_cast<const std::byte* const*>(at + DATA);
			const auto            count = *reinterpret_cast<const std::uint32_t*>(at + COUNT);
			if (!first || count == 0) {
				return nullptr;
			}
			return reinterpret_cast<const RE::BaseLoadedInventoryModel*>(first + (count - 1) * ENTRY)->model.get();
		}

		// The model that a manager has just finished
		void Show(std::uint32_t a_number, Place& a_place)
		{
			auto* const model = Newest(*a_place.manager);
			if (!model) {
				a_place.failed = true;
				REX::WARN("game items: place {}: no model for {}", a_number, a_place.key);
				return;
			}
			REX::INFO("game items: place {}: the game has {}", a_number, model->name.c_str());
			TakeAway(a_place);
			a_place.model.reset(model);
			a_place.turn = model->local.rotate;
			if (!Arrange(a_place)) {
				a_place.failed = true;
				a_place.model.reset();
				REX::WARN("game items: place {}: nothing to measure on {}", a_number, a_place.key);
				return;
			}
			REX::INFO("game items: place {}: measured", a_number);
			scene->AttachChild(model, true);
			REX::INFO("game items: place {}: {} after {:.0f} ms", a_number, a_place.key, std::chrono::duration<float, std::milli>(Clock::now() - a_place.asked).count());
		}

		void Refresh()
		{
			auto* const renderer = Renderer();
			if (!renderer || !scene) {
				return;
			}
			const bool any = on && (guest || std::ranges::any_of(places, [](const auto& a_place) { return a_place.second.model != nullptr; }));
			if (any) {
				Update(*scene);
				renderer->Offscreen_Set3D(scene.get());  // a manager has shown its model alone
				renderer->Enable();
			} else {
				renderer->Disable();
			}
		}

		// Tells the page which rows show in which places, and which can't.
		void Tell()
		{
			std::string ready, failed;
			for (const auto& [number, place] : places) {
				if (place.failed || (place.model && !place.loading && !place.next)) {
					auto& to = place.failed ? failed : ready;
					to += std::format("{}\"{}\":{}", to.empty() ? "" : ",", number, place.wish.row);
				}
			}
			const auto json = std::format("{{\"on\":{},\"list\":{},\"ready\":{{{}}},\"failed\":{{{}}}}}", on, list, ready, failed);
			if (json != told && prisma && prisma->IsValid(view)) {
				told = json;
				prisma->InteropCall(view, "showGameItems", json.c_str());
			}
		}

		// How far the game is with a model that takes long: what it waits for, and the same of the two loads below it, for
		// textures and materials (1.10.163 disassembly, IDs 578845, 1362677 and 254525).
		std::string State(const void* a_task)
		{
			if (!a_task) {
				return "none";
			}
			const auto* const at = static_cast<const std::byte*>(a_task);
			const auto        number = [&](std::size_t a_offset) { return *reinterpret_cast<const std::int32_t*>(at + a_offset); };
			const auto* const wait = *reinterpret_cast<const std::int32_t* const*>(at + 0x50);
			return std::format("state {}, step {}, missing {}, waits {}", number(0x34), number(0x58), number(0x78), wait ? std::format("{} of {}", wait[14], wait[0]) : "for nothing");
		}

		// The first times that an item isn't there after one, two and three seconds
		void Watch(std::uint32_t a_number, Place& a_place)
		{
			if (a_place.told >= 3 || Clock::now() - a_place.asked < std::chrono::seconds(a_place.told + 1)) {
				return;
			}
			++a_place.told;
			viaTasks = true;
			const auto* const task = reinterpret_cast<const std::byte*>(a_place.manager->loadTask.get());
			REX::INFO("game items: place {}: {} still loads after {} s: {}; materials: {}; textures: {}", a_number, a_place.key, a_place.told, State(task),
				State(task ? *reinterpret_cast<const void* const*>(task + 0xC0) : nullptr), State(task ? *reinterpret_cast<const void* const*>(task + 0xC8) : nullptr));
		}

		// Moves the loading on. The page asks for it until all its items are there, since nothing else runs while the
		// panel has the game paused.
		void Step()
		{
			bool changed = false;
			for (auto& [number, place] : places) {
				if (!place.manager || (!place.loading && !place.next)) {
					continue;
				}
				auto& manager = *place.manager;
				manager.addedLightsToScene = lit;
				if (place.next && !manager.loadTask) {
					const auto item = *std::exchange(place.next, std::nullopt);
					place.loading = true;
					REX::INFO("game items: place {}: asks for {}", number, place.key);
					manager.LoadInventoryItem(item.object, item.extra.get(), item.count);
				}
				manager.Display();
				lit = manager.addedLightsToScene;
				if (place.loading && !manager.loadTask) {
					place.loading = false;
					if (!place.next) {  // else the page wants another one by now
						Show(number, place);
						changed = true;
					}
				}
				if (place.loading) {
					Watch(number, place);
				}
			}
			if (changed) {
				Refresh();
			}
			Tell();
		}

		bool Start(Place& a_place)
		{
			if (!a_place.manager) {
				// The constructor writes the matrix with instructions that need this alignment, and a plain malloc of this
				// size doesn't promise it. PrismaUI catches the fault that follows, so nothing showed and nothing was logged.
				auto* const memory = RE::aligned_alloc(0x10, sizeof(RE::Inventory3DManager));
				if (!memory) {
					return false;
				}
				std::memset(memory, 0, sizeof(RE::Inventory3DManager));
				static const REL::Relocation<RE::Inventory3DManager* (*)(void*)> construct{ REL::ID(544927) };
				a_place.manager = construct(memory);
				a_place.manager->str3DRendererName = RENDERER;
			}
			if (!std::exchange(a_place.started, true)) {
				a_place.manager->Begin3D();
				REX::INFO("game items: a manager started");
			}
			return true;
		}

		// The list's number, then for each place its number, row, 1 for a gun, 1 for upright, box and room
		void Want(std::string_view a_text)
		{
			const char*       at = a_text.data();
			const char* const end = at + a_text.size();
			const auto        read = [&](auto& a_number) {
				while (at < end && *at == ' ') {
					++at;
				}
				const auto result = std::from_chars(at, end, a_number);
				at = result.ptr;
				return result.ec == std::errc{};
			};
			std::map<std::uint32_t, Wish> wishes;
			std::uint32_t                 wantedList = 0, number = 0;
			if (!read(wantedList)) {
				REX::WARN("game items: the page asked for no list: {}", a_text);
				return;
			}
			while (read(number)) {
				Wish wish;
				int  gun = 0, upright = 0;
				if (number >= 32 || !read(wish.row) || !read(gun) || !read(upright) || !std::ranges::all_of(wish.box, read) || !std::ranges::all_of(wish.room, read)) {
					REX::WARN("game items: can't read what the page wants in place {}: {}", number, a_text);
					return;
				}
				wish.gun = gun != 0;
				wish.upright = upright != 0;
				wishes.emplace(number, wish);
			}
			list = wantedList;
			bool changed = false;
			for (auto& [place, state] : places) {
				if (!wishes.contains(place)) {
					changed |= state.model != nullptr;
					TakeAway(state);
					state.key.clear();
					state.next.reset();
					state.loading = state.failed = false;
				}
			}
			for (const auto& [place, wish] : wishes) {
				auto item = lookUp(list, wish.row);
				if (!item || !item->object) {
					REX::INFO("game items: place {}: row {} of list {} isn't there any more", place, wish.row, list);
					continue;  // a new list is on its way
				}
				auto&      state = places[place];
				// Two stacks of the same thing look the same, but the game has another model for a single round. Asking it
				// again for the model that it shows left the place empty (seen in a test with two stacks of 5.56).
				const auto key = std::format("{:08X} {} {}", item->object->GetFormID(), item->count > 1 ? "many" : "one", item->parts);
				const bool moved = state.wish != wish;
				state.wish = wish;
				if (key != state.key) {
					state.key = key;
					state.failed = !Start(state);
					state.asked = Clock::now();
					state.told = 0;
					if (!state.failed) {
						state.next = std::move(item);
					}
				} else if (moved && state.model && !state.loading && !state.next) {
					state.failed = !Arrange(state);
					changed = true;
				}
			}
			if (changed) {
				Refresh();
			}
		}

		// PrismaUI swallows every fault in a page event. So this says in the log where it was, and passes it on.
		LONG Fault(const EXCEPTION_POINTERS* a_fault)
		{
			static int faults = 0;
			if (++faults > 3) {
				return EXCEPTION_CONTINUE_SEARCH;
			}
			const auto where = [](const void* a_address) {
				HMODULE module = nullptr;
				char    path[MAX_PATH]{};
				if (!GetModuleHandleExA(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT, static_cast<const char*>(a_address), &module) || !GetModuleFileNameA(module, path, MAX_PATH - 1)) {
					return std::format("{}", a_address);
				}
				const std::string_view file{ path };
				return std::format("{}+{:X}", file.substr(file.find_last_of('\\') + 1), reinterpret_cast<std::uintptr_t>(a_address) - reinterpret_cast<std::uintptr_t>(module));
			};
			const auto& record = *a_fault->ExceptionRecord;
			std::string frames;
			void*       stack[24]{};
			const auto  count = RtlCaptureStackBackTrace(0, 24, stack, nullptr);
			for (int i = 0; i < count; ++i) {
				frames += " " + where(stack[i]);
			}
			REX::ERROR("game items: fault {:08X} at {}, {} {:X}; stack:{}", static_cast<std::uint32_t>(record.ExceptionCode), where(record.ExceptionAddress),
				record.NumberParameters > 1 && record.ExceptionInformation[0] ? "writing" : "reading", record.NumberParameters > 1 ? record.ExceptionInformation[1] : 0, frames);
			return EXCEPTION_CONTINUE_SEARCH;
		}

		// Lets go of the models, their textures and the hidden references that the game keeps for them.
		void LetGo()
		{
			for (auto& [number, place] : places) {
				TakeAway(place);
				if (place.manager && std::exchange(place.started, false)) {
					place.manager->End3D();
				}
				place.key.clear();
				place.next.reset();
				place.loading = place.failed = false;
			}
			lit = false;
		}

		struct Moved
		{
			RE::NiPointer<RE::NiLight> light;
			RE::NiPoint3               at;  // where it belongs
			float                      dimmer;
		};
		std::vector<Moved> moved;

		void PutLightsBack()
		{
			for (auto& [light, at, dimmer] : moved) {
				light->local.translate = at;
				light->dimmer = dimmer;
				Update(*light);
			}
			moved.clear();
		}

		// Each light stays as far from the point as it was, but comes round to the camera's side of it, a little above.
		// The camera stands at the origin and looks along y.
		void LightsInFront(RE::Interface3D::Renderer& a_renderer, const RE::NiPoint3& a_point)
		{
			// The items' lights made the figure very bright from the front.
			const auto part = REX::W32::GetPrivateProfileIntA("Trial", "iRigLightPercent", 45, INI_FILE) / 100.0f;
			static int told = 0;
			const bool tell = told++ < 2;
			for (auto& entry : a_renderer.offscreenLights) {
				auto* const light = entry.light.get();
				if (!light) {
					continue;
				}
				const auto at = light->local.translate;
				const auto from = at - a_point;
				const auto far = from.Length();
				RE::NiPoint3 to{ from.x * 0.25f, -far, from.z * 0.25f + far * 0.25f };
				const auto length = to.Length();
				if (length > 0) {
					to *= far / length;
				}
				if (tell) {
					REX::INFO("game items: light of type {} at {:.0f} {:.0f} {:.0f} from the figure, strength {:.2f}, color {:.2f} {:.2f} {:.2f}", entry.type.underlying(),
						from.x, from.y, from.z, light->dimmer, light->diff.r, light->diff.g, light->diff.b);
				}
				moved.push_back({ entry.light, at, light->dimmer });
				light->local.translate = a_point + to;
				light->dimmer *= part;
				Update(*light);
			}
			if (tell) {
				REX::INFO("game items: {} lights, {} light from a direction", a_renderer.offscreenLights.size(), a_renderer.directionalLight ? "a" : "no");
			}
		}

		void Handle(const char* a_text);

		void OnPage(const char* a_text, void*)
		{
			__try {
				Handle(a_text);
			} __except (Fault(GetExceptionInformation())) {
			}
		}

		void Handle(const char* a_text)
		{
			const std::string_view text{ a_text ? a_text : "" };
			const std::scoped_lock guard{ lock };
			if (!open) {
				return;
			}
			if (text == "switch") {
				on = !on;
				heard = steps = 0;
				REX::INFO("game items: now the pictures are {}", on ? "the game's" : "PrismaUI's");
				if (on && !Prepare()) {
					on = false;
				}
				Refresh();
				told.clear();
				Tell();
			} else if (on && text.starts_with("show ")) {
				steps = 0;
				if (heard++ < 20) {
					REX::INFO("game items: the page asks: {}", text);
				}
				Want(text.substr(5));
				told.clear();
				Step();
			} else if (on && text == "step") {
				if (steps++ == 0 && heard <= 20) {
					REX::INFO("game items: the first step, {} places", places.size());
				}
				if (!viaTasks) {
					Step();
					return;
				}
				F4SE::GetTaskInterface()->AddTask([] {
					const std::scoped_lock held{ lock };
					if (open && on) {
						static bool said = false;
						if (!std::exchange(said, true)) {
							REX::INFO("game items: the game's tasks move the loading on");
						}
						Step();
					}
				});
			}
		}
	}

	void Bind(PRISMA_UI_API::IVPrismaUI11& a_prisma, std::uint64_t a_view, LookUp* a_lookUp)
	{
		prisma = &a_prisma;
		view = a_view;
		lookUp = a_lookUp;
		prisma->BindGameThreadUIEvent(view, "gameItems", OnPage, nullptr);
	}

	void Open()
	{
		const auto setting = REX::W32::GetPrivateProfileIntA("Trial", "iItemPictures", 0, INI_FILE);
		if (setting == 0 || !prisma) {
			return;
		}
		const std::scoped_lock guard{ lock };
		open = true;
		viaTasks = false;
		on = setting == 2 && Prepare();
		told.clear();
		Tell();
	}

	void Close()
	{
		const std::scoped_lock guard{ lock };
		if (!std::exchange(open, false)) {
			return;
		}
		on = false;
		Refresh();
		LetGo();
		if (guest && guest->parent == scene.get()) {
			scene->DetachChild(guest.get());
		}
		guest.reset();
		PutLightsBack();
		if (auto* const renderer = Renderer()) {
			renderer->Offscreen_SetBackgroundColor(BACKGROUND);
		}
	}

	Guest Show(RE::NiAVObject* a_model, const RE::NiColorA* a_background, const RE::NiPoint3* a_front)
	{
		const std::scoped_lock guard{ lock };
		if (guest && guest->parent == scene.get()) {
			scene->DetachChild(guest.get());
		}
		guest.reset(a_model);
		const bool shows = open && on && scene;
		if (shows && guest) {
			scene->AttachChild(guest.get(), true);
		} else {
			guest.reset();
		}
		if (auto* const renderer = Renderer()) {
			// In case a new color counts only from the next Enable. Refresh starts it again.
			renderer->Disable();
			renderer->Offscreen_SetBackgroundColor(guest && a_background ? *a_background : BACKGROUND);
			PutLightsBack();
			if (guest && a_front) {
				LightsInFront(*renderer, *a_front);
			}
		}
		if (scene) {
			Refresh();
		}
		return { shows, lit };
	}
}
