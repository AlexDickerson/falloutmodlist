#include "AttachPoints.h"

#include <cstdio>

// The names are ones the installed gun mods use.
int AttachPointsTests()
{
	using namespace AttachPoints;

	int        failures = 0;
	const auto is = [&](Kind a_kind, const char* a_point, const char* a_part) {
		if (const auto got = Classify(a_point, a_part); got != a_kind) {
			std::printf("FAILED: %s on %s is \"%s\", not \"%s\"\n", a_part, a_point, Label(got), Label(a_kind));
			++failures;
		}
	};

	is(Kind::kSight, "ap_gun_Scope", "x6 Scope");
	is(Kind::kSight, "ap_SVD_Handguard_Sight", "[Sights] Vortex Razor UH-1");
	is(Kind::kSight, "ap_OMEN_TA31-RMR", "[Mounted Sight] None");
	is(Kind::kMuzzle, "ap_gun_Muzzle", "Suppressor");
	is(Kind::kMuzzle, "ap_gun_Muzzle", "M9 Barrel Extension");
	is(Kind::kMuzzle, "ap_gun_Barrel", "[Muzzle] Suppressor");
	is(Kind::kMuzzle, "ap_SRSA2_Brake", "[Brake] None");
	is(Kind::kMagazine, "ap_gun_Mag", "100 Rd Drum Magazine");
	is(Kind::kMagazine, "ap_AM_Mag_762", "7.62x39 90 round metal mag");
	is(Kind::kMagazine, "ap_SigSauerP320_Mag_Agency", "[Mag] Extended");
	is(Kind::kRail, "ap_MWIIstango25_ModRailLower", "[Underbarrel] Bipod V9 Grip");
	is(Kind::kRail, "ap_MP7A2_Foregrip", "[Grip] AFG2");
	is(Kind::kRail, "ap_MWM19_Lasersight", "[Lower Rail] Tac Laser");
	is(Kind::kRail, "ap_gun_DakAccessory", "Flashlight");
	is(Kind::kRail, "ap_SKS_FL", "Flashlight - Left Rail");

	is(Kind::kBench, "ap_gun_Barrel", "Barrel - 16.3\" AKM Barrel w/Foregrip");
	is(Kind::kBench, "ap_MWMpapa5_Barrel", "[Barrel] Subsonic Integral Suppressor");
	is(Kind::kBench, "ap_gun_Grip", "[Stock] Unfolded");
	is(Kind::kBench, "ap_gun_receiver", "Light Frame Receiver");
	is(Kind::kBench, "ap_MK16_PistolGrip", "[Pistol Grip] TangoDown");
	is(Kind::kBench, "ap_MK16_Handguard", "[Handguard] PMM Rail E");
	is(Kind::kBench, "ap_MK16_RailGuides", "None");
	is(Kind::kBench, "ap_IW_NV4_ModRailLower3", "[Attachment Option 3] Stock");
	is(Kind::kBench, "ap_gun_DakAccessory", "Strength Charm");
	is(Kind::kBench, "ap_FO12_Magnification_Scope", "[Magnification] x6");
	is(Kind::kBench, "ap_G36_MagwellAdapter", "[Magwell] HK G36 to AR-15 Mag Adapter");
	is(Kind::kBench, "ap_American180_Reticle", "Red Dot Sight");
	is(Kind::kBench, "", "");
	return failures;
}
