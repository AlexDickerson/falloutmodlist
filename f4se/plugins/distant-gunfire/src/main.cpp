#include <Startup.h>

namespace
{
	// The audio thread handles a fade once the sound is loaded, even if the sound is still waiting for its travel time
	// to pass. Testing the "has been played" bit instead leaves the fade in the queue until the sound starts.
	bool FadeOnlyAfterStart()
	{
		// mov eax, [rdx+98h]; shr eax, 4; test al, 1; je <try again later>
		constexpr REL::Offset                  CHECK{ 0x1ACF2E1 };
		constexpr std::array<std::uint8_t, 13> CODE{ 0x8B, 0x82, 0x98, 0x00, 0x00, 0x00, 0xC1, 0xE8, 0x04, 0xA8, 0x01, 0x0F, 0x84 };
		constexpr std::ptrdiff_t               BIT{ 8 };
		constexpr std::uint8_t                 HAS_BEEN_PLAYED{ 8 };  // bit 4 is "loaded"

		const auto address = CHECK.address();
		return std::memcmp(reinterpret_cast<const void*>(address), CODE.data(), CODE.size()) == 0 &&
		       REL::WriteSafeData(address + BIT, HAS_BEEN_PLAYED);
	}
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "DistantGunfire";
	a_info->version = 1;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se);
	if (FadeOnlyAfterStart()) {
		REX::INFO("sounds fade only after they have started");
	} else {
		REX::ERROR("this Fallout4.exe is not laid out as expected, or another plugin changed it, so nothing was changed");
	}
	return true;
}
