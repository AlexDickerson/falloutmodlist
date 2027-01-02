#include "Damage.h"
#include "HitLog.h"

#include <Feature.h>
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

namespace Features
{
	void DamageThreshold(Feature& a_feature);
}

void Features::DamageThreshold(Feature& a_feature)
{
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
	a_feature.Listen(OnMessage);
}

// See DamageThresholdAPI.h.
extern "C" __declspec(dllexport) const DamageThreshold::Interface* DamageThreshold_Request(std::uint32_t a_version)
{
	static constexpr DamageThreshold::Interface api{ DamageThreshold::API_VERSION, Damage::AddModifier, Damage::AddObserver };
	return a_version <= DamageThreshold::API_VERSION ? &api : nullptr;
}
