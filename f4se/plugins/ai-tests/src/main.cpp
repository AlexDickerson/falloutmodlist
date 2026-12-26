#include "Copies.h"
#include "Pace.h"
#include "Plan.h"

#include <Startup.h>

#include <atomic>
#include <chrono>
#include <fstream>
#include <memory>
#include <mutex>
#include <thread>

// Plays the plan in AITests\plan.txt, records it in AITests\trace.tsv and closes the game. Without a fresh plan it does
// nothing at all, so it is safe to leave on for normal play. Everything below runs on the main thread, about 20 times a
// second. In the menu and while the game is paused that happens in tasks that a small thread hands to F4SE, otherwise in
// the player's update, because in the first trial no task arrived any more after the trip to the killhouse.
namespace
{
	namespace fs = std::filesystem;
	using namespace std::chrono_literals;
	using Clock = Pace::Clock;  // game time while every frame counts as the same time, else real time
	using RealClock = std::chrono::steady_clock;

	constexpr auto TICK = 50ms;

	double SecondsSince(Clock::time_point a_time) { return std::chrono::duration<double>(Clock::now() - a_time).count(); }

	double RealSecondsSince(RealClock::time_point a_time) { return std::chrono::duration<double>(RealClock::now() - a_time).count(); }

	// Local time, as in the logs of the other plugins, so that their lines can be placed on the same timeline.
	std::string WallTime()
	{
		const auto now = std::chrono::floor<std::chrono::milliseconds>(std::chrono::system_clock::now());
		return std::format("{:%Y-%m-%d %H:%M:%S}", std::chrono::current_zone()->to_local(now));
	}

	class Trace
	{
	public:
		explicit Trace(const fs::path& a_file) :
			file(a_file, std::ios::binary | std::ios::trunc)
		{}

		explicit operator bool() const { return static_cast<bool>(file); }

		// Flushed each time, so a crash loses nothing.
		template <class... Args>
		void Line(std::format_string<Args...> a_format, Args&&... a_args)
		{
			file << std::format(a_format, std::forward<Args>(a_args)...) << '\n'
				 << std::flush;
		}

	private:
		std::ofstream file;
	};

	// The game saves by itself on some occasions, and test saves would push out the real ones. Only in memory, and put
	// back before the game closes, because it can write these settings to its files.
	class NoAutosaves
	{
	public:
		std::size_t Apply()
		{
			const auto collect = [&](RE::INISettingCollection* a_collection) {
				if (!a_collection) {
					return;
				}
				for (const auto setting : a_collection->settings) {
					if (setting && setting->GetType() == RE::Setting::SETTING_TYPE::kBinary && setting->GetKey().starts_with("bSaveOn") && setting->GetBinary()) {
						setting->SetBinary(false);
						changed.push_back(setting);
					}
				}
			};
			collect(RE::INIPrefSettingCollection::GetSingleton());
			collect(RE::INISettingCollection::GetSingleton());
			return changed.size();
		}

		void Restore()
		{
			for (const auto setting : changed) {
				setting->SetBinary(true);
			}
			changed.clear();
		}

	private:
		std::vector<RE::Setting*> changed;
	};

	class Runner : public Plan::World
	{
	public:
		Runner(Plan::Suite a_suite, const fs::path& a_folder) :
			suite(std::move(a_suite)), trace(a_folder / "trace.tsv"), stopFile(a_folder / "stop.txt")
		{}

		bool CanRecord() const { return static_cast<bool>(trace); }

		void Tick()
		{
			if (stage == Stage::kTravel || stage == Stage::kReset || stage == Stage::kRun || stage == Stage::kVisit) {
				CloseMessageBox();
			}
			if ((stage == Stage::kTravel || stage == Stage::kReset) && SecondsSince(described) > 15.0) {
				described = Clock::now();
				trace.Line("suite\twaiting: {}", Situation());
			}
			CountFrames();
			switch (stage) {
			case Stage::kMenu:
				WaitForMenu();
				break;
			case Stage::kTravel:
				WaitForCourse();
				break;
			case Stage::kReset:
				WaitForEnemies();
				break;
			case Stage::kRun:
				Play();
				break;
			case Stage::kVisit:
				WaitForStop();
				break;
			case Stage::kQuit:
				if (SecondsSince(entered) > 1.0) {
					stage = Stage::kOver;
					RE::Console::ExecuteCommand("qqq");
				}
				break;
			case Stage::kOver:
				break;
			}
		}

		// Plan::World
		Plan::Point PlayerPosition() override
		{
			const auto place = RE::PlayerCharacter::GetSingleton()->GetPosition();
			return { place.x, place.y, place.z };
		}

		void PutPlayer(const Plan::Point& a_place, std::optional<float> a_heading) override
		{
			SetCollision(true);
			const auto player = RE::PlayerCharacter::GetSingleton();
			player->SetPosition({ a_place.x, a_place.y, a_place.z }, true);
			if (a_heading) {
				RE::Console::ExecuteCommand(std::format("player.setangle z {:.1f}", *a_heading).c_str());
			}
		}

		// Far above the ceiling. Without collision the player floats there.
		void HidePlayer() override
		{
			constexpr float HEIGHT{ 4000.0f };
			SetCollision(false);
			const auto place = PlayerPosition();
			RE::PlayerCharacter::GetSingleton()->SetPosition({ place.x, place.y, place.z + HEIGHT }, true);
		}

		void MakeNoise(std::int32_t a_level) override
		{
			const auto player = RE::PlayerCharacter::GetSingleton();
			if (const auto process = player->currentProcess) {
				process->SetActorsDetectionEvent(player, player->GetPosition(), a_level, player);
			}
		}

		void RunCommand(const std::string& a_command) override
		{
			RE::Console::ExecuteCommand(Plan::FillIds(a_command, [&](std::uint32_t a_id) { return FullId(a_id); }).c_str());
		}

		bool InCombat(std::uint32_t a_enemy) override
		{
			const auto actor = Enemy(a_enemy);
			return actor && !actor->IsDead(false) && actor->IsInCombat();
		}

		void Note(const std::string& a_text) override { trace.Line("step\t{:.2f}\t{}", RunSeconds(), a_text); }

	private:
		enum class Stage
		{
			kMenu,
			kTravel,
			kReset,
			kRun,
			kVisit,
			kQuit,
			kOver
		};

		void Enter(Stage a_stage)
		{
			stage = a_stage;
			entered = Clock::now();
			enteredReal = RealClock::now();
			described = entered;
			settled.reset();
		}

		// True once a_condition has held without a break for this long.
		bool Settled(bool a_condition, double a_seconds)
		{
			if (!a_condition) {
				settled.reset();
				return false;
			}
			if (!settled) {
				settled = Clock::now();
			}
			return SecondsSince(*settled) >= a_seconds;
		}

		void Finish(std::string_view a_result)
		{
			trace.Line("suite\t{}\t{}", a_result, WallTime());
			REX::INFO("{}", a_result);
			Copies::AllowSkipping(false);
			autosaves.Restore();
			Enter(Stage::kQuit);
		}

		// What a session that hangs is waiting for.
		static std::string Situation()
		{
			std::string text;
			const auto  player = RE::PlayerCharacter::GetSingleton();
			const auto  cell = player ? player->GetParentCell() : nullptr;
			text += std::format("cell {:08X}, body {}", cell ? cell->GetFormID() : 0, player && player->Get3D() ? "loaded" : "missing");
			if (const auto ui = RE::UI::GetSingleton()) {
				text += std::format(", {}, open menus:", ui->GameIsPaused() ? "paused" : "not paused");
				for (const auto& menu : ui->menuStack) {
					text += std::format(" {}", menu ? menu->menuName.c_str() : "?");
				}
			}
			return text;
		}

		void GiveUp(std::string_view a_why) { Finish(std::format("stopped: {}; {}", a_why, Situation())); }

		// Mods show message boxes in a new game, and one pauses the game until somebody clicks. Nobody is there to.
		void CloseMessageBox()
		{
			const auto ui = RE::UI::GetSingleton();
			const auto queue = RE::UIMessageQueue::GetSingleton();
			if (!ui || !queue || !ui->GetMenuOpen<RE::MessageBoxMenu>()) {
				boxSince.reset();
				return;
			}
			if (!boxSince) {
				boxSince = Clock::now();
			} else if (SecondsSince(*boxSince) > 3.0) {
				trace.Line("suite\tclosing a message box");
				queue->AddMessage(RE::MessageBoxMenu::MENU_NAME, RE::UI_MESSAGE_TYPE::kHide);
				boxSince = Clock::now();
			}
		}

		// Mods that take over a new game would move the player out of the test.
		void KeepQuiet(const Plan::Quest& a_quest)
		{
			constexpr std::uint16_t STARTS_WITH_THE_GAME{ 1 };

			const auto quest = RE::TESDataHandler::GetSingleton()->LookupForm<RE::TESQuest>(a_quest.id, a_quest.plugin);
			if (!quest) {
				trace.Line("suite\tnot in this list: {} {:X}", a_quest.plugin, a_quest.id);
				return;
			}
			const bool starts = quest->data.flags & STARTS_WITH_THE_GAME;
			quest->data.flags &= static_cast<std::uint16_t>(~STARTS_WITH_THE_GAME);
			trace.Line("suite\tkept quiet: {} {:X}{}", a_quest.plugin, a_quest.id, starts ? "" : ", which was off already");
		}

		// Real seconds, unlike the other times, because the game's own clock is what a slow copy could bend.
		void CountFrames()
		{
			const auto seconds = RealSecondsSince(counted);
			if (seconds < 1.0) {
				return;
			}
			counted = RealClock::now();
			if (const auto frames = Copies::TakeFrames()) {
				trace.Line("frames\t{:.2f}\t{}\t{}\t{:.1f}", seconds, frames->count, frames->drawn, frames->worst);
			}
			if (const auto paths = Pace::TakePaths()) {
				trace.Line("paths\t{:.2f}\t{}\t{}\t{}\t{:.2f}\t{:.2f}", seconds, paths->frames, paths->mostWaiting, paths->pauses, paths->pause, paths->held);
			}
		}

		void WaitForMenu()
		{
			const auto ui = RE::UI::GetSingleton();
			if (Settled(ui && ui->GetMenuOpen<RE::MainMenu>(), 5.0)) {
				trace.Line("suite\tstarted\t{}", WallTime());
				if (const auto copies = Copies::Start()) {
					trace.Line("suite\t{}", *copies);
				}
				trace.Line("suite\tautosaves switched off: {}", autosaves.Apply());
				for (const auto& quest : suite.quiet) {
					KeepQuiet(quest);
				}
				RE::Console::ExecuteCommand(suite.travel.c_str());
				Enter(Stage::kTravel);
			} else if (SecondsSince(entered) > 300.0) {
				GiveUp("the main menu never came up");
			}
		}

		void WaitForCourse()
		{
			const auto ui = RE::UI::GetSingleton();
			const auto player = RE::PlayerCharacter::GetSingleton();
			const auto cell = player ? player->GetParentCell() : nullptr;
			const bool there = cell && (suite.visit || cell->GetFormID() == FullId(suite.cell)) && player->Get3D() && !ui->GameIsPaused() &&
			                   !ui->GetMenuOpen<RE::MainMenu>() && !ui->GetMenuOpen<RE::LoadingMenu>();
			if (Settled(there, 5.0)) {
				if (suite.visit) {
					trace.Line("suite\tready\t{}", Situation());
					Enter(Stage::kVisit);
					return;
				}
				trace.Line("suite\tplugin\t{:08X}", FullId(0));
				if (!player->IsGodMode()) {
					RE::Console::ExecuteCommand("tgm");
				}
				Copies::AllowSkipping(true);
				if (const auto step = Pace::StartFixedStep()) {
					trace.Line("suite\t{}", *step);
				}
				StartReset();
			} else if (SecondsSince(entered) > 180.0) {
				GiveUp("the test cell never loaded");
			}
		}

		// Someone else is using the console now, through Console Bridge.
		void WaitForStop()
		{
			std::error_code error;
			if (SecondsSince(entered) > 1.0) {
				entered = Clock::now();
				if (fs::exists(stopFile, error)) {
					Finish("finished");
				}
			}
		}

		// The course's own button takes the last group away and brings a fresh one after 15 seconds.
		void StartReset()
		{
			if (next == suite.runs.size()) {
				Finish("finished");
				return;
			}
			PutPlayer(suite.arrival, 270.0f);
			RE::Console::ExecuteCommand(std::format("{:X}.activate player", FullId(Current().button)).c_str());
			cleared = false;
			Enter(Stage::kReset);
		}

		void WaitForEnemies()
		{
			constexpr double CLEARED{ 14.0 };  // before this, those standing there are the last group

			// Scripts may keep real time while the frames run ahead, so then the seconds say nothing. All of them being
			// gone at once does.
			if (!cleared) {
				cleared = true;
				for (auto id = Current().firstEnemy; cleared && id <= Current().lastEnemy; ++id) {
					const auto actor = Enemy(id);
					cleared = actor && actor->IsDisabled();
				}
			}
			bool ready = (Pace::FixedStep() ? cleared : SecondsSince(entered) > CLEARED) && !RE::UI::GetSingleton()->GameIsPaused();
			for (auto id = Current().firstEnemy; ready && id <= Current().lastEnemy; ++id) {
				const auto actor = Enemy(id);
				ready = actor && !actor->IsDisabled() && !actor->IsDead(false) && actor->Get3D();
			}
			if (Settled(ready, 2.0)) {
				runStart = RE::AITimer::fTimer();
				lastClock = runStart;
				lastClockChange = Clock::now();
				nextRow = runStart;
				firing.clear();
				trace.Line("run\t{}\t{}\t{}", next + 1, Current().name, WallTime());
				steps.emplace(Current().steps, runStart);
				Enter(Stage::kRun);
			} else if (RealSecondsSince(enteredReal) > 90.0) {
				GiveUp("the enemies never got in place");
			}
		}

		void Play()
		{
			const float now = RE::AITimer::fTimer();
			if (now != lastClock) {
				lastClock = now;
				lastClockChange = Clock::now();
			} else if (SecondsSince(lastClockChange) > 20.0) {
				GiveUp("the game's combat clock stands still");
				return;
			} else {
				return;
			}

			const auto state = steps->Tick(*this, now);
			Record(now);
			if (state != Plan::Player::State::kRunning) {
				trace.Line("end\t{:.2f}\t{}", RunSeconds(), state == Plan::Player::State::kDone ? "done" : "invalid");
				++next;
				StartReset();
			}
		}

		void Record(float a_now)
		{
			constexpr float ROW_SECONDS{ 0.1f };

			const auto count = Current().lastEnemy - Current().firstEnemy + 1;
			firing.resize(count, false);
			const bool row = a_now >= nextRow;
			if (row) {
				nextRow = a_now + ROW_SECONDS;
				const auto place = PlayerPosition();
				if (Pace::FixedStep()) {
					trace.Line("clock\t{:.2f}\t{}", RunSeconds(), WallTime());  // to place the lines of the other logs
				}
				trace.Line("player\t{:.2f}\t{:.0f}\t{:.0f}\t{:.0f}\t{:.0f}", RunSeconds(), place.x, place.y, place.z, Facing(RE::PlayerCharacter::GetSingleton()));
			}
			for (std::uint32_t i = 0; i < count; ++i) {
				const auto id = Current().firstEnemy + i;
				const auto actor = Enemy(id);
				if (!actor || actor->IsDisabled()) {
					continue;
				}
				// A shot is shorter than a row, so any since the last row counts.
				const auto gun = actor->AsActorState()->gunState;
				firing[i] = firing[i] || gun == RE::GUN_STATE::kFire || gun == RE::GUN_STATE::kFireSighted;
				if (!row) {
					continue;
				}
				const bool dead = actor->IsDead(false);
				std::string flags;
				flags += dead ? "D" : "";
				flags += !dead && actor->IsInCombat() ? "C" : "";
				flags += firing[i] ? "F" : "";
				const auto place = actor->GetPosition();
				trace.Line("enemy\t{:.2f}\t{:X}\t{:.0f}\t{:.0f}\t{:.0f}\t{}\t{:.0f}", RunSeconds(), id, place.x, place.y, place.z,
					flags.empty() ? "-" : flags, Facing(actor));
				firing[i] = false;
			}
		}

		// In degrees, 0 is north, clockwise.
		static float Facing(const RE::Actor* a_actor)
		{
			const float degrees = std::fmod(a_actor->data.angle.z * 57.29578f, 360.0f);
			return degrees < 0.0f ? degrees + 360.0f : degrees;
		}

		void SetCollision(bool a_on)
		{
			if (std::exchange(collision, a_on) != a_on) {
				RE::Console::ExecuteCommand("tcl");
			}
		}

		const Plan::Run& Current() const { return suite.runs[next]; }

		float RunSeconds() const { return RE::AITimer::fTimer() - runStart; }

		// 0 while the plugin isn't loaded.
		std::uint32_t FullId(std::uint32_t a_id) const
		{
			const auto data = RE::TESDataHandler::GetSingleton();
			return data ? data->LookupFormID(a_id, suite.plugin) : 0;
		}

		RE::Actor* Enemy(std::uint32_t a_id) const { return RE::TESForm::GetFormByID<RE::Actor>(FullId(a_id)); }

		Plan::Suite                      suite;
		Trace                            trace;
		fs::path                         stopFile;
		NoAutosaves                      autosaves;
		Stage                            stage{ Stage::kMenu };
		RealClock::time_point            counted{ RealClock::now() };
		Clock::time_point                entered{ Clock::now() };
		RealClock::time_point            enteredReal{ RealClock::now() };
		std::optional<Clock::time_point> settled;
		std::optional<Clock::time_point> boxSince;
		Clock::time_point                described{ Clock::now() };
		std::size_t                      next{ 0 };
		std::optional<Plan::Player>      steps;
		float                            runStart{ 0.0f };
		float                            lastClock{ 0.0f };
		Clock::time_point                lastClockChange;
		float                            nextRow{ 0.0f };
		std::vector<bool>                firing;
		bool                             collision{ true };
		bool                             cleared{ false };  // the last group has been seen gone since the button was pressed
	};

	// Never freed: tasks can still be waiting when the game closes.
	Runner*       runner{ nullptr };
	std::uint32_t mainThread{ 0 };

	// Counted for the log: which way the game calls this has been the hard part.
	std::atomic_uint32_t tasksSent{ 0 };
	std::atomic_uint32_t tasksRun{ 0 };
	std::atomic_uint32_t tasksElsewhere{ 0 };
	std::atomic_uint32_t updates{ 0 };
	std::atomic_uint32_t ticks{ 0 };

	// Tasks and player updates should come one after the other. In case they ever don't, the second one is left out.
	void TickIfDue()
	{
		static std::mutex        mutex;
		static Clock::time_point last;
		const std::unique_lock   lock{ mutex, std::try_to_lock };
		if (!lock) {
			return;
		}
		if (Clock::now() - last >= TICK * 9 / 10) {
			last = Clock::now();
			++ticks;
			runner->Tick();
		}
	}

	struct PlayerUpdate
	{
		static void Hook(RE::PlayerCharacter* a_player, float a_delta)
		{
			original(a_player, a_delta);
			if (++updates == 1) {
				REX::INFO("first player update, on thread {}", REX::W32::GetCurrentThreadId());
			}
			TickIfDue();
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	void Pump()
	{
		// One task at a time, so that they don't pile up during a loading screen. The game can drop a task, so after a
		// while the next one goes out anyway.
		constexpr auto LOST = 2s;
		constexpr auto REPORT = 10s;

		auto          sent = RealClock::now() - LOST;
		auto          reported = RealClock::now();
		std::uint32_t ticksThen = 0;
		while (true) {
			const auto now = RealClock::now();
			if (tasksRun == tasksSent || now - sent > LOST) {
				sent = now;
				const auto number = ++tasksSent;
				F4SE::GetTaskInterface()->AddTask([number]() {
					if (REX::W32::GetCurrentThreadId() == mainThread) {
						TickIfDue();
					} else {
						++tasksElsewhere;  // F4SE sometimes uses another thread
					}
					tasksRun = number;
				});
			}
			if (now - reported > REPORT) {
				reported = now;
				if (ticks == ticksThen) {
					REX::WARN("nothing has run for {} s; tasks sent {}, last run {}, on other threads {}; player updates {}",
						REPORT.count(), tasksSent.load(), tasksRun.load(), tasksElsewhere.load(), updates.load());
				}
				ticksThen = ticks;
			}
			std::this_thread::sleep_for(TICK);
		}
	}

	// Takes the plan away, so that it runs once even if the game crashes.
	std::optional<std::string> TakePlan(const fs::path& a_folder)
	{
		const auto      file = a_folder / "plan.txt";
		const auto      taken = a_folder / "plan-taken.txt";
		std::error_code error;
		const auto      written = fs::last_write_time(file, error);
		if (error) {
			return std::nullopt;
		}
		const bool fresh = Plan::IsFresh(std::chrono::duration_cast<std::chrono::seconds>(fs::file_time_type::clock::now() - written));
		fs::remove(taken, error);
		fs::rename(file, taken, error);
		if (error) {
			REX::ERROR("could not take the plan, so it is not run: {}", error.message());
			return std::nullopt;
		}
		if (!fresh) {
			REX::WARN("the plan is left over from an earlier session, or dated in the future, so it is not run");
			return std::nullopt;
		}
		std::ifstream input(taken, std::ios::binary);
		return std::string{ std::istreambuf_iterator<char>(input), {} };
	}

	void Start()
	{
		const auto logs = Startup::LogFolder();
		if (!logs) {
			REX::ERROR("could not find the Documents folder");
			return;
		}
		const auto folder = Copies::Folder(*logs / "AITests");
		const auto text = TakePlan(folder);
		if (!text) {
			REX::INFO("no tests to run");
			return;
		}
		try {
			auto suite = Plan::Parse(*text);
			REX::INFO("{} runs; loaded on thread {}, data ready on thread {}", suite.runs.size(), mainThread, REX::W32::GetCurrentThreadId());
			runner = new Runner(std::move(suite), folder);
		} catch (const std::exception& error) {
			REX::ERROR("the plan can't be used: {}", error.what());
			return;
		}
		if (!runner->CanRecord()) {
			REX::ERROR("could not write trace.tsv");
			return;
		}
		REL::Relocation<std::uintptr_t> vtable{ RE::PlayerCharacter::VTABLE[0] };
		PlayerUpdate::original = vtable.write_vfunc(0xCF, PlayerUpdate::Hook);
		std::thread(Pump).detach();
	}

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		static bool started = false;
		if (a_message->type == F4SE::MessagingInterface::kGameDataReady && a_message->data && !std::exchange(started, true)) {
			Start();
		}
	}
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "AITestRunner";
	a_info->version = 7;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se, { .trampoline = true, .trampolineSize = 128 });
	Copies::Load();
	Pace::Load();
	mainThread = REX::W32::GetCurrentThreadId();
	F4SE::GetMessagingInterface()->RegisterListener(OnMessage);
	return true;
}
