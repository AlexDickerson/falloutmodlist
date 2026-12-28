#include "Distance.h"
#include "Edge.h"
#include "Json.h"
#include "Outline.h"
#include "Retreat.h"

#include <GameThread.h>
#include <Startup.h>

#include <chrono>
#include <fstream>
#include <numbers>
#include <numeric>

// The PrismaUI header brings in Windows.h. Without this its ERROR macro breaks REX::ERROR.
#define NOGDI
#include "PrismaUI_F4_API.h"

namespace
{
	constexpr const char*   PAGE{ "Areas/index.html" };
	constexpr const char*   AREAS_FILE{ "Data\\F4SE\\Plugins\\Areas.txt" };
	constexpr const char*   SETTINGS_FILE{ ".\\Data\\F4SE\\Plugins\\Areas.ini" };
	constexpr RE::TESFormID COMMONWEALTH{ 0x3C };

	std::vector<Outline::Area> areas;  // filled once, before any save loads
	std::atomic_bool           inGame{ false };

	// Settings
	bool  stopAtEdge{ true };
	bool  edgeHaze{ true };
	bool  hideDistance{ true };
	bool  resetFights{ true };
	bool  keepTrees{ true };
	bool  mapWhileLoading{ true };
	bool  logFrames{ false };
	float mapScale{ 20.0f };
	float kmPerHour{ 4.0f };

	// Only used by the player's update and by F4SE's tasks and page events, which don't overlap with it.
	const Outline::Area* current{ nullptr };
	RE::NiPoint3         last{};      // where the player was a frame ago
	RE::NiPoint3         safe{};      // a spot well inside the current area
	bool                 hasSafe{ false };

	struct Journey
	{
		const Outline::Area*  to;
		const Outline::Entry* entry;
		float                 hours;
		float                 startDay;  // in days since the game began
		float                 waited{ 0.0f };
		float                 there{ 0.0f };  // seconds since the arrival
	};
	std::optional<Journey> journey;

	// The travel map stays up on a journey, and the page moves the player's mark along the way.
	struct Trip
	{
		float waited{ 0.0f };   // seconds of play since the departure
		float settled{ 0.0f };  // and since the loading screen closed
		float ending{ 0.0f };   // and since the page was told of the arrival
		bool  told{ false };
	};
	std::optional<Trip> trip;
	std::atomic_bool    loading{ false };
	std::atomic_bool    loadSeen{ false };

	Outline::Point Flat(const RE::NiPoint3& a_point) { return { a_point.x, a_point.y }; }

	const Outline::Area* AreaAt(const RE::NiPoint3& a_point)
	{
		const auto it = std::ranges::find_if(areas, [&](const Outline::Area& a_area) { return a_area.Contains(Flat(a_point)); });
		return it != areas.end() ? &*it : nullptr;
	}

	void Say(const char* a_text)
	{
		RE::SendHUDMessage::ShowHUDMessage(a_text, nullptr, false, false);
	}

	float Today()
	{
		const auto calendar = RE::Calendar::GetSingleton();
		return calendar && calendar->gameDaysPassed ? calendar->gameDaysPassed->value : 0.0f;
	}

	// ---- The travel map ----

	PRISMA_UI_API::IVPrismaUI11* prisma{ nullptr };
	PrismaView                   view{ 0 };
	bool                         pageReady{ false };
	bool                         open{ false };

	RE::TESObjectREFR* Marker(const Outline::Entry& a_entry)
	{
		return RE::TESForm::GetFormByID<RE::TESObjectREFR>(a_entry.form);
	}

	// Where an entry is on the map. Nothing if the game doesn't have it.
	std::optional<Outline::Point> Where(const Outline::Area& a_area, const Outline::Entry& a_entry)
	{
		if (a_area.cell) {
			return RE::TESForm::GetFormByID<RE::TESObjectCELL>(a_area.cell) ? std::optional{ a_area.at } : std::nullopt;
		}
		const auto marker = Marker(a_entry);
		return marker ? std::optional{ Flat(marker->data.location) } : std::nullopt;
	}

	// Where the player is on the map. An interior has coordinates of its own.
	Outline::Point Here(const RE::PlayerCharacter& a_player)
	{
		return current && current->cell ? current->at : Flat(a_player.data.location);
	}

	std::string BuildJson(const RE::PlayerCharacter& a_player)
	{
		const auto  here = Here(a_player);
		std::string list;
		for (const auto& area : areas) {
			std::string outline, entries;
			for (const auto& point : area.outline) {
				outline += std::format("{}[{:.0f},{:.0f}]", outline.empty() ? "" : ",", point.x, point.y);
			}
			for (const auto& entry : area.entries) {
				if (const auto place = Where(area, entry)) {
					entries += std::format("{}{{\"id\":{},\"name\":{},\"x\":{:.0f},\"y\":{:.0f},\"hours\":{:.2f}}}", entries.empty() ? "" : ",", entry.form,
						JsonText(entry.name), place->x, place->y, Outline::Hours(here, *place, mapScale, kmPerHour));
				} else {
					REX::WARN("{}: there is no {:08X} for {}", area.name, entry.form, entry.name);
				}
			}
			list += std::format("{}{{\"name\":{},\"here\":{},\"outline\":[{}],\"entries\":[{}]}}", list.empty() ? "" : ",", JsonText(area.name), &area == current, outline, entries);
		}
		const auto calendar = RE::Calendar::GetSingleton();
		const auto color = [](const char* a_name, std::int32_t a_default) {
			const auto setting = RE::GetINISetting(a_name);
			return std::clamp(setting ? setting->GetInt() : a_default, 0, 255);
		};
		return std::format("{{\"color\":[{},{},{}],\"x\":{:.0f},\"y\":{:.0f},\"hour\":{:.2f},\"areas\":[{}]}}",
			color("iHUDColorR:Interface", 18), color("iHUDColorG:Interface", 255), color("iHUDColorB:Interface", 21),
			here.x, here.y, calendar && calendar->gameHour ? calendar->gameHour->value : 0.0f, list);
	}

	// With a_stay it gives the controls back but stays in view, for a journey.
	void Close(bool a_stay = false)
	{
		if (!open) {
			return;
		}
		open = false;
		if (prisma->IsValid(view)) {
			prisma->Unfocus(view);
			if (a_stay) {
				loadSeen = false;
				trip = Trip{};
				prisma->Show(view);
			} else {
				prisma->Hide(view);
			}
		}
		REX::INFO("travel map closed{}", a_stay ? ", but still in view" : "");
	}

	// Takes the map away at the end of a journey.
	void EndTrip(const char* a_why)
	{
		if (!trip) {
			return;
		}
		REX::INFO("travel map gone: {}, {:.1f} s after the departure without the loading", a_why, trip->waited);
		trip.reset();
		if (prisma->IsValid(view)) {
			prisma->Hide(view);
		}
	}

	// The page says when the mark has reached the destination. If it doesn't, the map still goes.
	void WatchTrip(float a_delta)
	{
		constexpr float NO_LOADING{ 6.0f };
		constexpr float NOT_THERE{ 3.0f };
		constexpr float NO_ANSWER{ 2.5f };
		trip->waited += a_delta;
		if (loading) {
			return;
		}
		trip->settled += loadSeen ? a_delta : 0.0f;
		if (trip->told) {
			trip->ending += a_delta;
			if (trip->ending > NO_ANSWER) {
				GameThread::AddTask("travel map end", []() { EndTrip("the page didn't answer"); });
			}
		} else if (!journey) {
			trip->told = true;
			GameThread::AddTask("travel map arrival", []() {
				if (trip && prisma->IsValid(view)) {
					prisma->InteropCall(view, "arrive", "");
				}
			});
		} else if (trip->settled > NOT_THERE || (!loadSeen && trip->waited > NO_LOADING)) {
			GameThread::AddTask("travel map end", []() { EndTrip("the player hasn't arrived"); });
		}
	}

	// Form ID of the entry to go to. To a marker, the game's own fast travel does the rest: companions, loading, a clear spot
	// to stand on. To a place, the player goes the way the console's coc does.
	void OnTravel(const char* a_text, void*)
	{
		std::array<std::uint32_t, 1> id;
		const auto                   player = RE::PlayerCharacter::GetSingleton();
		if (!open || !player || !a_text || !ParseNumbers(a_text, id)) {
			return;
		}
		for (const auto& area : areas) {
			for (const auto& entry : area.entries) {
				const auto place = entry.form == id[0] && &area != current ? Where(area, entry) : std::nullopt;
				if (!place) {
					continue;
				}
				Close(mapWhileLoading);
				// Leaving is a way out of a fight. The map stands still in time, so nobody gets a free shot in.
				if (player->IsInCombat()) {
					REX::INFO("the player leaves a fight");
					player->StopCombat();
				}
				if (resetFights && current && !current->cell) {
					Retreat::LeaveArea(*current);
				}
				journey = Journey{ &area, &entry, Outline::Hours(Here(*player), *place, mapScale, kmPerHour), Today() };
				REX::INFO("travel to {}, {}: {:.1f} hours", area.name, entry.name, journey->hours);
				if (area.cell) {
					player->CenterOnCell(nullptr, RE::TESForm::GetFormByID<RE::TESObjectCELL>(area.cell));
				} else {
					player->QueueFastTravel(Marker(entry)->GetHandle(), false);
				}
				return;
			}
		}
		REX::WARN("no travel to {:08X}", id[0]);
		Close();
	}

	void OnPageReady(PrismaView a_view)
	{
		prisma->RegisterConsoleCallback(a_view, [](PrismaView, PRISMA_UI_API::ConsoleMessageLevel, const char* a_message) {
			REX::INFO("page: {}", a_message ? a_message : "");
		});
		prisma->BindGameThreadUIEvent(a_view, "gameTravel", OnTravel, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gameClose", [](const char*, void*) { Close(); }, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "gameArrived", [](const char*, void*) { EndTrip("the mark is there"); }, nullptr);
		pageReady = true;
		REX::INFO("page ready");
	}

	void EnsureView()
	{
		if (!prisma || (view && prisma->IsValid(view))) {
			return;
		}
		open = false;
		trip.reset();
		pageReady = false;
		view = prisma->CreateView(PAGE, OnPageReady);
		if (!view) {
			REX::ERROR("PrismaUI could not load {}", PAGE);
			return;
		}
		prisma->SetViewRole(view, PRISMA_UI_API::ViewRole::kPanel);
		prisma->SetViewOwnsEscape(view, true);
		prisma->Hide(view);
	}

	void Open()
	{
		const auto player = RE::PlayerCharacter::GetSingleton();
		if (open || !inGame || !player) {
			return;
		}
		EnsureView();
		if (!prisma || !view || !pageReady || prisma->IsAnyPanelVisible(view)) {
			REX::INFO("the travel map isn't available now");
			Say("The travel map isn't available now.");
			return;
		}
		trip.reset();  // the last journey's map may still be up
		prisma->Show(view);
		if (!prisma->Focus(view, true)) {
			REX::ERROR("PrismaUI did not give the travel map the keyboard and mouse");
			prisma->Hide(view);
			return;
		}
		open = true;
		prisma->InteropCall(view, "showAreas", BuildJson(*player).c_str());
		REX::INFO("travel map opened");
	}

	// ---- Each frame ----

	// The save keeps a gate open, so this happens once.
	void OpenGates(const Outline::Area& a_area, const RE::NiPoint3& a_place)
	{
		for (const auto& gate : a_area.gates) {
			const auto ref = RE::TESForm::GetFormByID<RE::TESObjectREFR>(gate.form);
			if (ref && ref->Get3D() && std::hypot(ref->data.location.x - a_place.x, ref->data.location.y - a_place.y) < gate.distance &&
				RE::BGSOpenCloseForm::GetOpenState(ref) == RE::BGSOpenCloseForm::OPEN_STATE::kClosed) {
				const bool opened = RE::BGSOpenCloseForm::SetOpenState(ref, true, false);
				REX::INFO("gate {:08X} {}", gate.form, opened ? "opens" : "did not open");
			}
		}
	}

	// Fast travel passes some time by itself. This adds what the journey takes on top.
	void Arrive(RE::PlayerCharacter& a_player, float a_delta)
	{
		if (!journey) {
			return;
		}
		if (current != journey->to) {
			journey->waited += a_delta;
			if (journey->waited > 60.0f) {
				REX::WARN("the player didn't get to {}", journey->to->name);
				journey.reset();
			}
			return;
		}
		// Not in the first moment, because the game may still be placing the player.
		journey->there += a_delta;
		if (journey->there < 0.3f) {
			return;
		}
		if (const auto& stand = journey->entry->stand) {
			safe = { stand->x, stand->y, stand->z };
			hasSafe = true;
			last = safe;
			a_player.SetPosition(safe, true);
			a_player.SetAngleOnReference({ 0.0f, 0.0f, stand->heading * std::numbers::pi_v<float> / 180.0f });
			REX::INFO("the player stands at {:.0f} {:.0f}", safe.x, safe.y);
		}
		const auto calendar = RE::Calendar::GetSingleton();
		const auto passed = (Today() - journey->startDay) * 24.0f;
		const auto left = std::max(journey->hours - passed, 0.0f);
		if (calendar && calendar->gameHour) {
			calendar->gameHour->value += left;
		}
		REX::INFO("arrived in {}: {:.1f} hours had passed, {:.1f} added{}", journey->to->name, passed, left, a_player.IsInCombat() ? ", still in a fight" : "");
		journey.reset();
	}

	// The player walked over the edge. They go back to where they were, facing in, and choose from there.
	void Leave(RE::PlayerCharacter& a_player)
	{
		const bool exit = current->MayLeaveAt(Flat(a_player.data.location));
		REX::INFO("walked out of {} at {:.0f} {:.0f}{}", current->name, a_player.data.location.x, a_player.data.location.y, exit ? "" : ", where there is no exit");
		if (hasSafe) {
			a_player.SetPosition(safe, true);
			const auto middle = current->Middle();
			auto       angle = a_player.data.angle;
			angle.x = 0.0f;
			angle.z = std::atan2(middle.x - safe.x, middle.y - safe.y);
			a_player.SetAngleOnReference(angle);
			last = safe;
		}
		if (!exit) {
			Say("There's no way out here.");
		} else {
			GameThread::AddTask("travel map", Open);
		}
	}

	// The save remembers what is enabled, so after loading this is set once for every area.
	std::vector<std::optional<bool>> sceneryShown;

	void ShowScenery()
	{
		sceneryShown.resize(areas.size());
		for (std::size_t i = 0; i < areas.size(); ++i) {
			const bool show = &areas[i] == current;
			if (areas[i].scenery.empty() || sceneryShown[i] == show) {
				continue;
			}
			sceneryShown[i] = show;
			for (const auto& scenery : areas[i].scenery) {
				const auto data = RE::TESDataHandler::GetSingleton();
				const auto parent = data ? data->LookupForm(scenery.form, scenery.plugin) : nullptr;
				if (!parent) {
					REX::WARN("{}: there is no {:06X} in {}", areas[i].name, scenery.form, scenery.plugin);
					continue;
				}
				REX::INFO("scenery of {} {}", areas[i].name, show ? "appears" : "goes");
				GameThread::AddTask("scenery", [id = parent->GetFormID(), show]() {
					RE::Console::ExecuteCommand(std::format("{:08X}.{}", id, show ? "enable" : "disable").c_str());
				});
			}
		}
	}

	// How long frames take, for comparing two versions of a view. Only with bLogFrames.
	void LogFrames()
	{
		using Clock = std::chrono::steady_clock;
		static std::vector<float> times;
		static Clock::time_point  before{};
		const auto                now = Clock::now();
		const auto                time = std::chrono::duration<float, std::milli>(now - before).count();
		before = now;
		if (time > 1000.0f) {  // the first one, or a loading screen
			times.clear();
			return;
		}
		times.push_back(time);
		const auto sum = std::accumulate(times.begin(), times.end(), 0.0f);
		if (sum >= 5000.0f) {
			std::ranges::sort(times);
			const auto count = times.size();
			REX::INFO("frames: {} in {:.2f} s, mean {:.2f} ms, median {:.2f} ms, slowest hundredth {:.2f} ms", count, sum / 1000.0f, sum / static_cast<float>(count), times[count / 2], times[count * 99 / 100]);
			times.clear();
		}
	}

	// In a place, every door that leads to another cell opens the travel map instead.
	struct DoorActivate
	{
		static bool Hook(RE::TESObjectDOOR* a_door, RE::TESObjectREFR* a_ref, RE::TESObjectREFR* a_by, RE::TESBoundObject* a_object, std::int32_t a_count)
		{
			const auto player = RE::PlayerCharacter::GetSingleton();
			if (stopAtEdge && current && current->cell && player && a_by == player && a_ref && a_ref->extraList && a_ref->extraList->GetByType<RE::ExtraTeleport>()) {
				REX::INFO("the door {:08X} leads out of {}", a_ref->GetFormID(), current->name);
				GameThread::AddTask("travel map", Open);
				return true;
			}
			return original(a_door, a_ref, a_by, a_object, a_count);
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	struct PlayerUpdate
	{
		static constexpr float STEP{ 1000.0f };  // more than this in one frame is no walking
		static constexpr float INSIDE{ 200.0f };

		static void Hook(RE::PlayerCharacter* a_player, float a_delta)
		{
			original(a_player, a_delta);
			if (inGame && trip) {
				WatchTrip(a_delta);
			}
			if (inGame && logFrames) {
				LogFrames();
			}
			if (!inGame || !a_player || open) {
				return;
			}
			const auto cell = a_player->GetParentCell();
			const auto interior = cell && cell->IsInterior() ? cell->GetFormID() : 0;
			if (cell && interior != inInterior) {
				if (resetFights && inInterior) {
					GameThread::AddTask("retreat", [left = inInterior]() { Retreat::LeaveCell(left); });
				}
				inInterior = interior;
			}
			const auto world = a_player->GetWorldSpace();
			if (!world || world->GetFormID() != COMMONWEALTH) {
				const auto it = std::ranges::find_if(areas, [&](const Outline::Area& a_area) { return cell && a_area.cell == cell->GetFormID(); });
				const auto inside = it != areas.end() ? &*it : nullptr;
				if (inside != current) {
					Forget();
					current = inside;
					if (inside) {
						REX::INFO("the player is in {}", inside->name);
					}
				}
				ShowScenery();
				Arrive(*a_player, a_delta);
				return;
			}
			const auto place = a_player->data.location;
			const auto area = AreaAt(place);
			if (area != current) {
				if (stopAtEdge && current && !current->cell && !area && !journey && std::hypot(place.x - last.x, place.y - last.y) < STEP) {
					Leave(*a_player);
					return;
				}
				REX::INFO("the player is in {}", area ? area->name : "no area");
				Forget();
				current = area;
			}
			last = place;
			ShowScenery();
			Arrive(*a_player, a_delta);
			if (!current) {
				return;
			}
			if (edgeHaze && current->haze) {
				Edge::Show(*current, place, a_delta);
			} else {
				Edge::Hide();
			}
			waited += a_delta;
			if (waited >= 0.1f) {
				waited = 0.0f;
				if (!journey) {
					OpenGates(*current, place);
				}
				if (!hasSafe || current->DistanceToEdge(Flat(place)) > INSIDE) {
					safe = place;
					hasSafe = true;
				}
				if (hideDistance && current->hide >= 0.0f) {
					Distance::Hide(*current, keepTrees);
				} else {
					Distance::ShowAll();
				}
			}
		}

		static void Forget()
		{
			if (current) {
				Distance::ShowAll();
				Edge::Hide();
			}
			current = nullptr;
			hasSafe = false;
		}

		static inline float                            waited{ 0.0f };
		static inline std::uint32_t                    inInterior{ 0 };  // 0 outside
		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// ---- Start ----

	void LoadSettings()
	{
		const auto read = [](const char* a_key, std::int32_t a_default) {
			return static_cast<std::int32_t>(REX::W32::GetPrivateProfileIntA("Areas", a_key, a_default, SETTINGS_FILE));
		};
		stopAtEdge = read("bStopAtEdge", 1) != 0;
		edgeHaze = read("bEdgeHaze", 1) != 0;
		hideDistance = read("bHideDistance", 1) != 0;
		keepTrees = read("bKeepTrees", 1) != 0;
		mapWhileLoading = read("bMapWhileLoading", 1) != 0;
		logFrames = read("bLogFrames", 0) != 0;
		resetFights = read("bResetFights", 1) != 0;
		mapScale = static_cast<float>(std::clamp(read("iMapScale", 20), 1, 1000));
		kmPerHour = static_cast<float>(std::clamp(read("iKmPerHour", 4), 1, 100));
		REX::INFO("edges {}, haze along them {}, distant objects {}, distant trees {}, the map stands for a land {} times as large, {} km an hour", stopAtEdge ? "on" : "off", edgeHaze ? "on" : "off", hideDistance ? "hidden" : "shown", keepTrees ? "kept" : "hidden too", mapScale, kmPerHour);
	}

	void LoadAreas()
	{
		std::ifstream file{ AREAS_FILE };
		std::string   problem{ "it is missing" };
		if (auto read = file ? Outline::Read(file, problem) : std::nullopt) {
			areas = std::move(*read);
		} else {
			REX::ERROR("{}: {}, so there are no areas", AREAS_FILE, problem);
		}
		REX::INFO("{} areas", areas.size());
	}

	class MenuSink : public RE::BSTEventSink<RE::MenuOpenCloseEvent>
	{
		RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent& a_event, RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override
		{
			if (a_event.menuName == std::string_view{ "LoadingMenu" }) {
				loading = a_event.opening;
				if (a_event.opening) {
					loadSeen = true;
				}
				if (trip) {
					REX::INFO("loading screen {} on the journey", a_event.opening ? "opens" : "closes");
				}
			}
			if (!a_event.opening && a_event.menuName == std::string_view{ "PauseMenu" }) {
				GameThread::AddTask("settings", LoadSettings);
			}
			return RE::BSEventNotifyControl::kContinue;
		}
	};

	void Start()
	{
		LoadSettings();
		LoadAreas();
		prisma = PRISMA_UI_API::RequestPluginAPI<PRISMA_UI_API::IVPrismaUI11>();
		if (!prisma) {
			REX::INFO("PrismaUI is missing or older than this needs, so there is no travel map");
		}
		Retreat::Listen();
		static MenuSink menuSink;
		if (const auto ui = RE::UI::GetSingleton()) {
			ui->RegisterSink(&menuSink);
		}
		REL::Relocation<std::uintptr_t> vtable{ RE::PlayerCharacter::VTABLE[0] };
		PlayerUpdate::original = vtable.write_vfunc(0xCF, PlayerUpdate::Hook);
		REL::Relocation<std::uintptr_t> doors{ RE::TESObjectDOOR::VTABLE[0] };
		DoorActivate::original = doors.write_vfunc(0x40, DoorActivate::Hook);
		REX::INFO("ready");
	}

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		switch (a_message->type) {
		case F4SE::MessagingInterface::kGameDataReady:
			if (static bool started = false; a_message->data && !std::exchange(started, true)) {
				Start();
			}
			break;
		case F4SE::MessagingInterface::kPreLoadGame:
			inGame = false;
			if (prisma) {
				Close();
				EndTrip("a save is loaded");
			}
			break;
		case F4SE::MessagingInterface::kPostLoadGame:
		case F4SE::MessagingInterface::kNewGame:
			journey.reset();
			sceneryShown.clear();
			PlayerUpdate::Forget();
			PlayerUpdate::inInterior = 0;
			if (resetFights) {
				GameThread::AddTask("keep clear", Retreat::KeepClear);
			}
			inGame = true;
			EnsureView();
			break;
		default:
			break;
		}
	}
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "Areas";
	a_info->version = 1;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se);
	Retreat::Start(F4SE::GetSerializationInterface());
	F4SE::GetMessagingInterface()->RegisterListener(OnMessage);
	return true;
}
