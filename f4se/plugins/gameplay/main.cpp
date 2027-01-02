#include <Group.h>

namespace Features
{
	void DerivedStats(Feature& a_feature);
	void FreeCrafting(Feature& a_feature);
	void PowerArmorWeapons(Feature& a_feature);
}

namespace
{
	// In the order that the separate DLLs loaded in. Several hook the same places, so the order matters.
	Group::Entry features[]{
		{ "DerivedStats", "derived-stats", Features::DerivedStats },
		{ "FreeCrafting", "free-crafting", Features::FreeCrafting },
		{ "PowerArmorWeapons", "power-armor-weapons", Features::PowerArmorWeapons }
	};
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	return Group::Query(a_f4se, a_info, "IronManGameplay");
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	// Room for hooked calls: derived-stats 256, power-armor-weapons 192.
	return Group::Start(a_f4se, features, 448, 0);
}
