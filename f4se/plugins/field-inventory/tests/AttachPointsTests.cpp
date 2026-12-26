#include "AttachPoints.h"
#include "AttachRules.h"

#include <cstdio>

// The names are ones the installed gun mods use.
int AttachPointsTests()
{
	using namespace AttachPoints;

	int        failures = 0;
	const auto is = [&](Kind a_kind, const char* a_point, const char* a_part) {
		if (const auto got = Classify(a_point, a_part); got != a_kind) {
			std::printf("FAILED: %s on %s is \"%s\", not \"%s\"\n", a_part, a_point, Label(got, a_point).c_str(), Label(a_kind, a_point).c_str());
			++failures;
		}
	};

	is(Kind::kSight, "ap_gun_Scope", "x6 Scope");
	is(Kind::kSight, "ap_SVD_Handguard_Sight", "[Sights] Vortex Razor UH-1");
	is(Kind::kSight, "ap_OMEN_TA31-RMR", "[Mounted Sight] None");
	is(Kind::kMuzzle, "ap_gun_Muzzle", "Suppressor");
	is(Kind::kMuzzle, "ap_gun_Muzzle", "M9 Barrel Extension");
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

	// The same without the labels in front.
	is(Kind::kSight, "ap_SR25_TA31RMR", "Mini Reflex");
	is(Kind::kSight, "ap_SR25_Micro", "Micro Red Dot");
	is(Kind::kBench, "ap_SR25_TA31RMRMount", "Mini Reflex Mount");
	is(Kind::kRail, "ap_gun_DakAccessory", "None");
	is(Kind::kBench, "ap_gun_DakAccessory", "Side Saddle");
	is(Kind::kBench, "ap_SR25_QRP2MountSpacer", "Standard");
	is(Kind::kRail, "ap_OMEN_ModRailLeft", "Laser, Black");
	is(Kind::kBench, "ap_MK16_BottomRailGuide", "M-LOK");
	is(Kind::kBench, "ap_IW_NV4_ModRailLower3", "Stock");
	const auto called = [&](Kind a_kind, const char* a_point, const char* a_label) {
		if (const auto got = Label(a_kind, a_point); got != a_label) {
			std::printf("FAILED: %s is called \"%s\"\n", a_point, got.c_str());
			++failures;
		}
	};
	called(Kind::kRail, "ap_OMEN_ModRailLeft", "Left rail");
	called(Kind::kRail, "ap_MWIIM4_ModRailLower", "Lower rail");
	called(Kind::kRail, "ap_R700_RailR", "Right rail");
	called(Kind::kRail, "ap_G36_ModRailUpper", "Top rail");
	called(Kind::kRail, "ap_M14_Foregrip", "Foregrip");
	called(Kind::kSight, "ap_gun_Scope", "Sight");

	using namespace AttachRules;
	const auto check = [&](bool a_ok, const char* a_what) {
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	};
	for (const auto name : { "[Muzzle] None", "No Bipod", "Stock - Removed", "Attachment [Left] - None", " No left rail attachments", "[No front modules]", "[LAM] Non" }) {
		check(IsNothing(name), name);
	}
	for (const auto name : { "", "Noveske KX3", "[Mag] Standard", "Nonet Sight", "Flashlight" }) {
		check(!IsNothing(name), name);
	}

	// Gun: points 1 (muzzle) and 2 (sight). The mount 20 sits on 2 and brings 3, where the small sight 30 sits.
	const std::vector<std::uint16_t> gun{ 1, 2 };
	const std::vector<Part>          parts{ { 10, 1, {} }, { 20, 2, { 3 } }, { 30, 3, { 4 } }, { 40, 4, {} } };
	const Part                       plain{ 21, 2, {} }, mount{ 22, 2, { 3 } }, muzzle{ 11, 1, {} };
	check(Orphans(gun, parts, 10, &muzzle).empty(), "a muzzle for a muzzle");
	check(Orphans(gun, parts, 20, &plain) == std::vector<std::uint32_t>{ 30, 40 }, "what the mount held comes off, and what that held");
	check(Orphans(gun, parts, 20, &mount).empty(), "another mount holds it as well");
	check(Orphans(gun, parts, 20, nullptr).size() == 2, "nothing in its place");

	using Op = Change::Op;
	check(Apply(30, { { Op::kSet, 45, 0 } }, true) == 45, "set");
	check(Apply(30, { { Op::kMultiply, 0.5, 0 }, { Op::kMultiply, 0.5, 0 } }, true) == 60, "shares add up");
	check(Apply(30, { { Op::kMultiply, 0.5, 0 }, { Op::kSet, 10, 0 } }, true) == 25, "set comes first, shares are of the gun's own number");
	check(Apply(30, { { Op::kAdd, 5, 1 }, { Op::kSet, 10, 0 } }, true) == 15, "priority");
	check(Apply(7, { { Op::kMultiply, 0.5, 0 } }, true) == 10, "whole numbers are cut");
	return failures;
}
