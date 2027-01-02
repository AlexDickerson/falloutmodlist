#include <Group.h>

namespace Features
{
	void GunLights(Feature& a_feature);
	void MuzzleFlash(Feature& a_feature);
	void NightVisionLight(Feature& a_feature);
	void WorldColors(Feature& a_feature);
}

namespace
{
	// In the order that the separate DLLs loaded in. Several hook the same places, so the order matters.
	Group::Entry features[]{
		{ "GunLights", "gun-lights", Features::GunLights },
		{ "MuzzleFlash", "muzzle-flash", Features::MuzzleFlash },
		{ "NightVisionLight", "night-vision-light", Features::NightVisionLight },
		{ "WorldColors", "world-colors", Features::WorldColors }
	};
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	return Group::Query(a_f4se, a_info, "IronManVisuals");
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	// Room for hooked calls: gun-lights 64, muzzle-flash 64, world-colors 64.
	return Group::Start(a_f4se, features, 192, 0);
}
