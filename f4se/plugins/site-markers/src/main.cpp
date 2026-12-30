#include "Geometry.h"
#include "Store.h"

#include <GameThread.h>
#include <Startup.h>

#include <set>

// The PrismaUI header brings in Windows.h. Without this its ERROR macro breaks REX::ERROR.
#define NOGDI
#include "PrismaUI_F4_API.h"

namespace
{
	using Json = Store::Json;
	using Geometry::Vec;

	enum class Action
	{
		kToggle,
		kPlace,
		kExtend,
		kEdit,
		kDelete,
		kUndo
	};

	std::atomic_int  key{ 0 };
	std::atomic_bool on{ false };      // marking: the keys below belong to us
	std::atomic_bool typing{ false };  // the note is open

	// The pause menu opens when Esc is let go, so the game must not see that of the Esc that closed the note.
	std::atomic_bool                                   escape{ false };
	std::atomic<std::chrono::steady_clock::time_point> noteChanged{};  // opened or closed, last time

	std::mutex          queueMutex;  // never held while doing anything else
	std::vector<Action> queue;

	// For everything below. PrismaUI's callbacks don't take it on its own thread, so it may be held while calling PrismaUI.
	std::recursive_mutex mutex;
	Store                store;
	bool                 opened{ false };  // the store has a file
	RE::TESFormID        place{ 0 };       // the worldspace or interior it is for
	std::uint32_t        current{ 0 };     // the marker that gets more points
	std::uint32_t        aimed{ 0 };       // the marker nearest to the middle of the screen
	std::uint32_t        noted{ 0 };       // the marker whose note is open or about to be
	bool                 fresh{ false };   // and it was just placed

	Vec   ToVec(const RE::NiPoint3& a_point) { return { a_point.x, a_point.y, a_point.z }; }
	Json  ToJson(const Vec& a_vec) { return { a_vec.x, a_vec.y, a_vec.z }; }
	Vec   Position(const Json& a_point) { const auto at = a_point.at("pos").get<std::array<float, 3>>(); return { at[0], at[1], at[2] }; }

	std::string Now()
	{
		return std::format("{:%FT%TZ}", std::chrono::floor<std::chrono::seconds>(std::chrono::system_clock::now()));
	}

	void Tell(const std::string& a_text)
	{
		REX::INFO("{}", a_text);
		RE::SendHUDMessage::ShowHUDMessage(a_text.c_str(), nullptr, false, false);
	}

	std::string Text(const char* a_text) { return a_text ? a_text : ""; }

	// ---- What is out there ----

	// The plugin a form comes from and its number there, which don't depend on the load order.
	Json Origin(const RE::TESForm& a_form)
	{
		const auto file = a_form.IsCreated() ? nullptr : a_form.GetFile(0);
		if (!file) {
			return nullptr;  // made by the running game, so it is in no plugin
		}
		return { { "plugin", std::string{ file->GetFilename() } }, { "id", std::format("{:06X}", a_form.GetFormID() & (file->IsLight() ? 0xFFF : 0xFFFFFF)) } };
	}

	Json Describe(RE::TESObjectREFR& a_ref)
	{
		Json       base = nullptr;
		const auto object = a_ref.GetObjectReference();
		if (object) {
			const auto model = RE::fallout_cast<RE::TESModel*>(object);
			base = { { "form", Origin(*object) }, { "type", Text(object->GetFormTypeString()) }, { "editor_id", Text(object->GetFormEditorID()) },
				{ "name", std::string{ RE::TESFullName::GetFullName(*object) } }, { "model", model ? Text(model->GetModel()) : "" } };
		}
		return { { "form", Origin(a_ref) }, { "runtime_id", std::format("{:08X}", a_ref.GetFormID()) }, { "base", std::move(base) },
			{ "pos", ToJson(ToVec(a_ref.GetPosition())) }, { "rot", ToJson(ToVec(a_ref.GetAngle())) }, { "scale", a_ref.refScale / 100.0f } };
	}

	// The sky and effects such as fog have boxes around half the map.
	bool IsScenery(std::string a_model, const Geometry::Box& a_box)
	{
		constexpr float LARGEST{ 10000.0f };
		std::ranges::transform(a_model, a_model.begin(), [](unsigned char c) { return c == '/' ? '\\' : static_cast<char>(std::tolower(c)); });
		const auto size = (a_box.most - a_box.least) * a_box.scale;
		return a_model.starts_with("sky\\") || a_model.starts_with("effects\\") || std::max({ size.x, size.y, size.z }) > LARGEST;
	}

	// The objects whose box is around the point. The game merges many of its buildings and rocks into one shape per cell,
	// and what the ray hits then doesn't say which object it was. Only statics are merged, so they come first, and among
	// them the smallest.
	Json Around(const Vec& a_point)
	{
		constexpr float       REACH{ 8192.0f };
		constexpr float       MARGIN{ 8.0f };
		constexpr std::size_t MOST{ 6 };

		std::vector<std::tuple<bool, float, RE::TESObjectREFR*>> found;
		const auto                                               tes = RE::TES::GetSingleton();
		if (!tes) {
			return Json::array();
		}
		tes->ForEachReferenceInRange(RE::NiPoint3{ a_point.x, a_point.y, a_point.z }, REACH, [&](RE::TESObjectREFR* a_ref) {
			const auto object = a_ref && !a_ref->IsDeleted() && !a_ref->IsDisabled() ? a_ref->GetObjectReference() : nullptr;
			const auto model = object && !a_ref->IsActor() ? RE::fallout_cast<RE::TESModel*>(object) : nullptr;
			if (!model || Text(model->GetModel()).empty()) {
				return RE::BSContainer::ForEachResult::kContinue;
			}
			const auto&         bound = object->boundData;
			const Geometry::Box box{
				{ static_cast<float>(bound.boundMin.x), static_cast<float>(bound.boundMin.y), static_cast<float>(bound.boundMin.z) },
				{ static_cast<float>(bound.boundMax.x), static_cast<float>(bound.boundMax.y), static_cast<float>(bound.boundMax.z) },
				ToVec(a_ref->GetPosition()), ToVec(a_ref->GetAngle()), a_ref->refScale / 100.0f
			};
			if (box.Volume() > 0.0f && box.Holds(a_point, MARGIN) && !IsScenery(Text(model->GetModel()), box)) {
				found.emplace_back(!object->Is(RE::ENUM_FORM_ID::kSTAT, RE::ENUM_FORM_ID::kSCOL), box.Volume(), a_ref);
			}
			return RE::BSContainer::ForEachResult::kContinue;
		});
		std::ranges::sort(found);
		auto out = Json::array();
		for (std::size_t i = 0; i < found.size() && i < MOST; ++i) {
			out.push_back(Describe(*std::get<2>(found[i])));
		}
		return out;
	}

	// Boxes that only the game's scripts and rooms use. A bullet's ray stops at some of them, but nobody can see them.
	bool IsUnseen(RE::COL_LAYER a_layer)
	{
		switch (a_layer) {
		case RE::COL_LAYER::kTrigger:
		case RE::COL_LAYER::kNonCollidable:
		case RE::COL_LAYER::kCloudTrap:
		case RE::COL_LAYER::kPortal:
		case RE::COL_LAYER::kAcousticSpace:
		case RE::COL_LAYER::kActorZone:
		case RE::COL_LAYER::kProjectileZone:
		case RE::COL_LAYER::kGasTrap:
		case RE::COL_LAYER::kInvisibleWall:
		case RE::COL_LAYER::kCharController:
		case RE::COL_LAYER::kStairHelper:
		case RE::COL_LAYER::kAvoidBox:
		case RE::COL_LAYER::kCollisionBox:
		case RE::COL_LAYER::kDoorDetection:
			return true;
		default:
			return false;
		}
	}

	const RE::NiCamera* Eye()
	{
		return RE::Main::WorldRootCamera();
	}

	Geometry::View ViewOf(const RE::NiCamera& a_camera)
	{
		Geometry::View::Matrix matrix;
		for (std::size_t row = 0; row < 4; ++row) {
			std::ranges::copy(a_camera.worldToCam[row], matrix[row].begin());
		}
		return Geometry::View{ matrix };
	}

	// What is in the middle of the screen, as a point of a marker. Null if nothing solid is there.
	Json Look(RE::PlayerCharacter& a_player)
	{
		constexpr float FAR_AWAY{ 30000.0f };  // more than the game has loaded around the player

		const auto cell = a_player.GetParentCell();
		const auto camera = Eye();
		const auto forward = camera ? ViewOf(*camera).Forward() : std::nullopt;
		if (!cell || !forward) {
			REX::ERROR("no camera to look from");
			return nullptr;
		}
		const auto eye = ToVec(camera->world.translate);
		const auto end = eye + *forward * FAR_AWAY;
		auto       from = eye;
		for (int i = 0; i < 40; ++i) {
			RE::bhkPickData pick;
			pick.SetStartEnd({ from.x, from.y, from.z }, { end.x, end.y, end.z });
			// Stops at what stops a bullet, so also at loose items.
			pick.castQuery.m_filterData.m_collisionFilterInfo.storage = std::to_underlying(RE::COL_LAYER::kProjectile);
			const auto object = cell->Pick(pick);
			if (!pick.HasHit()) {
				return nullptr;
			}
			const auto hit = from + (end - from) * pick.GetHitFraction();
			const auto ref = object ? RE::TESObjectREFR::FindReferenceFor3D(object) : nullptr;
			const auto layer = pick.result.hitBodyInfo.shapeCollisionFilterInfo.storage.GetCollisionLayer();
			// In third person the player stands in the way. Around the loaded area is a wall without a layer or an object.
			if (ref == &a_player || IsUnseen(layer) || (!ref && layer == RE::COL_LAYER::kUnidentified)) {
				from = hit + *forward * 5.0f;
				continue;
			}
			const auto& normal = pick.result.normal;
			const bool  land = !ref && (layer == RE::COL_LAYER::kTerrain || layer == RE::COL_LAYER::kGround);
			return { { "pos", ToJson(hit) }, { "normal", { normal[0], normal[1], normal[2] } }, { "surface", land ? "land" : "object" },
				{ "layer", std::to_underlying(layer) }, { "hit", ref ? Describe(*ref) : Json(nullptr) }, { "near", Around(hit) },
				{ "eye", ToJson(eye) }, { "direction", ToJson(*forward) }, { "player", ToJson(ToVec(a_player.GetPosition())) },
				{ "cell", { { "form", Origin(*cell) }, { "editor_id", Text(cell->GetFormEditorID()) } } } };
		}
		return nullptr;
	}

	// ---- The file ----

	std::string FileName(const std::string& a_editorID, const RE::TESForm& a_form)
	{
		auto name = a_editorID.empty() ? std::format("{:08X}", a_form.GetFormID()) : a_editorID;
		std::ranges::replace_if(name, [](char c) { return !std::isalnum(static_cast<unsigned char>(c)) && c != '_' && c != '-'; }, '_');
		return name + ".json";
	}

	// Opens the list of the worldspace or interior the player is in. False if there is none to write to.
	bool OpenPlace(RE::PlayerCharacter& a_player, bool a_again)
	{
		const auto cell = a_player.GetParentCell();
		const auto world = cell && !cell->IsInterior() ? a_player.GetWorldSpace() : nullptr;
		const auto form = world ? static_cast<const RE::TESForm*>(world) : cell;
		if (!form) {
			return false;
		}
		if (opened && place == form->GetFormID() && !a_again) {
			return true;
		}
		opened = false;
		current = aimed = 0;
		place = form->GetFormID();
		const auto folder = Startup::LogFolder();
		if (!folder) {
			Tell("Markers: the Documents folder can't be found");
			return false;
		}
		const auto id = Text(world ? world->editorID.c_str() : cell->GetFormEditorID());
		const auto file = *folder / (Startup::CopyFolder() + "SiteMarkers") / FileName(id, *form);
		try {
			if (!store.Open(file, { { "type", world ? "worldspace" : "interior" }, { "editor_id", id }, { "form", Origin(*form) } })) {
				Tell("Markers: the old list can't be read. It was kept, and this one starts empty");
			}
			opened = true;
			REX::INFO("{}: {} markers", store.File().string(), store.Markers().size());
		} catch (const std::exception& error) {
			REX::ERROR("{}: {}", file.string(), error.what());
			Tell("Markers: the list can't be opened, see SiteMarkers.log");
		}
		return opened;
	}

	// ---- The pages ----

	constexpr const char* MARKS_PAGE{ "SiteMarkers/marks.html" };
	constexpr const char* NOTE_PAGE{ "SiteMarkers/note.html" };

	PRISMA_UI_API::IVPrismaUI11* prisma{ nullptr };
	PrismaView                   marks{ 0 };
	PrismaView                   note{ 0 };
	std::atomic_bool             marksReady{ false };
	std::atomic_bool             noteReady{ false };
	std::string                  sentFrame;

	void LogPage(PrismaView a_view)
	{
		prisma->RegisterConsoleCallback(a_view, [](PrismaView, PRISMA_UI_API::ConsoleMessageLevel, const char* a_message) {
			REX::INFO("page: {}", a_message ? a_message : "");
		});
	}

	void Call(PrismaView a_view, const char* a_function, const Json& a_value)
	{
		prisma->InteropCall(a_view, a_function, a_value.dump(-1, ' ', false, Json::error_handler_t::replace).c_str());
	}

	// The numbers and notes, whenever the list changed.
	void SendList()
	{
		sentFrame.clear();
		if (!prisma || !marksReady || !prisma->IsValid(marks)) {
			return;
		}
		auto list = Json::array();
		for (const auto& marker : store.Markers()) {
			list.push_back({ { "id", marker["id"] }, { "note", marker["note"] } });
		}
		Call(marks, "showList", list);
	}

	void Changed()
	{
		try {
			store.Save();
		} catch (const std::exception& error) {
			REX::ERROR("{}: {}", store.File().string(), error.what());
			Tell("Markers: SAVING FAILED, see SiteMarkers.log");
		}
		SendList();
	}

	// Where each marker is on screen right now.
	void SendFrame()
	{
		constexpr float PER_METER{ 70.0f };
		constexpr float SHOWN{ 400.0f * PER_METER };
		constexpr float AIM{ 0.06f };  // of the screen's height

		const auto camera = Eye();
		if (!camera) {
			return;
		}
		const auto view = ViewOf(*camera);
		const auto eye = ToVec(camera->world.translate);
		const auto wide = camera->viewFrustum.top != 0.0f ? std::abs(camera->viewFrustum.right / camera->viewFrustum.top) : 16.0f / 9.0f;
		const auto round = [](float a_value) { return std::round(a_value * 10000.0f) / 10000.0f; };
		const auto onScreen = [](const Geometry::Spot& a_spot) { return a_spot.x > -0.1f && a_spot.x < 1.1f && a_spot.y > -0.1f && a_spot.y < 1.1f; };

		auto  points = Json::array(), lines = Json::array();
		float nearest = AIM;
		aimed = 0;
		for (const auto& marker : store.Markers()) {
			const auto         id = marker["id"].get<std::uint32_t>();
			std::optional<Vec> before;
			for (const auto& point : marker["points"]) {
				const auto at = Position(point);
				const auto away = (at - eye).Length();
				const auto spot = away < SHOWN ? view.Project(at) : std::nullopt;
				if (spot && onScreen(*spot)) {
					points.push_back({ id, !before, round(spot->x), round(spot->y), std::lround(away / PER_METER) });
					const auto off = std::hypot((spot->x - 0.5f) * wide, spot->y - 0.5f);
					if (off < nearest) {
						nearest = off;
						aimed = id;
					}
				}
				if (const auto line = before && away < SHOWN ? view.Project(*before, at) : std::nullopt) {
					lines.push_back({ round((*line)[0].x), round((*line)[0].y), round((*line)[1].x), round((*line)[1].y) });
				}
				before = at;
			}
		}
		if (!prisma || !marksReady || !prisma->IsValid(marks)) {
			return;
		}
		const Json frame{ { "points", std::move(points) }, { "lines", std::move(lines) }, { "aimed", aimed }, { "current", current } };
		if (auto text = frame.dump(); text != sentFrame) {
			prisma->InteropCall(marks, "showFrame", text.c_str());
			sentFrame = std::move(text);
		}
	}

	void CloseNote()
	{
		noted = 0;
		noteChanged = std::chrono::steady_clock::now();
		if (typing.exchange(false) && prisma && prisma->IsValid(note)) {
			prisma->Unfocus(note);
			prisma->Hide(note);
		}
	}

	void OnSave(const char* a_text, void*)
	{
		const std::scoped_lock lock{ mutex };
		if (typing && noted && store.SetNote(noted, Text(a_text), Now(), fresh)) {
			REX::INFO("note of marker {}: {}", noted, Text(a_text));
			Changed();
		}
		CloseNote();
	}

	// Esc: a marker that was just placed goes again, an older one keeps its note.
	void OnCancel(const char*, void*)
	{
		const std::scoped_lock lock{ mutex };
		if (typing && noted && fresh && store.Undo()) {
			REX::INFO("marker {} called off", noted);
			current = 0;
			Changed();
		}
		escape = true;
		CloseNote();
	}

	void EnsurePages()
	{
		if (!prisma) {
			return;
		}
		if (!marks || !prisma->IsValid(marks)) {
			marksReady = false;
			marks = prisma->CreateView(MARKS_PAGE, [](PrismaView a_view) {
				LogPage(a_view);
				marksReady = true;
			});
			if (marks) {
				prisma->SetViewRole(marks, PRISMA_UI_API::ViewRole::kWidget);
				prisma->Hide(marks);
			}
		}
		if (!note || !prisma->IsValid(note)) {
			noteReady = false;
			typing = false;
			note = prisma->CreateView(NOTE_PAGE, [](PrismaView a_view) {
				LogPage(a_view);
				prisma->BindGameThreadUIEvent(a_view, "gameSave", OnSave, nullptr);
				prisma->BindGameThreadUIEvent(a_view, "gameCancel", OnCancel, nullptr);
				noteReady = true;
			});
			if (note) {
				prisma->SetViewRole(note, PRISMA_UI_API::ViewRole::kPanel);
				prisma->SetViewOwnsEscape(note, true);
				prisma->Hide(note);
			}
		}
		if (!marks || !note) {
			REX::ERROR("PrismaUI could not load the pages");
		}
	}

	// Asks for the note. It opens as soon as the page is ready.
	void WantNote(std::uint32_t a_id, bool a_fresh)
	{
		noted = a_id;
		fresh = a_fresh;
		if (!prisma || !note) {
			noted = 0;
			Tell(std::format("Marker {} has no note, because PrismaUI is missing", a_id));
		}
	}

	void OpenNote()
	{
		const auto marker = store.Find(noted);
		if (!marker || !prisma->IsValid(note)) {
			noted = 0;
			return;
		}
		// What it is about, in words that the game has.
		const auto& point = marker->at("points").at(0);
		auto        what = point.value("surface", "") == "land" ? std::string{ "land" } : std::string{ "unknown object" };
		const Json* object = point.contains("hit") && point["hit"].is_object() ? &point["hit"] : nullptr;
		const bool  sure = object != nullptr;
		if (!object && what != "land" && point.contains("near") && !point["near"].empty()) {
			object = &point["near"][0];
		}
		if (object && (*object)["base"].is_object()) {
			const auto& base = (*object)["base"];
			what = base.value("name", "");
			if (what.empty()) {
				what = base.value("editor_id", "");
			}
			if (what.empty()) {
				what = std::filesystem::path{ base.value("model", "") }.stem().string();
			}
			what += sure ? "" : " (probably)";
		}
		prisma->Show(note);
		if (!prisma->Focus(note, true)) {
			prisma->Hide(note);
			Tell(std::format("Marker {} is placed, but PrismaUI did not open the note", noted));
			noted = 0;
			return;
		}
		noteChanged = std::chrono::steady_clock::now();
		typing = true;
		Call(note, "showNote", { { "id", noted }, { "note", (*marker)["note"] }, { "what", what }, { "fresh", fresh } });
	}

	// ---- What the keys do ----

	void Switch(RE::PlayerCharacter& a_player, bool a_on)
	{
		if (a_on && !OpenPlace(a_player, true)) {
			return;
		}
		on = a_on;
		REX::INFO("marking {}", a_on ? "on" : "off");
		if (a_on) {
			EnsurePages();
			SendList();
		} else {
			CloseNote();
		}
		if (prisma && prisma->IsValid(marks)) {
			a_on ? prisma->Show(marks) : prisma->Hide(marks);
		} else {
			Tell(a_on ? "Marking on. Without PrismaUI the markers don't show" : "Marking off");
		}
	}

	void Do(RE::PlayerCharacter& a_player, Action a_action)
	{
		if (a_action == Action::kToggle) {
			Switch(a_player, !on);
			return;
		}
		if (!on || typing || noted || !OpenPlace(a_player, false)) {
			return;
		}
		switch (a_action) {
		case Action::kPlace:
		case Action::kExtend:
			if (auto point = Look(a_player); point.is_null()) {
				Tell("Nothing solid there. Go closer");
			} else if (a_action == Action::kExtend && store.Extend(current, point, Now())) {
				REX::INFO("marker {} gets a point at {}", current, point["pos"].dump());
				Changed();
			} else {
				current = store.Add(std::move(point), Now());
				REX::INFO("marker {}: {}", current, store.Find(current)->at("points").at(0).dump());
				Changed();
				WantNote(current, true);
			}
			break;
		case Action::kEdit:
			if (aimed) {
				current = aimed;
				WantNote(aimed, false);
			}
			break;
		case Action::kDelete:
			if (const auto id = aimed; id && store.Delete(id)) {
				Tell(std::format("Marker {} deleted. Backspace brings it back", id));
				Changed();
			}
			break;
		case Action::kUndo:
			if (store.Undo()) {
				Tell("Undone");
				Changed();
			}
			break;
		default:
			break;
		}
		if (!store.Find(current)) {
			current = 0;
		}
	}

	void Run()
	{
		const auto player = RE::PlayerCharacter::GetSingleton();
		if (!player || !player->GetParentCell()) {
			return;
		}
		std::vector<Action> actions;
		{
			const std::scoped_lock lock{ queueMutex };
			actions.swap(queue);
		}
		const std::scoped_lock lock{ mutex };
		try {
			for (const auto action : actions) {
				Do(*player, action);
			}
			if (!on) {
				return;
			}
			const auto before = place;
			if (!OpenPlace(*player, false)) {
				return;
			}
			if (static bool shown = false; before != place || shown != marksReady) {
				shown = marksReady;
				SendList();
			}
			if (noted && !typing && noteReady) {
				OpenNote();
			}
			SendFrame();
		} catch (const std::exception& error) {
			// Such as a hand-edited file with a field of the wrong kind. The list on disk stays as it is.
			REX::ERROR("marking stopped: {}", error.what());
			Switch(*player, false);
			Tell("Marking stopped, see SiteMarkers.log");
		}
	}

	std::atomic<std::chrono::steady_clock::time_point> updated{};  // the player, last time

	// Start() runs on a loading thread while the main thread already calls some of these functions each frame. So the
	// game's own function has to be known before the hook is in the table, or a call in between goes to address 0.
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
			updated = std::chrono::steady_clock::now();
			GameThread::Check("player update");
			Run();
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// ---- Keys ----

	std::optional<Action> ActionOf(const RE::ButtonEvent& a_event)
	{
		if (a_event.device == RE::INPUT_DEVICE::kMouse) {
			switch (a_event.idCode) {
			case 0x000:
			case 0x100:
				return Action::kPlace;
			case 0x001:
			case 0x101:
				return Action::kExtend;
			default:
				return std::nullopt;
			}
		}
		if (a_event.device == RE::INPUT_DEVICE::kKeyboard) {
			switch (a_event.idCode) {
			case 'E':
				return Action::kEdit;
			case 0x2E:
				return Action::kDelete;
			case 0x08:
				return Action::kUndo;
			default:
				break;
			}
		}
		return std::nullopt;
	}

	// Finds newly pressed keys itself, because another plugin's or the game's own handler can take an event before ours.
	void ReadKeys(const RE::InputEvent* a_queue)
	{
		static std::set<std::pair<std::int32_t, std::int32_t>> down;  // only used on the thread that handles input

		const auto ui = RE::UI::GetSingleton();
		if (!ui || ui->GameIsPaused() || typing) {
			down.clear();
			return;
		}
		for (auto event = a_queue; event; event = event->next) {
			const auto button = event->As<RE::ButtonEvent>();
			if (!button) {
				continue;
			}
			const std::pair id{ std::to_underlying(button->device.get()), button->idCode };
			if (!button->QPressed()) {
				down.erase(id);
				continue;
			}
			// With time stopped, the time a button was held can't be relied on alone.
			const bool added = down.insert(id).second;
			if (!added && !button->QJustPressed()) {
				continue;
			}
			std::optional<Action> action;
			if (key != 0 && button->device == RE::INPUT_DEVICE::kKeyboard && button->idCode == key) {
				// The workshop and conversations use the mouse and E themselves.
				if (on || !(ui->GetMenuOpen("WorkshopMenu") || ui->GetMenuOpen("DialogueMenu") || ui->GetMenuOpen("PipboyMenu"))) {
					action = Action::kToggle;
				}
			} else if (on) {
				action = ActionOf(*button);
				if (action || button->device == RE::INPUT_DEVICE::kMouse) {
					REX::INFO("pressed {:X} on device {}, held {:.3f}", id.second, id.first, button->heldDownSecs);
				}
			}
			if (action) {
				const std::scoped_lock lock{ queueMutex };
				queue.push_back(*action);
			}
		}
	}

	// Hands the events on without some of them. The list belongs to the game and others read it too, so it is put back.
	template <class Original, class Filter>
	void HandOn(Original& a_original, RE::BSInputEventReceiver* a_receiver, const RE::InputEvent* a_queue, Filter a_withheld)
	{
		std::vector<std::pair<RE::InputEvent*, RE::InputEvent*>> links;
		RE::InputEvent*                                          first = nullptr;
		RE::InputEvent*                                          last = nullptr;
		for (auto event = const_cast<RE::InputEvent*>(a_queue); event; event = event->next) {
			links.emplace_back(event, event->next);
		}
		for (const auto& [event, next] : links) {
			const auto button = event->As<RE::ButtonEvent>();
			if (button && a_withheld(*button)) {
				continue;
			}
			(last ? last->next : first) = event;
			last = event;
		}
		if (last) {
			last->next = nullptr;
		}
		a_original(a_receiver, first);
		for (const auto& [event, next] : links) {
			event->next = next;
		}
	}

	// The press itself passes: it opens nothing, and PrismaUI may need it.
	bool IsNotesEscape(const RE::ButtonEvent& a_event)
	{
		using namespace std::chrono_literals;

		if (a_event.device != RE::INPUT_DEVICE::kKeyboard || a_event.idCode != 0x1B) {
			return false;
		}
		if (a_event.QJustPressed()) {
			// The press that closed the note can arrive here a little after the note is gone.
			if (!typing && std::chrono::steady_clock::now() - noteChanged.load() > 400ms) {
				escape = false;
			}
			return false;
		}
		const bool ours = typing || escape;
		if (!a_event.QPressed()) {
			escape = false;
		}
		return ours;
	}

	// Another menu can take the keyboard from the note. Then it would stay on screen, and nothing could close it.
	void CloseLostNote()
	{
		using namespace std::chrono_literals;

		if (typing && std::chrono::steady_clock::now() - noteChanged.load() > 1s) {
			const std::scoped_lock lock{ mutex };
			if (typing && prisma && !prisma->HasFocus(note)) {
				REX::INFO("the note of marker {} lost the keyboard and is closed", noted);
				CloseNote();
			}
		}
	}

	struct MenuInput
	{
		static void Hook(RE::BSInputEventReceiver* a_receiver, const RE::InputEvent* a_queue)
		{
			using namespace std::chrono_literals;

			ReadKeys(a_queue);
			HandOn(original, a_receiver, a_queue, IsNotesEscape);
			CloseLostNote();
			// The free camera stops the player's update, but the menus still get their input. So then this does the work.
			const auto ui = RE::UI::GetSingleton();
			if (ui && !ui->GameIsPaused() && std::chrono::steady_clock::now() - updated.load() > 250ms) {
				Run();
			}
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// While marking, neither the player's controls nor the camera see our keys. So the gun doesn't fire, doors stay shut,
	// and the free camera, which the mouse buttons move up and down, stays where it is.
	template <int Receiver>
	struct Withheld
	{
		static void Hook(RE::BSInputEventReceiver* a_receiver, const RE::InputEvent* a_queue)
		{
			if (!on) {
				original(a_receiver, a_queue);
				return;
			}
			// Letting go passes, in case the button was already down when marking began.
			HandOn(original, a_receiver, a_queue, [](const RE::ButtonEvent& a_event) { return a_event.QPressed() && ActionOf(a_event).has_value(); });
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// ---- Start ----

	void LoadSettings()
	{
		// In the order of the dropdown in MCM's config.json. Windows virtual key codes.
		static constexpr std::array<std::int32_t, 8> KEYS{ 0, 0x71, 0x72, 0x73, 0x75, 0x76, 0x77, 0x79 };

		const auto value = static_cast<std::int32_t>(REX::W32::GetPrivateProfileIntA("Markers", "iKey", 5, ".\\Data\\MCM\\Config\\SiteMarkers\\settings.ini"));
		const auto index = static_cast<std::int32_t>(REX::W32::GetPrivateProfileIntA("Markers", "iKey", value, ".\\Data\\MCM\\Settings\\SiteMarkers.ini"));
		key = index >= 0 && index < static_cast<std::int32_t>(KEYS.size()) ? KEYS[static_cast<std::size_t>(index)] : 0;
		REX::INFO("key {} starts and ends marking", key.load());
	}

	// MCM opens from the pause menu and saves each change right away.
	class MenuSink : public RE::BSTEventSink<RE::MenuOpenCloseEvent>
	{
		RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent& a_event, RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override
		{
			if (!a_event.opening && a_event.menuName == std::string_view{ "PauseMenu" }) {
				GameThread::AddTask("settings", LoadSettings);
			}
			return RE::BSEventNotifyControl::kContinue;
		}
	};

	void Start()
	{
		LoadSettings();
		prisma = PRISMA_UI_API::RequestPluginAPI<PRISMA_UI_API::IVPrismaUI11>();
		if (!prisma) {
			REX::ERROR("PrismaUI is missing or older than this needs, so markers don't show and get no notes");
		}
		static MenuSink menuSink;
		if (const auto ui = RE::UI::GetSingleton()) {
			ui->RegisterSink(&menuSink);
		}
		Install<MenuInput>(RE::VTABLE::MenuControls[0], 0);
		Install<Withheld<0>>(RE::VTABLE::PlayerControls[0], 0);
		Install<Withheld<1>>(RE::VTABLE::PlayerCamera[1], 0);
		Install<PlayerUpdate>(RE::PlayerCharacter::VTABLE[0], 0xCF);
		REX::INFO("ready");
	}

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		if (a_message->type == F4SE::MessagingInterface::kGameDataReady) {
			if (static bool started = false; a_message->data && !std::exchange(started, true)) {
				Start();
			}
		} else if (a_message->type == F4SE::MessagingInterface::kPreLoadGame) {
			const std::scoped_lock lock{ mutex };
			CloseNote();
			on = false;
			opened = false;
			if (prisma && prisma->IsValid(marks)) {
				prisma->Hide(marks);
			}
		}
	}
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "SiteMarkers";
	a_info->version = 4;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se);
	F4SE::GetMessagingInterface()->RegisterListener(OnMessage);
	return true;
}
