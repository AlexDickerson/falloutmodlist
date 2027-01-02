#pragma once

// Loads the features of a DLL that holds several. Only the DLL's own main.cpp includes this.
//
// - Each feature has a switch in Data\F4SE\Plugins\<DLL>.ini, under [Features].
// - Each feature keeps its own log, <Feature>.log. It is missing if the feature is off.
// - If one can't start, the others still do.

#include "Feature.h"
#include "SourceFolder.h"
#include "Startup.h"

#include <spdlog/sinks/base_sink.h>
#include <spdlog/sinks/basic_file_sink.h>
#include <spdlog/spdlog.h>

#include <exception>
#include <mutex>
#include <span>

namespace Group
{
	struct Entry
	{
		const char* name;    // also of its log and its switch
		const char* folder;  // in the DLL's folder; log lines find their feature by it
		void (*start)(Feature&);
		Feature feature{};
		bool    on{ false };
	};

	inline std::span<Entry> entries;

	// Sends each line to the log of the feature whose source file wrote it. Lines from shared/ and the library go to the DLL's.
	class Logs : public spdlog::sinks::base_sink<std::mutex>
	{
	public:
		explicit Logs(spdlog::sink_ptr a_rest) :
			rest(std::move(a_rest))
		{}

		void Add(const Entry& a_entry, const std::filesystem::path& a_file)
		{
			auto sink = std::make_shared<spdlog::sinks::basic_file_sink_st>(a_file.string(), true);
			sink->set_pattern("[%T.%e] [%=5t] [%L] %v");  // as CommonLibF4 writes the others
			const std::scoped_lock lock{ mutex_ };
			files.emplace_back(a_entry.folder, std::move(sink));
		}

	protected:
		void sink_it_(const spdlog::details::log_msg& a_message) override
		{
			const auto folder = SourceFolder::Of(a_message.source.filename ? a_message.source.filename : "");
			const auto found = std::ranges::find(files, folder, [](const auto& a_file) { return a_file.first; });
			auto&      sink = found != files.end() ? *found->second : *rest;
			sink.log(a_message);
			sink.flush();  // so that nothing is lost in a crash
		}

		void flush_() override {}

	private:
		spdlog::sink_ptr                                           rest;
		std::vector<std::pair<std::string_view, spdlog::sink_ptr>> files;
	};

	inline std::shared_ptr<Logs> SplitLog()
	{
		auto& sinks = spdlog::default_logger()->sinks();
		if (sinks.empty()) {
			return nullptr;
		}
		auto logs = std::make_shared<Logs>(sinks.back());  // the file comes last
		sinks.back() = logs;
		return logs;
	}

	inline void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		if (a_message->type == F4SE::MessagingInterface::kPostLoad) {
			for (const auto& entry : entries) {
				if (REX::W32::GetModuleHandleA(std::format("{}.dll", entry.name).c_str())) {
					REX::ERROR("the old {}.dll is installed too, so it runs twice; remove it", entry.name);
				}
			}
		}
		for (const auto& entry : entries) {
			if (entry.on && entry.feature.listener) {
				entry.feature.listener(a_message);
			}
		}
	}

	inline void Save(const F4SE::SerializationInterface* a_save)
	{
		for (const auto& entry : entries) {
			if (entry.on && entry.feature.save) {
				if (SaveSections::Begin(*a_save, entry.feature.id)) {
					const SaveFile section{ *a_save };
					entry.feature.save(&section);
				} else {
					REX::ERROR("could not save anything for {}", entry.name);
				}
			}
		}
	}

	inline void Load(const F4SE::SerializationInterface* a_save)
	{
		SaveSections::Load(*a_save, [](std::uint32_t a_id, const SaveFile& a_section) {
			for (const auto& entry : entries) {
				if (entry.on && entry.feature.load && entry.feature.id == a_id) {
					entry.feature.load(&a_section);
				}
			}
		});
	}

	inline void Revert(const F4SE::SerializationInterface*)
	{
		for (const auto& entry : entries) {
			if (entry.on && entry.feature.revert) {
				entry.feature.revert(nullptr);
			}
		}
	}

	inline bool Query(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info, const char* a_name)
	{
		a_info->infoVersion = F4SE::PluginInfo::kVersion;
		a_info->name = a_name;
		a_info->version = 1;
		return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
	}

	// a_saveID is the DLL's place in the save, 0 if no feature keeps anything. It must never change.
	// a_trampoline is what all features together need.
	inline bool Start(const F4SE::LoadInterface* a_f4se, std::span<Entry> a_entries, std::size_t a_trampoline, std::uint32_t a_saveID)
	{
		if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
			return false;
		}
		Startup::Init(a_f4se, { .trampoline = a_trampoline != 0, .trampolineSize = a_trampoline });
		entries = a_entries;

		// First, because without it nothing may hook the game: returning false unloads the DLL.
		if (!F4SE::GetMessagingInterface()->RegisterListener(OnMessage)) {
			REX::ERROR("F4SE takes no listener, so nothing is on");
			return false;
		}
		if (a_saveID) {
			const auto save = F4SE::GetSerializationInterface();
			save->SetUniqueID(a_saveID);
			save->SetSaveCallback(Save);
			save->SetLoadCallback(Load);
			save->SetRevertCallback(Revert);
		}

		const auto name = F4SE::GetPluginName();
		const auto ini = std::format(".\\Data\\F4SE\\Plugins\\{}.ini", name);
		const auto logs = SplitLog();
		const auto folder = Startup::LogFolder();
		for (auto& entry : entries) {
			if (REX::W32::GetPrivateProfileIntA("Features", entry.name, 1, ini.c_str()) == 0) {
				REX::INFO("{} is switched off", entry.name);
				continue;
			}
			try {
				if (logs && folder) {
					const auto file = *folder / (Startup::CopyFolder() + entry.name + ".log");
					OldLogs::Keep(file);
					logs->Add(entry, file);
				}
			} catch (const std::exception& error) {
				REX::WARN("{} has no log of its own: {}", entry.name, error.what());
			}
			try {
				entry.start(entry.feature);
				entry.on = true;
				REX::INFO("{} is on", entry.name);
			} catch (const std::exception& error) {
				REX::ERROR("{} could not start: {}", entry.name, error.what());
			}
		}
		return true;
	}
}

// Other DLLs ask this through FeatureLink.h.
extern "C" __declspec(dllexport) bool IronMan_IsOn(const char* a_feature)
{
	const auto found = std::ranges::find(Group::entries, std::string_view{ a_feature }, [](const Group::Entry& a_entry) { return std::string_view{ a_entry.name }; });
	return found != Group::entries.end() && found->on;
}
