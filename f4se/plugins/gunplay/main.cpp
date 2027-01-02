#include <Group.h>

namespace Features
{
	void AmmoModifiers(Feature& a_feature);
	void AmmoSwitch(Feature& a_feature);
	void BulletSpeed(Feature& a_feature);
	void BulletTime(Feature& a_feature);
	void CriticalHits(Feature& a_feature);
	void DamageThreshold(Feature& a_feature);
	void GunInertia(Feature& a_feature);
	void GunNoise(Feature& a_feature);
	void Magazines(Feature& a_feature);
	void ReloadRounds(Feature& a_feature);
	void Rig(Feature& a_feature);
	void SelectFire(Feature& a_feature);
	void ShellReload(Feature& a_feature);
	void SlideLock(Feature& a_feature);
	void WeaponStrength(Feature& a_feature);
}

namespace
{
	// In the order that the separate DLLs loaded in. Several hook the same places, so the order matters.
	Group::Entry features[]{
		{ "AmmoModifiers", "ammo-modifiers", Features::AmmoModifiers },
		{ "AmmoSwitch", "ammo-switch", Features::AmmoSwitch },
		{ "BulletSpeed", "bullet-speed", Features::BulletSpeed },
		{ "BulletTime", "bullet-time", Features::BulletTime },
		{ "CriticalHits", "critical-hits", Features::CriticalHits },
		{ "DamageThreshold", "damage-threshold", Features::DamageThreshold },
		{ "GunInertia", "gun-inertia", Features::GunInertia },
		{ "GunNoise", "gun-noise", Features::GunNoise },
		{ "Magazines", "magazines", Features::Magazines },
		{ "ReloadRounds", "reload-rounds", Features::ReloadRounds },
		{ "Rig", "rig", Features::Rig },
		{ "SelectFire", "select-fire", Features::SelectFire },
		{ "ShellReload", "shell-reload", Features::ShellReload },
		{ "SlideLock", "slide-lock", Features::SlideLock },
		{ "WeaponStrength", "weapon-strength", Features::WeaponStrength }
	};
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	return Group::Query(a_f4se, a_info, "IronManGunplay");
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	// Room for hooked calls: ammo-switch 128, bullet-speed 64, critical-hits 256, gun-noise 64, magazines 128, rig 128, select-fire 64, weapon-strength 128.
	return Group::Start(a_f4se, features, 960, 'IMGP');
}
