#include "Aim.h"

#include <cstdio>

int main()
{
	int        failures = 0;
	const auto check = [&](bool a_ok, const char* a_what) {
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	};

	check(Rules::KeyCode(0) == 0, "the first place is no key");
	check(Rules::KeyCode(6) == 'L' && Rules::KeyCode(10) == 'U', "the shipped keys are L and U");
	check(Rules::KeyCode(18) == 0xA0, "the last place is left Shift");
	check(Rules::KeyCode(19) == 0 && Rules::KeyCode(-1) == 0, "a place outside the list is no key");

	check(Rules::IsBeam("LaserSightBeam") && Rules::IsBeam("LaserSightBeamHS") && Rules::IsBeam("LaserSightDot:0"), "the base game's names");
	check(Rules::IsBeam("_LaserBeam") && Rules::IsBeam("_LaserDot") && Rules::IsBeam("BeamL:0"), "names of other mods");
	check(!Rules::IsBeam("LaserSightBone:0") && !Rules::IsBeam("LaserSight:0") && !Rules::IsBeam("LaserReflexSight"), "the case and sights stay");
	check(!Rules::IsBeam("") && !Rules::IsBeam("TritiumDot019:0"), "a night sight is no beam by itself");
	check(Rules::IsCylinderBeam("Cylinder.003_Cylinder.003_None") && !Rules::IsCylinderBeam("Cylinder"), "only the one cylinder");

	check(Rules::IsDot("LaserSightDot:0") && Rules::IsDot("_LaserDot") && !Rules::IsDot("LaserSightBeam:0") && !Rules::IsDot("TritiumDot019:0"), "which shapes are a dot");
	const auto blue = Rules::DotColor({ 0.0f, 0.0f, 0.5f });
	check(blue.b > 0.99f && blue.r > 0.1f && blue.r < 0.2f && blue.r == blue.g, "a dot keeps its color, with some white in it");
	check(Rules::DotColor({ 0.0f, 0.0f, 0.0f }).r == 1.0f, "no color becomes red");
	const auto orange = Rules::DotColor({ 1.0f, 0.14f, 0.0f });
	check(orange.r > 0.99f && orange.g < 0.15f, "an orange red becomes red");
	check(Rules::DotShrink(0.0f, 1.0f, false) == 2.5f && Rules::DotShrink(1300.0f, 1.0f, false) == 2.0f && Rules::DotShrink(9000.0f, 1.0f, false) == 1.0f,
		"a mod's texture: small nearby, larger far away, up to the whole shape");
	check(Rules::DotShrink(100.0f, 2.0f, false) == 1.25f && Rules::DotShrink(100.0f, 9.0f, false) == 1.0f, "a mod's texture: the size setting");
	check(Rules::DotShrink(100.0f, 1.0f, true) == 1.0f && Rules::DotShrink(1400.0f, 1.0f, true) == 0.5f && Rules::DotShrink(9000.0f, 1.0f, true) == 0.35f,
		"our texture: whole nearby, only its middle far away");
	check(Rules::DotShrink(100.0f, 0.5f, true) == 2.0f, "our texture: the size setting");

	check(Rules::NightShrink(1.0f, 150.0f, 450.0f) == 3.0f && Rules::NightShrink(0.5f, 1400.0f, 450.0f) == 0.5f && Rules::NightShrink(1.0f, 150.0f, 0.0f) == 1.0f,
		"night vision: no larger on the screen nearby");

	const Rules::Vector from{ 0.0f, 2.0f, 0.0f }, to{ 1.0f, 300.0f, -2.0f };
	const Rules::Turn   turn{ from, to };
	const auto          turned = turn(from);
	const auto          miss = turned.Cross(to);
	check(turn.Small() && miss.Dot(miss) < 1e-4f && std::abs(turned.Dot(turned) - 4.0f) < 1e-4f, "a beam turns to the spot and keeps its length");
	const auto side = turn({ 1.0f, 0.0f, 0.0f });
	check(std::abs(side.Dot(turned)) < 1e-4f && std::abs(side.Dot(side) - 1.0f) < 1e-4f, "its sides turn along");
	check(!Rules::Turn({ 0.0f, 1.0f, 0.0f }, { 1.0f, 1.0f, 0.0f }).Small() && !Rules::Turn({ 0.0f, 1.0f, 0.0f }, { 0.0f, -1.0f, 0.0f }).Small() &&
			  !Rules::Turn({ 0.0f, 0.0f, 0.0f }, to).Small(),
		"a beam that points elsewhere stays");

	const auto picks = Rules::ReadPicks("000183|MWIIM4.esp=green\r\n000001|[COD]BO6Kent.esp=purple\n\nnonsense\n=red\n000002|a.esp=pink\n000003|b=c.esp=blue");
	check(picks.size() == 3 && picks.at("000183|MWIIM4.esp") == 2 && picks.at("000001|[COD]BO6Kent.esp") == 4 && picks.at("000003|b=c.esp") == 3,
		"picked colors are read, the rest is dropped");
	check(Rules::ReadPicks(Rules::WritePicks(picks)) == picks && Rules::WritePicks({ { "x", 0 } }).empty(), "picked colors are kept, the original needs no line");

	for (const auto name : { "WestTek_Imod_NightVision", "WestTek_Imod_NightVisionBRIGHTEST", "zd_ScopeNightVision", "zd_RiotNightVision", "AER15_IMAD_ATS_NV1", "00CWzd_ScopeTargetingIR" }) {
		check(Rules::IsNightVision(name), "a night vision filter counts");
	}
	for (const auto name : { "", "WestTek_Imod_Thermal", "zd_ThermalOptics", "zd_ScopeNightVision_SR2", "zd_ScopeNightVision_AKM", "zd_ScopeNightVision_AKM1", "zd_ScopeNightVision_AsvalExperimental", "WestTek_ImodOff_NightVision", "Zd_NightVisionTransOff", "zd_ScopeTargeting", "M500_ReapIR_IMAD", "FS_IMOD_SunglassesDimEffect_01_Julbo01" }) {
		check(!Rules::IsNightVision(name), "thermal, fading and other filters don't");
	}
	check(Rules::ReadPicks("a=infrared").at("a") == Rules::INFRARED, "infrared is kept like the other colors");

	using Key = Rules::TapOrHold;
	Key key;
	check(key.Look(true, 0.0f) == Key::Event::kNone && key.Look(true, 0.2f) == Key::Event::kNone && key.Look(false, 0.2f) == Key::Event::kTap, "a tap");
	check(key.Look(false, 0.0f) == Key::Event::kNone, "one tap only");
	check(key.Look(true, 0.0f) == Key::Event::kNone && key.Look(true, 0.6f) == Key::Event::kHold && key.Look(true, 0.7f) == Key::Event::kNone &&
			  key.Look(true, 1.3f) == Key::Event::kHold && key.Look(false, 1.4f) == Key::Event::kNone,
		"holding repeats and is no tap");
	check(key.Look(true, 0.0f) == Key::Event::kNone && key.Look(false, 0.1f) == Key::Event::kTap, "a tap after holding");

	Rules::Recheck recheck;
	check(!recheck.Due(0.1f, false), "nothing to do right after a look");
	check(recheck.Due(0.0f, true), "a change is handled at once");
	check(!recheck.Due(0.2f, false) && recheck.Due(0.1f, false), "a look every quarter second");

	const auto close = [](Rules::Vector a, Rules::Vector b) { return (a - b).Dot(a - b) < 0.000001f; };
	check(close(Aim::Forward(0, 0), { 0, 1, 0 }) && close(Aim::Forward(1.57079633f, 0), { 1, 0, 0 }) &&
	          close(Aim::Forward(0, 1.57079633f), { 0, 0, -1 }), "north, east and down");
	Aim::Frame frame{};
	check(!Aim::Orient({}, frame) && !Aim::Orient({ 0, -1, 0 }, frame), "no zero or backward beam");
	Rules::Vector view{};
	check(Aim::ViewDirection({ 2, 0, 0 }, { 0, 0, 3 }, { 0, 1, 0 }, view) && close(view, { 0, 1, 0 }),
		"screen centre faces positive depth");
	check(Aim::ViewDirection({ 1, 0, 0 }, { 0, 3, 4 }, { 0, 4, -3 }, view) && close(view, { 0, 0.8f, -0.6f }),
		"pitched camera");
	check(!Aim::ViewDirection({}, {}, {}, view) && !Aim::ViewDirection({ 1, 0, 0 }, { 0, 1, 0 }, { 1, 0, 0 }, view) &&
	          close(view, { 0, 0.8f, -0.6f }), "invalid projection preserves fallback");
	check(Aim::Convergence(1) == 1 && Aim::Convergence(0.9962f) == 1 && Aim::Convergence(0.9659f) == 0 &&
	          Aim::Convergence(-1) == 0, "converge through five degrees and follow barrel from fifteen");
	check(Aim::Convergence(0.99f) > Aim::Convergence(0.98f) && Aim::Convergence(0.98f) > 0 &&
	          Aim::Convergence(0.99f) < 1, "smooth intermediate direction");
	Aim::Reload fade;
	check(std::abs(fade.Update(true, 0.075f) - 0.5f) < 0.0001f && fade.Update(true, 0.075f) == 0 &&
	          fade.Update(false, 0.075f) == 0.5f && fade.Update(false, 0.075f) == 1, "reload eases both ways");
	check(Aim::Near({ 4000, 0, 0 }) && !Aim::Near({ 3200, 2500, 0 }) && Aim::NPC_RANGE == 8000, "NPC limits");
	Aim::Gate gate;
	gate.PlayerUpdated();
	check(gate.CanPlace(false) && !gate.CanPlace(true), "pause suppresses placement");
	gate.Screen(true);
	gate.PlayerUpdated();
	check(!gate.CanPlace(false), "player updates during loading do not reopen placement");
	gate.Screen(false);
	check(!gate.CanPlace(false), "still blocked until the next player update");
	gate.PlayerUpdated();
	check(gate.CanPlace(false), "first update after close resumes placement");
	Aim::Sweep sweep;
	check(sweep.Begin(0) && sweep.End(0.25f, 12) == 3, "quarter of the actors");
	sweep.next = 3;
	check(sweep.End(1, 12) == 7 && !sweep.Begin(12), "slow frame caps work and retains backlog");
	sweep.next = 12;
	check(sweep.Begin(12) && sweep.next == 0, "new snapshot after the last actor");
	Aim::Times samples;
	samples.Add(10);
	samples.Add(30);
	check(samples.Average() == 20 && samples.worst == 30, "average and worst");
	for (float distance : { 50.0f, 1000.0f, 30000.0f }) {
		const Rules::Vector direction{ -9, distance, 4 };
		Rules::Vector unit{};
		check(Aim::Unit(direction, unit) && Aim::Orient(direction, frame) && close(frame.y, unit), "beam follows the hit");
		check(close(frame.x.Cross(frame.y), frame.z), "right handed rotation");
		const Rules::Vector center{ 1.9f, 0, -0.4f };
		check(close(frame.Local(frame.World(center)), center), "offset survives a round trip");
	}
	check(Aim::ExtraBeam("Beam", "Beam:0") && Aim::ExtraDot("Beam", "TritiumDot:0") &&
	          !Aim::ExtraDot("ReflexSight", "TritiumDot:0") && !Aim::ExtraBeam("Accessory", "Cylinder"),
		"extra names only in laser assemblies");
	check(Aim::ExtraBeam("LaserSightBeam2", ":24") && !Aim::ExtraDot("LaserSightBeam3", ":32"), "separate emitters");

	if (failures == 0) {
		std::puts("all passed");
	}
	return failures;
}
