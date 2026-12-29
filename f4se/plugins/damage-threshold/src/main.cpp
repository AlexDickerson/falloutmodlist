#include "Damage.h"
#include "HitLog.h"

#include <Startup.h>

#include <fstream>
#include <iterator>

namespace
{
	Settings LoadSettings()
	{
		std::ifstream     file("Data/F4SE/Plugins/DamageThreshold.ini", std::ios::binary);
		const std::string text{ std::istreambuf_iterator<char>(file), {} };

		std::vector<std::string> problems;
		const auto               settings = Settings::Parse(text, problems);
		for (const auto& line : problems) {
			REX::WARN("ignored this line in DamageThreshold.ini: {}", line);
		}
		return settings;
	}

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		if (a_message->type == F4SE::MessagingInterface::kGameDataReady && a_message->data) {
			Damage::FindRecords();
		}
	}
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "DamageThreshold";
	a_info->version = 1;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se);

	auto settings = LoadSettings();
	if (settings.logHits) {
		const auto folder = Startup::LogFolder();
		if (!folder || !HitLog::Open(*folder / Startup::CopyFolder() / "DamageThreshold-hits.tsv", Damage::LogHeader())) {
			REX::ERROR("could not open the hit log, so hits are not recorded");
			settings.logHits = false;
		}
	}
	REX::INFO("rule {}, hit log {}, minimum damage {}", settings.applyRule ? "on" : "off", settings.logHits ? "on" : "off", settings.minimumDamage);
	Damage::Install(settings);
	F4SE::GetMessagingInterface()->RegisterListener(OnMessage);
	return true;
}

// See DamageThresholdAPI.h.
extern "C" __declspec(dllexport) const DamageThreshold::Interface* DamageThreshold_Request(std::uint32_t a_version)
{
	static constexpr DamageThreshold::Interface api{ DamageThreshold::API_VERSION, Damage::AddModifier, Damage::AddObserver };
	return a_version <= DamageThreshold::API_VERSION ? &api : nullptr;
}
