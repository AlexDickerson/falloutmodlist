#include "Journey.h"
#include "Notes.h"
#include "SaveFile.h"
#include "Scene.h"

#include <GameThread.h>
#include <Startup.h>

#include <charconv>
#include <chrono>
#include <functional>
#include <mutex>
#include <set>
#include <thread>

namespace
{
	using namespace std::chrono_literals;
	using namespace std::string_literals;
	namespace fs = std::filesystem;

	constexpr std::string_view SCRIPT{ "IronManMemories" };
	constexpr auto             MEMORIES{ "Data\\F4SE\\Plugins\\IronManMemories" };
	constexpr auto             STEP{ 250ms };
	constexpr auto             TASK_LOST{ 2s };  // the game can drop a task
	constexpr double           LOOK_EVERY{ 0.5 };
	constexpr double           LONGEST_STEP{ 2 };  // a longer gap was no time played

	fs::path stateFolder;  // the notes, and prepared saves under test
	fs::path saveFolder;

	std::mutex                        lock;  // for everything below
	Journey::Machine                  machine;
	std::string                       memory;     // the one under way
	std::string                       saving;     // the save being written
	std::string                       arrived;    // the ticket in the save that was loaded last
	std::string                       toCollect;  // the player is back from it, but hasn't saved yet
	std::set<std::string>             finished;   // memories that gave their reward in this game
	Journey::Tasks                    work;
	bool                              working{ false };
	Scene::Watcher                    scene;
	double                            looked{ 0 };  // when the scene was last looked at

	double Now()
	{
		return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count();
	}

	void Tell(const std::string& a_text)
	{
		REX::INFO("tells the player: {}", a_text);
		RE::SendHUDMessage::ShowHUDMessage(a_text.c_str(), nullptr, false, false);
	}

	void Command(const std::string& a_command)
	{
		REX::INFO("runs {}", a_command);
		RE::Console::ExecuteCommand(a_command.c_str());
	}

	template <class... Args>
	bool CallGame(const char* a_function, Args... a_args)
	{
		const auto game = RE::GameVM::GetSingleton();
		const auto vm = game ? game->GetVM() : nullptr;
		const bool sent = vm && vm->DispatchStaticCall("Game", a_function, RE::BSTSmartPointer<RE::BSScript::IStackCallbackFunctor>{}, a_args...);
		if (sent) {
			REX::INFO("called Game.{}", a_function);
		} else {
			REX::ERROR("could not call Game.{}", a_function);
		}
		return sent;
	}

	fs::path SaveFolder()
	{
		wchar_t*   documents{ nullptr };
		const auto result = REX::W32::SHGetKnownFolderPath(REX::W32::FOLDERID_Documents, REX::W32::KF_FLAG_DEFAULT, nullptr, &documents);
		const std::unique_ptr<wchar_t[], decltype(&REX::W32::CoTaskMemFree)> owner(documents, REX::W32::CoTaskMemFree);
		if (result != 0 || !documents) {
			return {};
		}
		// The same place where F4SE puts its half of a save.
		const auto setting = RE::GetINISetting("sLocalSavePath:General");
		const auto local = setting && setting->GetType() == RE::Setting::SETTING_TYPE::kString ? std::string(setting->GetString()) : "Saves\\"s;
		return fs::path(documents) / "My Games" / "Fallout4" / local;
	}

	fs::path Half(const fs::path& a_folder, std::string_view a_name, const char* a_extension)
	{
		return a_folder / (std::string(a_name) + a_extension);
	}

	// Where a memory is. A save under test wins over an installed one.
	std::optional<fs::path> Prepared(const std::string& a_memory)
	{
		if (a_memory.empty() || !std::ranges::all_of(a_memory, [](unsigned char c) { return std::isalnum(c) || c == '_' || c == '-'; })) {
			return std::nullopt;
		}
		std::error_code error;
		for (const auto& folder : { stateFolder / "prepared", fs::path(MEMORIES) }) {
			if (fs::exists(Half(folder, a_memory, ".fos"), error)) {
				return folder;
			}
		}
		return std::nullopt;
	}

	std::optional<std::vector<std::string>> PluginsOf(const fs::path& a_save)
	{
		std::ifstream file(a_save, std::ios::binary);
		return SaveFile::Plugins(file);
	}

	// Why this memory can't be played with the plugins that are loaded, or nothing.
	std::string Unfit(const fs::path& a_save)
	{
		const auto plugins = PluginsOf(a_save);
		const auto data = RE::TESDataHandler::GetSingleton();
		if (!plugins || !data) {
			return "This memory can't be read.";
		}
		std::vector<std::string> missing;
		for (const auto& name : *plugins) {
			const auto plugin = data->LookupModByName(name);
			if (!plugin || !plugin->IsActive()) {
				missing.push_back(name);
			}
		}
		REX::INFO("{} was made with {} plugins, {} of them are missing", a_save.string(), plugins->size(), missing.size());
		for (const auto& name : missing) {
			REX::INFO("missing: {}", name);
		}
		if (missing.empty()) {
			return {};
		}
		return std::format("This memory needs {}{}, which is not in the load order.", missing.front(),
			missing.size() > 1 ? std::format(" and {} more", missing.size() - 1) : "");
	}

	// The game writes a save and F4SE its half a moment apart, so both have to be there and no longer grow.
	bool Complete(const std::string& a_name)
	{
		static SaveFile::Poll poll;
		return poll.Complete(Half(saveFolder, a_name, ".fos"), Half(saveFolder, a_name, ".f4se"));
	}

	void Remove(const std::string& a_name)
	{
		std::error_code error;
		for (const auto extension : { ".fos", ".f4se" }) {
			fs::remove(Half(saveFolder, a_name, extension), error);
		}
	}

	void PlaceScene(const std::string& a_memory)
	{
		const auto folder = Prepared(a_memory);
		if (!folder) {
			REX::ERROR("the save of {} is gone", a_memory);
			return;
		}
		for (const auto extension : { ".fos", ".f4se" }) {
			std::error_code error;
			const auto      from = Half(*folder, a_memory, extension), to = Half(saveFolder, Journey::SCENE, extension);
			if (!fs::exists(from, error)) {
				fs::remove(to, error);  // or the half of another save would go with it
			} else if (!fs::copy_file(from, to, fs::copy_options::overwrite_existing, error)) {
				REX::ERROR("could not copy {} to {}: {}", from.string(), to.string(), error.message());
			}
		}
	}

	// Removes the saves from before a memory that the player came back from and has saved since.
	void TidyUp()
	{
		std::error_code error;
		std::vector<fs::path> done;
		for (const auto& entry : fs::directory_iterator(stateFolder, error)) {
			if (entry.path().extension() == ".txt") {
				if (const auto note = Notes::Read(entry.path()); note && note->collected) {
					done.push_back(entry.path());
				}
			}
		}
		for (const auto& file : done) {
			Remove(std::string(Journey::RETURN) + file.stem().string());
			fs::remove(file, error);
		}
	}

	void WriteNote(const std::string& a_ticket, const Notes::Note& a_note)
	{
		if (Notes::Write(Notes::File(stateFolder, a_ticket), a_note)) {
			REX::INFO("noted {} for {}: {}{}", a_ticket, a_note.memory, a_note.done ? "done" : "left", a_note.collected ? ", collected" : "");
		} else {
			REX::ERROR("could not write the note {}", a_ticket);
		}
	}

	// The ini beside a prepared save.
	class Settings
	{
	public:
		explicit Settings(const std::string& a_memory)
		{
			if (const auto folder = Prepared(a_memory)) {
				// Windows looks for an ini without a full path in its own folder.
				std::error_code error;
				file = fs::absolute(Half(*folder, a_memory, ".ini"), error).string();
			}
		}

		[[nodiscard]] std::string Text(const char* a_section, const char* a_key) const
		{
			char text[512]{};
			if (!file.empty()) {
				REX::W32::GetPrivateProfileStringA(a_section, a_key, "", text, sizeof(text), file.c_str());
			}
			return text;
		}

		template <class T>
		[[nodiscard]] T Number(const char* a_section, const char* a_key, T a_default) const
		{
			const auto text = Text(a_section, a_key);
			if (text.empty()) {
				return a_default;
			}
			char*      end = nullptr;
			const auto value = std::strtod(text.c_str(), &end);
			if (*end != '\0') {
				REX::ERROR("{}, {}: {} is no number", a_section, a_key, text);
				return a_default;
			}
			return static_cast<T>(value);
		}

	private:
		std::string file;
	};

	void Reward(const std::string& a_memory, std::uint64_t a_game)
	{
		const Settings settings(a_memory);
		const auto     item = settings.Text("Reward", "sItem");
		const auto     count = settings.Number("Reward", "iCount", 1);

		const std::string_view text(item);
		const auto             bar = text.find('|');
		const auto             data = RE::TESDataHandler::GetSingleton();
		if (bar == std::string_view::npos || !data || count < 1) {
			REX::INFO("{} has no reward", a_memory);
			return;
		}
		std::uint32_t id = 0;
		std::from_chars(text.data() + bar + 1, text.data() + text.size(), id, 16);
		const auto form = data->LookupForm(id, text.substr(0, bar));
		if (!form) {
			REX::ERROR("the reward of {} doesn't exist: {}", a_memory, text);
			return;
		}
		if (a_game == work.Generation()) {
			Command(std::format("player.additem {:08X} {}", form->GetFormID(), count));
		}
	}

	Scene::Rules RulesOf(const std::string& a_memory)
	{
		const Settings settings(a_memory);
		const auto     quest = [](std::string_view a_plugin, std::uint32_t a_number) -> std::uint32_t {
			const auto data = RE::TESDataHandler::GetSingleton();
			const auto form = data ? data->LookupForm(a_number, a_plugin) : nullptr;
			return form && form->Is(RE::ENUM_FORM_ID::kQUST) ? form->GetFormID() : 0;
		};

		Scene::Rules rules;
		if (const auto text = settings.Text("Scene", "sDone"); !text.empty()) {
			rules.done = Scene::ReadStage(text, quest);
			if (!rules.done) {
				REX::ERROR("sDone of {} can't be used: {}", a_memory, text);
			}
		}
		rules.doneDelay = settings.Number("Scene", "fDoneDelay", rules.doneDelay);
		for (int i = 1;; ++i) {
			const auto text = settings.Text("Scene", std::format("sHelp{}", i).c_str());
			if (text.empty()) {
				break;
			}
			if (const auto help = Scene::ReadHelp(text, quest)) {
				rules.help.push_back(*help);
			} else {
				REX::ERROR("sHelp{} of {} can't be used: {}", i, a_memory, text);
			}
		}
		rules.edge.x = settings.Number("Edge", "fX", rules.edge.x);
		rules.edge.y = settings.Number("Edge", "fY", rules.edge.y);
		rules.edge.radius = settings.Number("Edge", "fRadius", rules.edge.radius);
		rules.edge.seconds = settings.Number("Edge", "fSeconds", rules.edge.seconds);
		REX::INFO("{}: {}, {} helps, edge {}", a_memory, rules.done ? "ends with a stage" : "ends by script only", rules.help.size(), rules.edge.radius);
		return rules;
	}

	bool End(bool a_done);

	// Looks at the scene now and then while the player is in a memory.
	void Look()
	{
		const auto player = RE::PlayerCharacter::GetSingleton();
		const auto ui = RE::UI::GetSingleton();
		const auto cell = player ? player->GetParentCell() : nullptr;
		if (!cell || !ui) {
			return;
		}
		const auto        place = player->GetPosition();
		const Scene::Seen seen{ .x = place.x, .y = place.y, .indoors = cell->IsInterior(), .dead = player->IsDead(false) };
		Scene::Acts       acts;
		{
			const std::scoped_lock guard{ lock };
			const auto             now = Now();
			const auto             passed = std::min(now - std::exchange(looked, now), LONGEST_STEP);
			if (machine.Where() != Journey::Phase::Inside || ui->GameIsPaused()) {
				return;
			}
			acts = scene.Tick(passed, seen);
		}
		for (const auto& act : acts) {
			switch (act.what) {
			case Scene::Do::SetStage:
				REX::INFO("the quest needs help");
				Command(std::format("setstage {:08X} {}", act.stage.quest, act.stage.stage));
				break;
			case Scene::Do::Warn:
				Tell("You are leaving the memory. Turn back to stay.");
				break;
			case Scene::Do::Finish:
				REX::INFO("the scene is finished");
				End(true);
				break;
			case Scene::Do::Leave:
				REX::INFO("the player {}", seen.dead ? "died" : "left the place");
				End(false);
				break;
			}
		}
	}

	class StageSink : public RE::BSTEventSink<RE::TESQuestStageEvent>
	{
	public:
		RE::BSEventNotifyControl ProcessEvent(const RE::TESQuestStageEvent& a_event, RE::BSTEventSource<RE::TESQuestStageEvent>*) override
		{
			const std::scoped_lock guard{ lock };
			if (scene.Running()) {
				REX::INFO("stage {} of {:08X}", a_event.stageID, a_event.questFormID);
				scene.Reached({ a_event.questFormID, a_event.stageID });
			}
			return RE::BSEventNotifyControl::kContinue;
		}
	};
	StageSink stageSink;

	void Queue(const Journey::Steps& a_steps);

	void Do(const Journey::Step& a_step, const std::string& a_ticket, const std::string& a_memory, std::uint64_t a_game)
	{
		using enum Journey::Do;
		switch (a_step.what) {
		case NoteLeft:
			WriteNote(a_ticket, { .memory = a_memory });
			break;
		case NoteDone:
			WriteNote(a_ticket, { .memory = a_memory, .done = true });
			break;
		case Save:
			Command("save " + a_step.text);
			break;
		case Load:
			Command("load " + a_step.text);
			break;
		case PlaceScene:
			::PlaceScene(a_memory);
			break;
		case RemoveScene:
			Remove(std::string(Journey::SCENE));
			break;
		case BlockSaving:
			if (!CallGame("SetInChargen", true, false, false)) {
				const std::scoped_lock guard{ lock };
				if (work.Generation() == a_game) {
					Queue(machine.BlockFailed(Now()));
				}
			}
			break;
		case AllowSaving:
			CallGame("SetInChargen", false, false, false);
			break;
		case Journey::Do::TidyUp:
			::TidyUp();
			break;
		case Journey::Do::Tell:
			::Tell(a_step.text);
			break;
		}
	}

	// Call it with the lock held.
	void Queue(const Journey::Steps& a_steps)
	{
		for (const auto& step : a_steps) {
			work.Push([step, ticket = machine.Ticket(), name = memory, game = work.Generation()] { Do(step, ticket, name, game); });
		}
	}

	void Work(std::uint64_t a_game)
	{
		{
			const std::scoped_lock guard{ lock };
			if (working || a_game != work.Generation()) {
				return;
			}
			working = true;
		}
		while (true) {
			std::function<void()> next;
			{
				const std::scoped_lock guard{ lock };
				if (work.Empty() || a_game != work.Generation()) {
					working = false;
					return;
				}
				next = work.Pop();
			}
			next();
		}
	}

	void Watch()
	{
		auto sent = std::chrono::steady_clock::time_point{};
		while (true) {
			std::this_thread::sleep_for(STEP);
			std::string awaited;
			std::uint64_t game;
			{
				const std::scoped_lock guard{ lock };
				game = work.Generation();
				if (machine.Posted()) {
					awaited = machine.Awaited();
				}
			}
			const bool written = !awaited.empty() && Complete(awaited);  // reads files, so not with the lock
			bool       waiting = false;
			{
				const std::scoped_lock guard{ lock };
				if (working || game != work.Generation()) {
					sent = {};
					continue;
				}
				if (work.Empty()) {  // the clock runs only once the game has done what it was asked
					Queue(machine.Tick(written && awaited == machine.Awaited(), Now()));
					sent = {};
					if (work.Empty() && scene.Running() && Now() - looked >= LOOK_EVERY) {
						work.Push(Look);
					}
				}
				waiting = !work.Empty();
			}
			if (const auto now = std::chrono::steady_clock::now(); waiting && now - sent > TASK_LOST) {
				sent = now;
				GameThread::AddTask("memory step", [game] { Work(game); });
			}
		}
	}

	// The save that was just loaded was made on the way into a memory.
	void Arrive(const std::string& a_ticket, std::uint64_t a_game)
	{
		const auto note = Notes::Read(Notes::File(stateFolder, a_ticket));
		if (!note) {
			REX::INFO("no note for {}", a_ticket);
			return;
		}
		bool first = false;
		{
			const std::scoped_lock guard{ lock };
			if (a_game != work.Generation()) {
				return;
			}
			first = note->done && finished.insert(note->memory).second;
			toCollect = a_ticket;
		}
		REX::INFO("back from {}: {}", note->memory, first ? "done" : note->done ? "done before" : "left");
		if (first) {
			Reward(note->memory, a_game);
		}
		if (a_game == work.Generation()) {
			CallGame("RequestAutoSave");
		}
	}

	// ------------------------------------------------------------ for scripts
	// The game shares texts that differ only in case, so the spelling can be anyone's.
	std::string Name(const RE::BSFixedString& a_memory)
	{
		std::string name{ a_memory.c_str() };
		std::ranges::transform(name, name.begin(), [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
		return name;
	}

	bool Enter(std::monostate, RE::BSFixedString a_memory)
	{
		const auto             name = Name(a_memory);
		const auto             folder = Prepared(name);
		const auto             why = folder ? Unfit(Half(*folder, name, ".fos")) : "There is no such memory."s;

		const std::scoped_lock guard{ lock };
		if (!why.empty()) {
			REX::INFO("{} is refused", name);
			work.Push([why] { Tell(why); });
			return false;
		}
		if (machine.Where() != Journey::Phase::Home) {
			REX::INFO("{} has to wait, {} is under way", name, memory);
			return false;
		}
		memory = name;
		const auto time = static_cast<std::uint64_t>(std::chrono::system_clock::now().time_since_epoch().count());
		Queue(machine.Enter(std::format("{:016X}", time), Now()));
		return true;
	}

	bool End(bool a_done)
	{
		const std::scoped_lock guard{ lock };
		const auto             steps = machine.Finish(a_done, Now());
		Queue(steps);
		return !steps.empty();
	}

	bool Finish(std::monostate) { return End(true); }
	bool Leave(std::monostate) { return End(false); }

	bool IsInside(std::monostate)
	{
		const std::scoped_lock guard{ lock };
		return machine.Where() == Journey::Phase::Inside;
	}

	bool IsFinished(std::monostate, RE::BSFixedString a_memory)
	{
		const std::scoped_lock guard{ lock };
		return finished.contains(Name(a_memory));
	}

	bool Register(RE::BSScript::IVirtualMachine* a_vm)
	{
		a_vm->BindNativeMethod(SCRIPT, "Enter", Enter);
		a_vm->BindNativeMethod(SCRIPT, "Finish", Finish);
		a_vm->BindNativeMethod(SCRIPT, "Leave", Leave);
		a_vm->BindNativeMethod(SCRIPT, "IsInside", IsInside);
		a_vm->BindNativeMethod(SCRIPT, "IsFinished", IsFinished);
		return true;
	}

	// ------------------------------------------------------------ in the save
	constexpr std::uint32_t TICKET{ 'TICK' };
	constexpr std::uint32_t FINISHED{ 'DONE' };
	constexpr std::uint32_t VERSION{ 1 };

	bool WriteText(const F4SE::SerializationInterface* a_save, std::uint32_t a_type, const std::string& a_text)
	{
		if (!a_save->OpenRecord(a_type, VERSION) || !a_save->WriteRecordData(a_text.data(), static_cast<std::uint32_t>(a_text.size()))) {
			REX::ERROR("could not save {}", a_text);
			return false;
		}
		return true;
	}

	void OnSave(const F4SE::SerializationInterface* a_save)
	{
		const std::scoped_lock guard{ lock };
		// Only the save made on the way in leads to a reward, so no other one gets the ticket.
		if (machine.Where() == Journey::Phase::Saving && saving == machine.ReturnName()) {
			machine.TicketWritten(WriteText(a_save, TICKET, machine.Ticket()));
		}
		for (const auto& name : finished) {
			WriteText(a_save, FINISHED, name);
		}
	}

	void OnRevert(const F4SE::SerializationInterface*)
	{
		const std::scoped_lock guard{ lock };
		work.Invalidate();
		scene.Stop();
		arrived.clear();
		toCollect.clear();
		finished.clear();
	}

	void OnLoad(const F4SE::SerializationInterface* a_save)
	{
		const std::scoped_lock guard{ lock };
		std::uint32_t          type = 0, version = 0, length = 0;
		while (a_save->GetNextRecordInfo(type, version, length)) {
			if (version != VERSION || length == 0 || length > 256) {
				continue;
			}
			std::string text(length, '\0');
			if (a_save->ReadRecordData(text.data(), length) != length) {
				continue;
			}
			if (type == TICKET) {
				arrived = text;
			} else if (type == FINISHED) {
				finished.insert(text);
			}
		}
	}

	void Start()
	{
		saveFolder = SaveFolder();
		const auto logs = Startup::LogFolder();
		if (saveFolder.empty() || !logs) {
			REX::ERROR("could not find the Documents folder");
			return;
		}
		stateFolder = *logs / Startup::CopyFolder() / SCRIPT;
		std::error_code error;
		fs::create_directories(stateFolder, error);
		Remove(std::string(Journey::SCENE));  // from a game that was closed inside a memory
		REX::INFO("saves are in {}, notes in {}", saveFolder.string(), stateFolder.string());
		if (const auto stages = RE::TESQuestStageEvent::GetEventSource()) {
			stages->RegisterSink(&stageSink);
		} else {
			REX::ERROR("quest stages can't be followed");
		}
		std::thread(Watch).detach();
	}

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		// The length leaves out the zero at the end.
		const auto name = [&] { return std::string(a_message->data ? static_cast<const char*>(a_message->data) : "", a_message->data ? a_message->dataLen : 0); };

		if (a_message->type == F4SE::MessagingInterface::kGameDataReady) {
			if (static bool started = false; a_message->data && !std::exchange(started, true)) {
				Start();
			}
			return;
		}

		const std::scoped_lock guard{ lock };
		switch (a_message->type) {
		case F4SE::MessagingInterface::kPreSaveGame:
			saving = name();
			machine.SaveBegins(saving);
			REX::INFO("the game saves {}", saving);
			break;
		case F4SE::MessagingInterface::kPostSaveGame:
			machine.SaveEnds(saving);
			if (!toCollect.empty() && machine.Where() == Journey::Phase::Home) {
				work.Push([ticket = std::exchange(toCollect, {})] {
					if (auto note = Notes::Read(Notes::File(stateFolder, ticket))) {
						note->collected = true;
						WriteNote(ticket, *note);
					}
				});
			}
			saving.clear();
			break;
		case F4SE::MessagingInterface::kPreLoadGame:
			REX::INFO("the game loads {}", name());
			work.Invalidate();
			arrived.clear();
			scene.Stop();
			Queue(machine.LoadBegins(name(), Now()));
			break;
		case F4SE::MessagingInterface::kPostLoadGame:
			{
				const bool worked = a_message->data != nullptr;
				REX::INFO("loaded: {}", worked);
				Queue(machine.LoadEnds(worked, Now()));
				if (machine.Where() == Journey::Phase::Inside) {
					work.Push([name = memory, game = work.Generation()] {
						auto                   rules = RulesOf(name);
						const std::scoped_lock guard{ lock };
						if (game != work.Generation() || machine.Where() != Journey::Phase::Inside) {
							return;
						}
						scene.Start(std::move(rules));
						looked = Now();
					});
				}
				if (worked && !arrived.empty() && machine.Where() == Journey::Phase::Home) {
					work.Push([ticket = std::exchange(arrived, {}), game = work.Generation()] { Arrive(ticket, game); });
				}
				break;
			}
		case F4SE::MessagingInterface::kNewGame:
			work.Invalidate();
			arrived.clear();
			scene.Stop();
			Queue(machine.NewGame());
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
	a_info->name = "IronManMemories";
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
	save->SetUniqueID('IMEM');
	save->SetSaveCallback(OnSave);
	save->SetLoadCallback(OnLoad);
	save->SetRevertCallback(OnRevert);

	F4SE::GetPapyrusInterface()->Register(Register);
	F4SE::GetMessagingInterface()->RegisterListener(OnMessage);

	// Returning false would unload the DLL while the game still calls its functions.
	return true;
}
