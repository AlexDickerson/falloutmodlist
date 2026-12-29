#include "Clean.h"
#include "Rules.h"
#include "System.h"

#include <GameThread.h>
#include <Startup.h>

// The Windows headers in there define an ERROR macro, which breaks REX::ERROR.
#include "PrismaUI_F4_API.h"
#ifdef ERROR
#	undef ERROR
#endif

// A key collects what helps with a bug into one report: a note, the frame on screen, logs and the state of the game. The
// page shows all of it first, and the player takes out what they don't want. Nothing is sent anywhere yet: the report is a
// folder in My Games\Fallout4\F4SE\ErrorReports.
namespace
{
	namespace fs = std::filesystem;

	constexpr const char* DEFAULTS_FILE{ ".\\Data\\MCM\\Config\\ErrorReport\\settings.ini" };
	constexpr const char* SETTINGS_FILE{ ".\\Data\\MCM\\Settings\\ErrorReport.ini" };
	constexpr const char* PAGE{ "ErrorReport/index.html" };

	struct File
	{
		std::string name;  // inside the report, such as logs/GunLights.log
		std::string data;
	};

	std::atomic<std::int32_t>      key{ 0 };
	std::atomic<bool>              busy{ false };  // from the key press until the report is saved or dropped
	PRISMA_UI_API::IVPrismaUI11*   prisma{ nullptr };
	PrismaView                     view{ 0 };
	bool                           pageReady{ false };
	std::vector<File>              files;  // the report that the page shows
	System::Picture                frame;

	void LoadSettings()
	{
		const auto read = [](std::int32_t a_default, const char* a_file) {
			return static_cast<std::int32_t>(REX::W32::GetPrivateProfileIntA("Controls", "iReportKey", a_default, a_file));
		};
		key = Rules::KeyCode(read(read(3, DEFAULTS_FILE), SETTINGS_FILE));
		REX::INFO("key {}", key.load());
	}

	void Say(const char* a_text)
	{
		RE::SendHUDMessage::ShowHUDMessage(a_text, nullptr, false, false);
	}

	void* SwapChain()
	{
		const auto renderer = RE::BSGraphics::GetRendererData();
		return renderer ? reinterpret_cast<void*>(renderer->renderWindow[0].swapChain) : nullptr;
	}

	std::string Name(const RE::TESForm* a_form)
	{
		if (!a_form) {
			return "null";
		}
		auto name = std::string{ RE::TESFullName::GetFullName(*a_form) };
		if (name.empty()) {
			name = a_form->GetFormEditorID();
		}
		return std::format(R"({{"id":"{:08X}","name":{}}})", a_form->GetFormID(), Rules::JsonText(name));
	}

	std::string Weapon(RE::PlayerCharacter& a_player)
	{
		std::string out;
		if (!a_player.inventoryList) {
			return "[]";
		}
		const RE::BSAutoReadLock lock{ a_player.inventoryList->rwLock };
		for (auto& item : a_player.inventoryList->data) {
			if (!item.object || !item.object->IsWeapon()) {
				continue;
			}
			std::uint32_t stackID = 0;
			for (auto stack = item.stackData.get(); stack; stack = stack->nextStack.get(), ++stackID) {
				if (!stack->IsEquipped()) {
					continue;
				}
				std::string mods;
				if (const auto parts = stack->extra ? stack->extra->GetByType<RE::BGSObjectInstanceExtra>() : nullptr) {
					for (const auto& part : parts->GetIndexData()) {
						if (!part.disabled) {
							mods += (mods.empty() ? "" : ",") + Name(RE::TESForm::GetFormByID(part.objectID));
						}
					}
				}
				const auto name = item.GetDisplayFullName(stackID);
				out += std::format(R"({}{{"item":{},"called":{},"mods":[{}]}})", out.empty() ? "" : ",", Name(item.object), Rules::JsonText(name ? name : ""), mods);
			}
		}
		return "[" + out + "]";
	}

	std::string Nearby(RE::PlayerCharacter& a_player)
	{
		std::string out;
		int         count = 0;
		const auto  processes = RE::ProcessLists::GetSingleton();
		for (std::uint32_t i = 0; processes && i < processes->highActorHandles.size() && count < 60; ++i) {
			const auto actor = processes->highActorHandles[i].get();
			if (!actor || actor.get() == &a_player) {
				continue;
			}
			const auto distance = actor->GetPosition().GetDistance(a_player.GetPosition());
			if (distance > 5000.0F) {
				continue;
			}
			const auto name = actor->GetDisplayFullName();
			const auto base = actor->GetObjectReference();
			out += std::format(R"({}{{"ref":"{:08X}","base":"{:08X}","name":{},"distance":{:.0f},"dead":{},"combat":{},"hostile":{}}})", out.empty() ? "" : ",",
				actor->GetFormID(), base ? base->GetFormID() : 0, Rules::JsonText(name ? name : ""), distance, actor->IsDead(false), actor->IsInCombat(),
				actor->GetHostileToActor(&a_player));
			++count;
		}
		return "[" + out + "]";
	}

	std::string State(RE::PlayerCharacter& a_player)
	{
		const auto cell = a_player.GetParentCell();
		const auto position = a_player.GetPosition();
		const auto calendar = RE::Calendar::GetSingleton();
		const auto camera = RE::PlayerCamera::GetSingleton();
		const bool first = camera && (camera->QCameraEquals(RE::CameraState::kFirstPerson) || camera->QCameraEquals(RE::CameraState::kIronSights));
		return std::format("{{\n\"cell\":{},\n\"interior\":{},\n\"worldspace\":{},\n\"location\":{},\n\"position\":[{:.0f},{:.0f},{:.0f}],\n\"level\":{},\n"
						   "\"hour\":{:.2f},\n\"days\":{:.2f},\n\"combat\":{},\n\"firstPerson\":{},\n\"weapon\":{},\n\"nearby\":{}\n}}\n",
			Name(cell), cell && cell->IsInterior(), Name(cell && cell->IsExterior() ? cell->worldSpace : nullptr), Name(a_player.GetCurrentLocation()),
			position.x, position.y, position.z, a_player.GetLevel(), calendar && calendar->gameHour ? calendar->gameHour->GetValue() : 0.0F,
			calendar ? calendar->rawDaysPassed : 0.0F, a_player.IsInCombat(), first, Weapon(a_player), Nearby(a_player));
	}

	std::string LoadOrder()
	{
		std::string out = "Plugins\n";
		if (const auto data = RE::TESDataHandler::GetSingleton()) {
			for (const auto file : data->compiledFileCollection.files) {
				out += std::format("{:02X}     {}\n", file->GetCompileIndex(), file->GetFilename());
			}
			for (const auto file : data->compiledFileCollection.smallFiles) {
				out += std::format("FE {:03X} {}\n", file->GetSmallFileCompileIndex(), file->GetFilename());
			}
		}
		out += "\nF4SE plugins\n";
		std::error_code error;
		for (fs::directory_iterator it{ "Data\\F4SE\\Plugins", error }, end; !error && it != end; it.increment(error)) {
			const auto& path = it->path();
			if (_wcsicmp(path.extension().c_str(), L".dll") == 0) {
				std::error_code ignored;
				const auto      name = path.filename().u8string();
				out += std::format("{} ({} bytes)\n", std::string_view{ reinterpret_cast<const char*>(name.data()), name.size() }, fs::file_size(path, ignored));
			}
		}
		return out;
	}

	std::string Versions()
	{
		return std::format("Game {}\nF4SE {}\nError Report build {}\n", F4SE::GetRuntimeVersion().string(), F4SE::GetF4SEVersion().string(), BUILD_COMMIT);
	}

	std::string ReadAll(const fs::path& a_file)
	{
		std::ifstream in{ a_file, std::ios::binary };
		if (!in) {
			return {};
		}
		return std::string{ std::istreambuf_iterator<char>{ in }, std::istreambuf_iterator<char>{} };
	}

	std::string Utf8Name(const fs::path& a_file)
	{
		const auto name = a_file.filename().u8string();
		return std::string{ reinterpret_cast<const char*>(name.data()), name.size() };
	}

	// The F4SE folder, or the own one of a test copy.
	std::optional<fs::path> LogFolder()
	{
		auto folder = Startup::LogFolder();
		if (folder && !Startup::CopyFolder().empty()) {
			*folder /= Startup::CopyFolder();
		}
		return folder;
	}

	// The logs written since the game started. After a crash of the last days, also that crash log and the logs of the
	// launch before this one. The crash logger writes to the F4SE folder itself, also in a test copy.
	void AddLogs(std::vector<File>& a_files)
	{
		const auto shared = Startup::LogFolder();
		const auto own = LogFolder();
		if (!shared || !own) {
			return;
		}
		std::error_code error;
		const auto      now = fs::file_time_type::clock::now();

		std::optional<fs::path> crash;
		fs::file_time_type      crashed{};
		for (fs::directory_iterator it{ *shared, error }, end; !error && it != end; it.increment(error)) {
			const auto name = Utf8Name(it->path());
			if (!name.starts_with("crash-") || !name.ends_with(".log")) {
				continue;
			}
			std::error_code ignored;
			const auto      written = it->last_write_time(ignored);
			if (!ignored && written > crashed && now - written < std::chrono::days{ 7 }) {
				crashed = written;
				crash = it->path();
			}
		}
		if (crash) {
			a_files.push_back({ "logs/" + Utf8Name(*crash), Rules::Cut(ReadAll(*crash), Rules::LOG_LIMIT, false) });
		}

		const auto game = System::Running();
		for (const auto& folder : { *shared, *own }) {
			error.clear();
			for (fs::directory_iterator it{ folder, error }, end; !error && it != end; it.increment(error)) {
				const auto name = Utf8Name(it->path());
				if (!name.ends_with(".log") || name.starts_with("crash-")) {
					continue;
				}
				std::error_code ignored;
				const auto      written = it->last_write_time(ignored);
				const bool      before = name.ends_with(".1.log");
				const bool      current = !ignored && now - written <= game;
				if (!(current && !before) && !(before && crash)) {
					continue;
				}
				const auto wanted = "logs/" + name;
				if (std::ranges::find(a_files, wanted, &File::name) == a_files.end()) {
					a_files.push_back({ wanted, Rules::Cut(ReadAll(it->path()), Rules::LOG_LIMIT, true) });
				}
			}
			if (folder == *own && *own == *shared) {
				break;
			}
		}
	}

	void Collect(RE::PlayerCharacter& a_player)
	{
		files.clear();
		files.push_back({ "versions.txt", Versions() });
		files.push_back({ "state.json", State(a_player) });
		files.push_back({ "load-order.txt", LoadOrder() });
		files.push_back({ "pc.txt", System::Machine(SwapChain()) });
		AddLogs(files);
		const auto names = System::Names();
		for (auto& file : files) {
			file.data = Clean::Scrub(file.data, names);
		}
		if (const auto picture = System::Jpeg(frame); !picture.empty()) {
			files.insert(files.begin(), { "screenshot.jpg", std::string{ picture.begin(), picture.end() } });
		}
		frame = {};
	}

	// Writes into a folder with a name ending in .part first, so that whoever reads the reports sees only whole ones.
	std::optional<std::string> Save(const Rules::Request& a_request)
	{
		const auto folder = LogFolder();
		if (!folder) {
			return std::nullopt;
		}
		const auto      time = std::chrono::floor<std::chrono::seconds>(std::chrono::system_clock::now());
		const auto      id = std::format("{:%Y-%m-%d_%H-%M-%S}Z", time);
		const auto      reports = *folder / "ErrorReports";
		const auto      part = reports / (id + ".part");
		std::error_code error;
		fs::create_directories(part / "logs", error);
		const auto write = [&](const std::string& a_name, const std::string& a_data) {
			const auto    path = part / fs::path{ std::u8string{ a_name.begin(), a_name.end() } };
			std::ofstream out{ path, std::ios::binary };
			out.write(a_data.data(), static_cast<std::streamsize>(a_data.size()));
			return out.good();
		};
		bool good = !error && write("note.txt", Clean::Scrub(a_request.note, System::Names()));
		for (const auto& file : files) {
			if (std::ranges::find(a_request.left, file.name) == a_request.left.end()) {
				good = write(file.name, file.data) && good;
			}
		}
		if (good) {
			fs::rename(part, reports / id, error);
		}
		if (!good || error) {
			REX::ERROR("report {} could not be written", id);
			return std::nullopt;
		}
		REX::INFO("report {} saved", id);
		return id;
	}

	void Close()
	{
		if (prisma && view && prisma->IsValid(view)) {
			prisma->Unfocus(view);
			prisma->Hide(view);
		}
		files.clear();
		busy = false;
	}

	void SendReport()
	{
		std::string list;
		for (const auto& file : files) {
			list += std::format(R"({}{{"name":{},"size":{}}})", list.empty() ? "" : ",", Rules::JsonText(file.name), file.data.size());
		}
		std::string picture;
		if (!files.empty() && files.front().name == "screenshot.jpg") {
			const auto& data = files.front().data;
			picture = Rules::Base64(reinterpret_cast<const std::uint8_t*>(data.data()), data.size());
		}
		const auto call = std::format(R"({{"files":[{}],"picture":"{}"}})", list, picture);
		prisma->InteropCall(view, "showReport", call.c_str());
	}

	void Open()
	{
		prisma->Show(view);
		if (!prisma->Focus(view, true)) {
			REX::ERROR("PrismaUI did not give the page the keyboard and mouse");
			Say("The error report screen did not open");
			Close();
			return;
		}
		SendReport();
	}

	void OnPageReady(PrismaView a_view)
	{
		prisma->BindGameThreadUIEvent(a_view, "reportShow", [](const char* a_name, void*) {
			const auto file = std::ranges::find(files, std::string_view{ a_name ? a_name : "" }, &File::name);
			if (file != files.end()) {
				const auto text = Rules::JsonText(Rules::Cut(file->data, Rules::SHOWN_LIMIT, false));
				prisma->InteropCall(view, "showText", text.c_str());
			}
		}, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "reportSave", [](const char* a_text, void*) {
			if (!busy) {
				return;
			}
			const auto id = Save(Rules::ReadRequest(a_text ? a_text : ""));
			Close();
			const auto message = id ? "Error report saved: " + *id : std::string{ "The error report could not be saved" };
			Say(message.c_str());
		}, nullptr);
		prisma->BindGameThreadUIEvent(a_view, "reportClose", [](const char*, void*) { Close(); }, nullptr);
		pageReady = true;
		REX::INFO("page ready");
		if (busy && !files.empty()) {
			Open();
		}
	}

	// The frame is in: collect the rest and show it, or save it at once where there is no page.
	void Finish()
	{
		const auto player = RE::PlayerCharacter::GetSingleton();
		if (!player || !player->GetParentCell()) {
			busy = false;
			return;
		}
		Collect(*player);
		if (!prisma) {
			const auto id = Save({});
			const auto message = id ? "Error report saved without a note: " + *id : std::string{ "The error report could not be saved" };
			Say(message.c_str());
			Close();
			return;
		}
		if (view && prisma->IsValid(view)) {
			if (pageReady) {
				Open();
			}
			return;  // else OnPageReady opens it
		}
		pageReady = false;
		view = prisma->CreateView(PAGE, OnPageReady);
		if (!view) {
			REX::ERROR("PrismaUI could not load {}", PAGE);
			Say("The error report screen did not open");
			Close();
			return;
		}
		prisma->SetViewRole(view, PRISMA_UI_API::ViewRole::kPanel);
		prisma->SetViewOwnsEscape(view, true);
		prisma->Hide(view);
	}

	// On the game's thread of drawing.
	void Taken(System::Picture a_picture)
	{
		auto picture = std::make_shared<System::Picture>(std::move(a_picture));
		GameThread::AddTask("error report", [picture] {
			frame = std::move(*picture);
			Finish();
		});
	}

	void Press()
	{
		const auto ui = RE::UI::GetSingleton();
		const auto player = RE::PlayerCharacter::GetSingleton();
		// Not over another of these pages, and not before a game is loaded.
		if (!ui || !player || !player->GetParentCell() || ui->GetMenuOpen("MainMenu") || ui->GetMenuOpen("LoadingMenu") ||
			(prisma && prisma->IsAnyPanelVisible(view)) || busy.exchange(true)) {
			return;
		}
		REX::INFO("key pressed");
		if (!System::TakeFrame(SwapChain(), Taken)) {
			REX::WARN("no screenshot: the frames can't be read");
			Finish();
		}
	}

	class KeyHandler : public RE::BSInputEventUser
	{
		// Only listens. Answering false leaves the key to everything else that uses it.
		bool ShouldHandleEvent(const RE::InputEvent* a_event) override
		{
			const auto button = a_event ? a_event->As<RE::ButtonEvent>() : nullptr;
			if (button && button->device == RE::INPUT_DEVICE::kKeyboard && button->idCode != 0 && button->idCode == key && button->QJustPressed()) {
				GameThread::AddTask("error report key", Press);
			}
			return false;
		}
	};

	class MenuSink : public RE::BSTEventSink<RE::MenuOpenCloseEvent>
	{
		RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent& a_event, RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override
		{
			if (!a_event.opening && a_event.menuName == std::string_view{ "PauseMenu" }) {
				LoadSettings();  // MCM opens from there and saves each change right away
			}
			return RE::BSEventNotifyControl::kContinue;
		}
	};

	void Start()
	{
		static KeyHandler keys;
		static MenuSink   menus;

		const auto controls = RE::MenuControls::GetSingleton();
		const auto ui = RE::UI::GetSingleton();
		if (!controls || !ui) {
			REX::ERROR("the game isn't ready, so the key does nothing");
			return;
		}
		prisma = PRISMA_UI_API::RequestPluginAPI<PRISMA_UI_API::IVPrismaUI11>();
		if (!prisma) {
			REX::WARN("PrismaUI is missing or too old, so reports are saved without a note or preview");
		}
		LoadSettings();
		controls->RegisterHandler(&keys);
		ui->RegisterSink(&menus);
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
			if (busy) {
				Close();
			}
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
	a_info->name = "ErrorReport";
	a_info->version = 1;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se, {});
	return F4SE::GetMessagingInterface()->RegisterListener(OnMessage);
}
