#include "Console.h"
#include "Mailbox.h"
#include "Probe.h"

#include <GameThread.h>
#include <Startup.h>

#include <REX/W32/OLE32.h>
#include <REX/W32/SHELL32.h>

#include <chrono>
#include <exception>
#include <memory>
#include <system_error>
#include <thread>

namespace
{
	using namespace std::chrono_literals;

	constexpr auto POLL_INTERVAL = 100ms;

	std::optional<std::filesystem::path> BridgeFolder()
	{
		wchar_t*   documents{ nullptr };
		const auto result = REX::W32::SHGetKnownFolderPath(REX::W32::FOLDERID_Documents, REX::W32::KF_FLAG_DEFAULT, nullptr, &documents);
		const std::unique_ptr<wchar_t[], decltype(&REX::W32::CoTaskMemFree)> owner(documents, REX::W32::CoTaskMemFree);
		if (result != 0 || !documents) {
			return std::nullopt;
		}
		return std::filesystem::path(documents) / "My Games" / F4SE::GetSaveFolderName() / "F4SE" / Startup::CopyFolder() / "ConsoleBridge";
	}

	// Questions have a box and a thread of their own, so they never hold up the commands of the test that has this game.
	void Serve(Mailbox::Box a_box, std::filesystem::path a_pictures, bool a_questions)
	{
		while (true) {
			try {
				while (const auto request = a_box.Take()) {
					std::vector<Mailbox::Result> results;
					for (const auto& command : request->commands) {
						REX::INFO("{}: {}", request->id, command);
						if (a_questions && !Probe::IsQuestion(command)) {
							results.push_back({ .command = command, .error = "someone else is testing in this game, so only !item, !render, !roll and !id are allowed here" });
							continue;
						}
						results.push_back(Probe::IsProbe(command) ? Probe::Run(command, a_pictures) : Console::Run(command));
					}
					a_box.Finish(*request, results);
				}
			} catch (const std::exception& error) {
				REX::ERROR("{}", error.what());
			}
			std::this_thread::sleep_for(POLL_INTERVAL);
		}
	}

	// Commands need the game's forms, so nothing is accepted before they are loaded.
	// For the script of IronManQuickStart.esp (tools/gear-test-cell), which can't change the player's sex by itself.
	bool RunCommand(std::monostate, RE::BSFixedString a_command)
	{
		REX::INFO("quick start runs {}", a_command.c_str());
		GameThread::AddTask("quick start command", [command = std::string(a_command.c_str())] { RE::Console::ExecuteCommand(command.c_str()); });
		return true;
	}

	bool RegisterScript(RE::BSScript::IVirtualMachine* a_vm)
	{
		a_vm->BindNativeMethod("IronManQuickStart", "RunCommand", RunCommand);
		return true;
	}

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		static bool started = false;
		if (started || a_message->type != F4SE::MessagingInterface::kGameDataReady || !a_message->data) {
			return;
		}
		started = true;

		try {
			const auto folder = BridgeFolder();
			if (!folder) {
				REX::ERROR("could not find the Documents folder");
				return;
			}
			Mailbox::Box box(*folder);
			box.Open();
			Console::HookPlayer();
			box.SetReady(F4SE::GetRuntimeVersion().string());
			Mailbox::Box questions(*folder / "questions");
			questions.Open();
			std::error_code ignored;  // pictures that nobody collected in an earlier game
			std::filesystem::remove_all(*folder / "questions" / "pictures", ignored);
			questions.SetReady(F4SE::GetRuntimeVersion().string());
			std::thread(Serve, std::move(box), *folder / "pictures", false).detach();
			std::thread(Serve, std::move(questions), *folder / "questions" / "pictures", true).detach();
			REX::INFO("accepting requests");
		} catch (const std::exception& error) {
			REX::ERROR("could not start: {}", error.what());
		}
	}
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "ConsoleBridge";
	a_info->version = 3;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se);

	// From here on, always return true. F4SE unloads a plugin that returns false, and a hook or
	// listener that was already in place would then point at freed memory.
	if (Console::Install() && !F4SE::GetMessagingInterface()->RegisterListener(OnMessage)) {
		REX::ERROR("could not listen for F4SE messages");
	}
	F4SE::GetPapyrusInterface()->Register(RegisterScript);
	return true;
}
