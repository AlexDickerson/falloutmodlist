#include "Cells.h"
#include "DistantGround.h"
#include "DistantWater.h"
#include "WaterCapture.h"
#include "Hook.h"
#include "FrameWatch.h"
#include "FarActors.h"

#include <Startup.h>

// How the game loads cells, read from 1.10.163:
//
// TES keeps a square of uGridsToLoad x uGridsToLoad slots around a center cell. The main loop hands it the player's
// position every frame (UpdatePosition). Once that is far enough from the center, it marks a full update, which the next
// frame does (FullUpdate): move the square, detach what fell out, load and attach what is new. Nothing checks that the
// loaded cells form a square. That is only how a cell's slot is found from its coordinates.
//
// So for an area of ours the square stays put around the area's center, is large enough to reach all of its cells, and
// the slots of all other cells stay empty. Without an area everything passes through and the game loads as usual.

namespace FrameLog
{
	void Write(const std::string& a_line) { REX::INFO("{}", a_line); }
}

namespace
{
	constexpr const char*   LIST_FILE{ "Data\\F4SE\\Plugins\\AreaCells.txt" };
	constexpr float         CELL{ 4096.0f };
	constexpr std::uint32_t SPARE_BUFFER{ 10 };

	std::vector<Cells::Area> areas;  // filled once, before any save loads
	bool                     ready{ false };
	std::uint32_t            standardSize{ 5 };

	std::atomic<const Cells::Area*> active{ nullptr };  // what is loaded now; nullptr is the standard loader
	std::atomic_bool                enabled{ true };    // by console command

	// Only used where the game updates its cells, which is on the thread of its main loop.
	const Cells::Area*       wanted{ nullptr };
	const RE::TESWorldSpace* lastWorld{ nullptr };
	RE::NiPoint3             last{};
	bool                     lastOutside{ false };

	// Lengths of the last frames in milliseconds, for AreaCellsStatus
	std::array<std::atomic<float>, 600> frames{};
	std::atomic_size_t                  frameCount{ 0 };

	void CountFrame()
	{
		static auto before = std::chrono::steady_clock::now();
		const auto  now = std::chrono::steady_clock::now();
		frames[frameCount++ % frames.size()] = std::chrono::duration<float, std::milli>(now - before).count();
		before = now;
		FrameWatch::Frame();
	}

	// 1.10.163 addresses
	REL::Relocation<std::uint32_t*> gridSize{ REL::ID(504589) };       // uGridsToLoad
	REL::Relocation<std::uint32_t*> bufferSize{ REL::ID(66380) };      // uExterior Cell Buffer
	REL::Relocation<RE::NiPoint3*>  updatePosition{ REL::ID(1113200) };  // where the next full update centers the grid
	REL::Relocation<bool*>          updateDue{ REL::ID(1431426) };

	RE::TESObjectCELL* GetCell(RE::TESWorldSpace* a_world, Cells::Cell a_cell)
	{
		using func_t = RE::TESObjectCELL* (*)(RE::TESDataHandler*, std::int32_t, std::int32_t, RE::TESWorldSpace*, bool);
		static REL::Relocation<func_t> func{ REL::ID(385617) };
		return func(RE::TESDataHandler::GetSingleton(), a_cell.x, a_cell.y, a_world, false);  // false: don't load it
	}

	bool Skips(const RE::TESWorldSpace* a_world, Cells::Cell a_cell)
	{
		const auto area = active.load();
		return area && a_world && a_world->GetFormID() == area->world && !area->Has(a_cell);
	}

	RE::NiPoint3 Middle(const Cells::Area& a_area, float a_z)
	{
		return { (static_cast<float>(a_area.center.x) + 0.5f) * CELL, (static_cast<float>(a_area.center.y) + 0.5f) * CELL, a_z };
	}

	// From Engine Fixes, which makes room for more than the game's 127
	std::string AnimationSets()
	{
		using Status_t = void (*)(char*, std::uint32_t);
		static const auto status = [] {
			const auto fixes = REX::W32::GetModuleHandleA("EngineFixes.dll");
			return fixes ? reinterpret_cast<Status_t>(REX::W32::GetProcAddress(fixes, "EngineFixes_AnimationSets")) : nullptr;
		}();
		std::array<char, 512> text{};
		if (status) {
			status(text.data(), static_cast<std::uint32_t>(text.size()));
		}
		return text[0] ? text.data() : "animation sets: this needs bAnimationSets of Engine Fixes 0.10.0, without it the game crashes past 127";
	}

	const char* Name(const Cells::Area* a_area) { return a_area ? a_area->name.c_str() : "the standard loader"; }

	// For an empty grid. The game has a function for this too (#853397, never called), but that one makes a new grid and
	// frees the old, which TES::LeaveInterior still uses after the full update.
	void Resize(RE::GridCellArray& a_grid, std::uint32_t a_size)
	{
		const auto slots = static_cast<RE::GridCell*>(RE::calloc(static_cast<std::size_t>(a_size) * a_size, sizeof(RE::GridCell)));
		RE::free(std::exchange(a_grid.gridCell, slots));
		a_grid.dimension = a_size;
		*gridSize = a_size;
	}

	// Unloads the cells that the game would keep in its buffer for a while. With the people of the last area still in
	// memory, those of the next can run out of animation sets. The same steps that TES::SetWorldSpace takes, for all but
	// the cells of the wanted area and the player's own.
	std::uint32_t EmptyBuffer(RE::TES& a_tes)
	{
		static REL::Relocation<void (*)(RE::TESDataHandler*, RE::TESObjectCELL*)> unload{ REL::ID(1446679) };
		static REL::Relocation<bool (*)(const RE::TESObjectCELL*)>                inUse{ REL::ID(1079289) };
		static REL::Relocation<void (*)(void*, RE::TESObjectCELL**)>              forget{ REL::ID(521014) };
		static REL::Relocation<void*>                                             waiting{ REL::ID(454821) };  // cells to unload later

		std::unordered_set<const RE::TESObjectCELL*> keep;
		if (const auto player = RE::PlayerCharacter::GetSingleton()) {
			keep.insert(player->parentCell);
		}
		if (wanted) {
			for (const auto& cell : wanted->cells) {
				keep.insert(GetCell(a_tes.worldSpace, cell));
			}
		}
		std::uint32_t count = 0;
		for (std::uint32_t i = 0; a_tes.exteriorBuffer && i < *bufferSize; ++i) {
			auto& slot = a_tes.exteriorBuffer[i];
			if (!slot || slot->IsAttached() || inUse(slot) || keep.contains(slot)) {
				continue;
			}
			unload(RE::TESDataHandler::GetSingleton(), slot);
			forget(reinterpret_cast<void*>(waiting.address()), &slot);
			slot = nullptr;
			++count;
		}
		return count;
	}

	// Empties the grid and gives it the size of the wanted area. The full update that follows fills it.
	// An ordinary move would keep the cells that the old and the new square share.
	void Switch(RE::TES& a_tes)
	{
		using Queue_t = void (*)(RE::GridCellArray*, bool);
		static REL::Relocation<Queue_t> queue{ REL::ID(661044) };   // false finishes queued work and works at once from then on, true ends that

		// The same steps that TES::SetWorldSpace takes to leave a world
		auto* const grid = a_tes.gridCells;
		queue(grid, false);
		grid->DetachAll();
		const auto unloaded = EmptyBuffer(a_tes);
		queue(grid, true);

		const auto size = wanted ? wanted->size : standardSize;
		if (*gridSize != size) {
			Resize(*grid, size);
		}
		REX::INFO("switched from {} to {}, grid {}, {} cells unloaded; {}", Name(active), Name(wanted), *gridSize, unloaded, AnimationSets());
		active = wanted;
	}

	std::atomic_uint32_t visibleCells{ 0 };
	std::atomic_uint32_t waterUpdates{ 0 };

	// Distant water is hidden over a cell once the game's precomputed visibility for that cell is in use. The full update
	// checks that before it turns the visibility of the new cells on, and otherwise only the next full update corrects it.
	// In an area that never comes, and the distant water stays on top of the real one. So check again after every change.
	void UpdateDistantWater(const RE::TES& a_tes, const Cells::Area& a_area)
	{
		static std::uint32_t      frame = 0;
		static const Cells::Area* checked{ nullptr };
		if (++frame % 30 != 0) {
			return;
		}
		const auto visibility = RE::BSPrecomputedVisibility::MultiCellVisibilityData::GetSingleton();
		if (!visibility) {
			return;
		}
		std::uint32_t count = 0;
		for (const auto& [x, y] : a_area.cells) {
			const auto cell = GetCell(a_tes.worldSpace, { x, y });
			count += cell && cell->IsAttached() && visibility->IsCellVisibilityActive(cell->GetFormID());
		}
		if (std::exchange(checked, &a_area) == &a_area && count == visibleCells) {
			return;
		}
		visibleCells = count;

		static REL::Relocation<RE::BGSTerrainManager* (*)(RE::TESWorldSpace*, bool)> getManager{ REL::ID(446947) };
		static REL::Relocation<void (*)(RE::BGSTerrainManager*, const RE::NiPoint3*, const std::uint32_t*, bool)> update{ REL::ID(1011681) };
		constexpr std::uint32_t                                                CELLS_CHANGED{ 3 };
		if (const auto manager = getManager(a_tes.worldSpace, false)) {
			update(manager, updatePosition.get(), &CELLS_CHANGED, false);
			++waterUpdates;
		}
	}

	struct FullUpdate
	{
		static void Detour(RE::TES* a_tes)
		{
			const bool switches = ready && !a_tes->interiorCell && wanted != active;
			const auto began = std::chrono::steady_clock::now();
			if (switches) {
				Switch(*a_tes);
				*updateDue = true;
			}
			if (const auto area = active.load(); area && !a_tes->interiorCell) {
				*updatePosition = Middle(*area, updatePosition->z);
			}
			original(a_tes);
			if (switches) {
				const auto taken = std::chrono::duration<double>(std::chrono::steady_clock::now() - began).count();
				REX::INFO("loaded {} in {:.2f} s", Name(active), taken);
			}
		}
		static inline void (*original)(RE::TES*){ nullptr };
	};

	struct UpdatePosition
	{
		// a_later: only mark the full update. Otherwise it is done before this returns, as when coming from an interior.
		static void Detour(RE::TES* a_tes, const RE::NiPoint3* a_position, bool a_later, RE::TESObjectCELL* a_next)
		{
			if (a_later) {
				CountFrame();
				FarActors::Frame(ready && active.load() && !a_tes->interiorCell);
			}
			if (!ready || a_tes->interiorCell || !a_tes->worldSpace) {
				lastOutside = false;
				return original(a_tes, a_position, a_later, a_next);
			}

			// Only after a journey, so that cells never go from under the player's feet
			const auto position = *a_position;
			const bool arrived = !lastOutside || lastWorld != a_tes->worldSpace ||
			                     std::max(std::abs(position.x - last.x), std::abs(position.y - last.y)) > CELL;
			lastOutside = true;
			lastWorld = a_tes->worldSpace;
			last = position;
			if (arrived) {
				wanted = enabled ? Cells::Find(areas, a_tes->worldSpace->GetFormID(), Cells::At(position.x, position.y)) : nullptr;
				if (wanted && *bufferSize < wanted->cells.size() + SPARE_BUFFER) {
					REX::ERROR("uExterior Cell Buffer is {}, too small for the {} cells of {}", *bufferSize, wanted->cells.size(), wanted->name);
					wanted = nullptr;
				}
			}

			if (!wanted) {
				original(a_tes, a_position, a_later, a_next);
			} else {
				const auto middle = Middle(*wanted, position.z);
				original(a_tes, &middle, a_later, nullptr);
			}
			if (wanted != active) {  // still: the new center may be too near the old one for the game to move
				*updatePosition = wanted ? Middle(*wanted, position.z) : position;
				*updateDue = true;
				if (!a_later) {
					FullUpdate::Detour(a_tes);
				}
			} else if (wanted && a_later && !*updateDue) {
				UpdateDistantWater(*a_tes, *wanted);
			}
		}
		static inline void (*original)(RE::TES*, const RE::NiPoint3*, bool, RE::TESObjectCELL*){ nullptr };
	};

	// Puts one cell in its slot and attaches it. It would create a blank cell where there is none.
	struct FillSlot
	{
		static void Detour(RE::TES* a_tes, std::int32_t a_slotX, std::int32_t a_slotY, std::int32_t a_x, std::int32_t a_y)
		{
			if (!Skips(a_tes->worldSpace, { a_x, a_y })) {
				original(a_tes, a_slotX, a_slotY, a_x, a_y);
			}
		}
		static inline void (*original)(RE::TES*, std::int32_t, std::int32_t, std::int32_t, std::int32_t){ nullptr };
	};

	// Loads a cell in the background. One that comes with its own pointer is no exterior by coordinates.
	struct QueueCell
	{
		static void Detour(void* a_loader, RE::TESObjectCELL* a_cell, RE::TESWorldSpace* a_world, std::int16_t a_x, std::int16_t a_y, bool a_5, std::uint32_t a_6, bool a_7)
		{
			if (a_cell || !Skips(a_world, { a_x, a_y })) {
				original(a_loader, a_cell, a_world, a_x, a_y, a_5, a_6, a_7);
			}
		}
		static inline void (*original)(void*, RE::TESObjectCELL*, RE::TESWorldSpace*, std::int16_t, std::int16_t, bool, std::uint32_t, bool){ nullptr };
	};

	// Sets how far away an object fades out. The game takes the edge of the grid, seen from its middle.
	struct FadeDistance
	{
		static void Detour(RE::NiAVObject* a_object, float a_gridSize, bool a_ignoreRadius)
		{
			const auto tes = RE::TES::GetSingleton();
			const bool inArea = active.load() && tes && !tes->interiorCell;
			original(a_object, inArea ? a_gridSize * 3.0f : a_gridSize, a_ignoreRadius);  // from corner to corner
		}
		static inline void (*original)(RE::NiAVObject*, float, bool){ nullptr };
	};

	// Writes one setting to an INI file, for both of the game's INI files. The size of the grid is the setting itself, and
	// the game saves its settings when it closes. Closed inside an area, it would start with that area's size as its own.
	struct WriteSetting
	{
		struct Setting
		{
			void*         vtable;  // 00
			std::uint32_t value;   // 08
			std::uint32_t pad0C;
			const char*   name;    // 10
		};
		static_assert(sizeof(Setting) == 0x18);

		static bool Detour(void* a_file, Setting* a_setting)
		{
			if (!ready || &a_setting->value != gridSize.get()) {
				return original(a_file, a_setting);
			}
			auto copy = *a_setting;
			copy.value = standardSize;
			REX::INFO("the game saves uGridsToLoad: {} instead of {}", standardSize, a_setting->value);
			return original(a_file, &copy);
		}
		static inline bool (*original)(void*, Setting*){ nullptr };
	};

	// Replaces the lookup in the loops that go over the whole grid.
	RE::TESObjectCELL* LookUp(RE::TESDataHandler* a_data, std::int32_t a_x, std::int32_t a_y, RE::TESWorldSpace* a_world, bool a_load);
	decltype(&LookUp)  lookUp{ nullptr };
	RE::TESObjectCELL* LookUp(RE::TESDataHandler* a_data, std::int32_t a_x, std::int32_t a_y, RE::TESWorldSpace* a_world, bool a_load)
	{
		return Skips(a_world, { a_x, a_y }) ? nullptr : lookUp(a_data, a_x, a_y, a_world, a_load);
	}

	// ---- Console commands, in place of three tests of Bethesda's ----

	template <class... Args>
	void Print(std::format_string<Args...> a_format, Args&&... a_args)
	{
		const auto text = std::format(a_format, std::forward<Args>(a_args)...);
		REX::INFO("console: {}", text);
		if (const auto console = RE::ConsoleLog::GetSingleton()) {
			console->AddString((text + "\n").c_str());
		}
	}

	std::string List(const std::vector<Cells::Cell>& a_cells)
	{
		std::string text;
		for (const auto& cell : a_cells) {
			text += std::format("{}{},{}", text.empty() ? "" : " ", cell.x, cell.y);
		}
		return text.empty() ? "none" : text;
	}

	bool Status(const RE::SCRIPT_PARAMETER*, const char*, RE::TESObjectREFR*, RE::TESObjectREFR*, RE::Script*, RE::ScriptLocals*, float&, std::uint32_t&)
	{
		const auto tes = RE::TES::GetSingleton();
		const auto area = active.load();
		Print("AreaCells: {}, loaded: {}, grid {}, buffer {}", enabled ? "on" : "off", Name(area), *gridSize, *bufferSize);
		if (std::vector<float> times(std::min(frameCount.load(), frames.size())); !times.empty()) {
			std::ranges::copy_n(frames.begin(), static_cast<std::ptrdiff_t>(times.size()), times.begin());
			std::ranges::sort(times);
			Print("last {} frames: median {:.1f} ms, slowest twentieth over {:.1f} ms", times.size(), times[times.size() / 2], times[times.size() * 19 / 20]);
		}
		Print("{}", AnimationSets());
		Print("{}", DistantGround::Status());
		Print("{}", DistantWater::Status());
		Print("{}", FrameWatch::Status());
		Print("{}", FarActors::Status());
		if (!tes || tes->interiorCell || !tes->worldSpace) {
			Print("not outside");
			return true;
		}
		// Looks at the whole world, not only at the grid, so that nothing stays attached unnoticed.
		std::vector<Cells::Cell> attached, missing, extra;
		for (std::int32_t x = -64; x < 64; ++x) {
			for (std::int32_t y = -64; y < 64; ++y) {
				const auto cell = GetCell(tes->worldSpace, { x, y });
				const bool isAttached = cell && cell->IsAttached();
				if (isAttached) {
					attached.push_back({ x, y });
				}
				if (area && isAttached != area->Has({ x, y })) {
					(isAttached ? extra : missing).push_back({ x, y });
				}
			}
		}
		Print("attached {}: {}", attached.size(), List(attached));
		if (area) {
			Print("listed {}, center {},{}", area->cells.size(), area->center.x, area->center.y);
			Print("cells with precomputed visibility: {}, distant water updated {} times", visibleCells.load(), waterUpdates.load());
			Print("listed but not attached: {}", List(missing));
			Print("attached but not listed: {}", List(extra));
		}
		return true;
	}

	template <bool On>
	bool Turn(const RE::SCRIPT_PARAMETER*, const char*, RE::TESObjectREFR*, RE::TESObjectREFR*, RE::Script*, RE::ScriptLocals*, float&, std::uint32_t&)
	{
		enabled = On;
		Print("AreaCells {} from the next journey on", On ? "on" : "off");
		return true;
	}

	bool CaptureWater(const RE::SCRIPT_PARAMETER*, const char*, RE::TESObjectREFR*, RE::TESObjectREFR*, RE::Script*, RE::ScriptLocals*, float&, std::uint32_t&)
	{
		Print("water capture {} goes to the log", WaterCapture::Start());
		return true;
	}

	bool DryCamera(const RE::SCRIPT_PARAMETER*, const char*, RE::TESObjectREFR*, RE::TESObjectREFR*, RE::Script*, RE::ScriptLocals*, float&, std::uint32_t&)
	{
		const bool before = DistantWater::IsCameraUnderWater();
		const bool guard = DistantWater::ToggleGuard();
		Print("guard {}, camera was {}, now {}", guard ? "on" : "off", before ? "under water" : "dry", DistantWater::IsCameraUnderWater() ? "under water" : "dry");
		return true;
	}

	bool ToggleEdge(const RE::SCRIPT_PARAMETER*, const char*, RE::TESObjectREFR*, RE::TESObjectREFR*, RE::Script*, RE::ScriptLocals*, float&, std::uint32_t&)
	{
		Print("distant water drawn like near water: {} from the next journey on", DistantWater::Toggle() ? "on" : "off");
		return true;
	}

	bool WatchFrames(const RE::SCRIPT_PARAMETER*, const char*, RE::TESObjectREFR*, RE::TESObjectREFR*, RE::Script*, RE::ScriptLocals*, float&, std::uint32_t&)
	{
		Print("{}", FrameWatch::Toggle() ? "watching for long frames, the same command ends it" : FrameWatch::Status() + ", details in the log");
		return true;
	}

	bool HideFar(const RE::SCRIPT_PARAMETER*, const char*, RE::TESObjectREFR*, RE::TESObjectREFR*, RE::Script*, RE::ScriptLocals*, float&, std::uint32_t&)
	{
		const auto distance = FarActors::NextDistance();
		Print("{}", distance == 0.0f ? std::string("everybody is drawn") : std::format("people past {:.0f} are not drawn", distance));
		return true;
	}

	void AddCommand(std::string_view a_replaced, const char* a_name, const char* a_help, RE::SCRIPT_FUNCTION::ExecuteFunction_t* a_function)
	{
		const auto command = RE::SCRIPT_FUNCTION::LocateConsoleCommand(a_replaced);
		if (!command) {
			REX::ERROR("no console command {}", a_replaced);
			return;
		}
		command->functionName = a_name;
		command->shortName = "";
		command->helpString = a_help;
		command->referenceFunction = false;
		command->paramCount = 0;
		command->parameters = nullptr;
		command->executeFunction = a_function;
	}

	// ---- Start ----

	bool InstallHooks()
	{
		const auto hook = [](const char* a_name, REL::ID a_id, auto* a_detour, auto** a_original) {
			const auto error = Hook::Install(reinterpret_cast<void*>(a_id.address()), reinterpret_cast<void*>(a_detour), reinterpret_cast<void**>(a_original));
			if (error) {
				REX::ERROR("could not hook {}: {}", a_name, error);
			}
			return !error;
		};

		// All calls first: they are checked before anything is changed.
		const auto target = REL::ID(385617).address();
		const std::array<std::uintptr_t, 3> calls{
			REL::ID(858506).address() + 0x180,  // filling the grid: after the slot is filled
			REL::ID(858506).address() + 0x36A,  // and when attaching what waited
			REL::ID(211746).address() + 0xF7,   // loading what the grid will need
		};
		for (const auto call : calls) {
			if (*reinterpret_cast<const std::uint8_t*>(call) != 0xE8 || call + 5 + *reinterpret_cast<const std::int32_t*>(call + 1) != target) {
				REX::ERROR("not the expected call at {:X}", call);
				return false;
			}
		}
		lookUp = reinterpret_cast<decltype(lookUp)>(target);

		if (!hook("saving of settings", REL::ID(1285421), WriteSetting::Detour, &WriteSetting::original) ||  // first, the others change the grid
			!hook("full update", REL::ID(431181), FullUpdate::Detour, &FullUpdate::original) ||
			!hook("position update", REL::ID(500156), UpdatePosition::Detour, &UpdatePosition::original) ||
			!hook("slot filling", REL::ID(1538950), FillSlot::Detour, &FillSlot::original) ||
			!hook("background loading", REL::ID(475783), QueueCell::Detour, &QueueCell::original) ||
			!hook("fade distance", REL::ID(1417061), FadeDistance::Detour, &FadeDistance::original)) {
			return false;  // those already in place pass everything through while "ready" is false
		}
		for (const auto call : calls) {
			REL::GetTrampoline().write_call<5>(call, LookUp);
		}
		return true;
	}

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		if (a_message->type != F4SE::MessagingInterface::kGameDataReady || !a_message->data || areas.empty() || ready) {
			return;
		}
		standardSize = *gridSize;
		AddCommand("RenderTestCell", "AreaCellsStatus", "Which cells are attached, and how that differs from the area's list", Status);
		AddCommand("RenderTestHere", "AreaCellsOn", "Load whole areas from the next journey on", Turn<true>);
		AddCommand("TestSeenData", "AreaCellsOff", "Load cells as the game does, from the next journey on", Turn<false>);
		AddCommand("TestLocalMap", "AreaCellsWater", "Write to the log what the graphics card is given for the water in view", CaptureWater);
		AddCommand("TestFadeNodes", "AreaCellsDry", "Turn on or off: the camera only counts as under water below the surface", DryCamera);
		AddCommand("TestDegrade", "AreaCellsEdge", "Turn drawing distant water like near water off or on, from the next journey on", ToggleEdge);
		AddCommand("TestAllCells", "AreaCellsWatch", "Watch for long frames and write to the log what the game waited for", WatchFrames);
		AddCommand("TestCameraPath", "AreaCellsFar", "In a whole area, don't draw people past 10240 units, then 6144, then draw all again", HideFar);
		ready = true;
		REX::INFO("{}", AnimationSets());
		REX::INFO("ready: standard grid {}, buffer for {} exterior cells", standardSize, *bufferSize);
	}
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "AreaCells";
	a_info->version = 1;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se, { .trampoline = true, .trampolineSize = 128 });

	std::ifstream            file{ LIST_FILE };
	std::vector<std::string> wrong;
	areas = Cells::Read(file, wrong);
	for (const auto& line : wrong) {
		REX::WARN("can't read: {}", line);
	}
	for (const auto& area : areas) {
		REX::INFO("{}: {} cells, center {},{}, grid {}, uneven pieces of ground {}", area.name, area.cells.size(), area.center.x, area.center.y, area.size, area.uneven);
	}
	if (areas.empty()) {
		REX::WARN("no areas in {}, so nothing is changed", LIST_FILE);
		return true;
	}
	WaterCapture::Install();
	return DistantGround::Install(active) && DistantWater::Install() && InstallHooks() && F4SE::GetMessagingInterface()->RegisterListener(OnMessage);
}
