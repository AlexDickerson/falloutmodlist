#include "Lock.h"

#include <cstdio>
#include <sstream>

int main()
{
	int        failures = 0;
	const auto check = [&](bool a_ok, const char* a_what) {
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	};
	const auto near = [](std::optional<float> a_left, float a_right) { return a_left && std::abs(*a_left - a_right) < 0.001f; };

	std::istringstream file{ "# comment\r\n\r\n"
							 "Colt.esp|000F99|0 4.82 3.13|0 -3.67 0|0|Kimber Custom\r\n"
							 "glock19x.esp|00000802|0 5 1|0 -3 0|0.03|Glock 19\n"
							 "g36.esp|F9E|-0.6 11.8 3.67|0.06 -6.68 0.09|0|HK G36|WeaponExtra1|0 -1.18 5|0 -6.7 0\r\n"
							 "handle.esp|801|0 5 1|0 -3 0|0|x|WeaponTrigger|0 5 1|0 -3 0\n"
							 "half.esp|801|0 5 1|0 -3 0|0|x|WeaponExtra1|0 5 1\n"
							 "hk45.esp|1E|0 0 0|0 -3.31 0|0|HK45C|hide|Bullet1|hide|Bullet2\n"
							 "hide.esp|801|0 5 1|0 -3 0|0|x|hide|\n"
							 "broken.esp|zz|0 5 1|0 -3 0|0|x\n"
							 "short.esp|801|0 5|0 -3 0|0|x\n"
							 "still.esp|801|0 5 1|0 0 0|0|x\n"
							 "cut.esp|801|0 5 1\n" };
	std::vector<std::string> wrong;
	const auto               guns = Lock::Read(file, wrong);
	check(guns.size() == 4 && wrong.size() == 7, "good lines are read and broken ones reported");
	if (guns.size() != 4) {
		return 1;
	}
	const auto& gun = guns[0];
	const auto& colt = gun.parts[0];
	const auto& glock = guns[1];
	check(gun.plugin == "Colt.esp" && gun.id == 0xF99 && gun.parts.size() == 1 && colt.back.y == -3.67f && glock.taken == 0.03f, "the numbers arrive");

	const auto& g36 = guns[2];
	check(g36.parts.size() == 2 && g36.parts[0].bone == 0 && g36.parts[1].bone == 1 && g36.parts[1].rest.y == -1.18f, "a handle that moves with the bolt");
	check(guns[3].parts.size() == 1 && guns[3].hidden == std::vector<std::string>{ "Bullet1", "Bullet2" }, "parts to hide");
	const Lock::Part grease{ 0, { 0.0f, 1.5f, 0.0f }, { 0.0f, 5.29f, 0.0f } };
	check(near(Lock::Share(grease, { 0.0f, 6.79f, 0.0f }), 1.0f), "an open bolt stays forward");
	check(Lock::Share(grease, { 0.0f, -0.7f, 0.0f }).value_or(1.0f) < 0.0f, "and goes further back than where it rests");
	check(near(Lock::Share(g36.parts[1], { 0.0f, -7.88f, 5.0f }), 1.0f), "the handle is back too");

	check(near(Lock::Share(colt, { 0.0f, 4.82f, 3.13f }), 0.0f), "closed");
	check(near(Lock::Share(colt, { 0.0f, 1.15f, 3.13f }), 1.0f), "locked");
	check(Lock::Share(colt, { 0.0f, 0.89f, 3.13f }).value_or(0.0f) > 1.0f, "a slide goes past the lock");
	check(!Lock::Share(colt, { 0.0f, 0.0f, 0.0f }), "an added movement isn't a slide");
	check(!Lock::Share(colt, { 0.0f, 8.0f, 3.13f }), "nor is something in front of it");

	check(!Lock::Shows(glock, "wpnreload", 0.05f) && Lock::Shows(glock, "wpnreload", 0.2f), "a reload shows the slide back after a moment");
	check(!Lock::Shows(gun, "wpnidleready", 1.0f), "other animations don't show it");

	const std::string line = "Base.esp|1|0 0 0|0 5 0|0|Example";
	auto filtered = Lock::ParseLine(line + "|mag|A.esp|FAE|mag|B.esl|002|with|A.esp|FAD|with|A.esp|18D8");
	const auto has = [](std::uint32_t mag, std::uint32_t grip) {
		return [=](std::uint32_t id) { return id == mag || id == grip; };
	};
	check(Lock::Matches(glock, has(0, 0)), "legacy line needs no attachments");
	const auto single = Lock::ParseLine(line + "|mag|A.esp|FAE");
	check(single && Lock::Matches(*single, has(0xFAE, 0)) && !Lock::Matches(*single, has(1, 0)), "magazine alone");
	check(filtered.has_value(), "attachment groups parse");
	if (filtered) {
		check(filtered->magazines[1].plugin == "B.esl", "each magazine keeps its owner");
		check(Lock::Matches(*filtered, has(0xFAE, 0xFAD)) && Lock::Matches(*filtered, has(2, 0x18D8)), "either option in each group");
		check(!Lock::Matches(*filtered, has(0xFA1, 0xFAD)) && !Lock::Matches(*filtered, has(0xFAE, 0xFAC)), "both groups required");
		check(!Lock::Matches(*filtered, has(0xFAE, 0)), "no grip");
		check(Lock::Shows(*filtered, "wpnreload.hkx", 0.2f) && !Lock::Shows(*filtered, "wpnidle", 0.3f), "handoff before pull and hold after interruption");
		filtered->magazines[0].id = 0;
		check(!Lock::Matches(*filtered, has(0, 0xFAD)), "missing plugin cannot widen the match");
	}
	for (const auto bad : { "|mag||FAE", "|mag|A.esp|0", "|mag|A.esp|FAEx", "|mag|A.esp|1000000", "|with|A.esp|1", "|mag|A.esp|1|with" }) {
		check(!Lock::ParseLine(line + bad), "malformed filter rejected");
	}

	const auto hammer = Lock::ParseLine("A.esp|01|hammer|WeaponExtra1|-30|0.35|Test");
	check(hammer && hammer->hammer && hammer->parts.empty(), "independent rotating part");
	if (hammer && hammer->hammer) {
		check(hammer->hammer->bone == 1 && near(hammer->hammer->forward[0], -0.258819f) &&
			near(hammer->hammer->forward[3], 0.965926f), "local X degrees to quaternion");
		check(Lock::HoldHammer(*hammer, true, "wpnfiresinglesighted", 0.0f), "empty sighted shot");
		check(Lock::HoldHammer(*hammer, true, "wpnreload", 0.34f), "hold through reload entry");
		check(!Lock::HoldHammer(*hammer, true, "wpnreload", 0.35f), "let the reload cock it");
		check(Lock::HoldHammer(*hammer, true, "wpnidle", 3.0f), "still empty after interruption");
		check(!Lock::HoldHammer(*hammer, false, "wpnidle", 0.0f), "loaded pose belongs to the clip");
	}
	check(!Lock::HoldHammer(glock, true, "wpnidle", 0.0f), "legacy slide has no hammer");
	for (const auto bad : { "Missing|0|0.2", "WeaponExtra1|nan|0.2", "WeaponExtra1|181|0.2", "WeaponExtra1|0|0.01", "WeaponExtra1|0|nan" }) {
		check(!Lock::ParseLine(std::string{ "A.esp|01|hammer|" } + bad + "|Test"), "invalid hammer rejected");
	}

	const auto frame = Lock::ParseLine("A.esp|1|hammer|WeaponBolt|0|0.2|Test|with|A.esp|123");
	check(frame && Lock::Matches(*frame, has(0, 0x123)) && !Lock::Matches(*frame, has(0, 0x456)), "hammer on one frame only");
	check(!Lock::ParseLine("A.esp|1|hammer|WeaponBolt|0|0.2|Test|hide|Bullet"), "no hidden rounds on hammer rules");
	const std::string pivot = "A.esp|1|hammer|WeaponExtra3|-67.2|0.18|Test|position|0 -4.11 6.898";
	const auto offset = Lock::ParseLine(pivot);
	check(offset && offset->hammer && offset->hammer->bone == 3 && offset->hammer->position &&
		near(offset->hammer->position->z, 6.898f), "offset pivot");
	check(!Lock::ParseLine(pivot + "|position|0 0 0"), "ambiguous position");
	check(!Lock::ParseLine(pivot.substr(0, pivot.rfind('|')) + "|nan 0 0"), "nonfinite position");

	constexpr float FRAME{ 1.0f / 60.0f };
	{
		Lock::Hold hold;
		check(hold.Update(1, false, 0.0f, FRAME) == 0.0f, "loaded");
		check(hold.Update(1, false, 1.0f, FRAME) == 0.0f, "a shot with rounds left");
		check(hold.Update(1, true, 0.0f, FRAME) == 0.0f, "the last shot starts");
		check(hold.Update(1, true, 0.4f, FRAME) == 0.0f, "the slide is on its way");
		check(hold.Update(1, true, 1.0f, FRAME) > 0.5f, "it's caught");
		hold.Update(1, true, 0.7f, FRAME);
		check(hold.Update(1, true, 0.0f, FRAME) == 1.0f, "it stays although the animation closes it");
		check(hold.Update(1, false, 0.0f, FRAME) == 0.0f, "loaded again");
		check(hold.Update(1, true, 0.0f, FRAME) == 0.0f, "the next last shot starts anew");
	}
	{
		Lock::Hold hold;
		check(hold.Update(1, true, 0.0f, FRAME) == 1.0f, "an empty gun taken in hand is locked at once");
		check(hold.Update(2, false, 0.0f, FRAME) == 0.0f, "another gun, loaded");
		check(hold.Update(0, true, 0.0f, FRAME) == 0.0f, "a gun that isn't in the list");
	}
	{
		Lock::Hold hold;
		hold.Update(1, false, 0.0f, FRAME);
		float share = 0.0f;
		for (int i = 0; i < 12; ++i) {
			share = hold.Update(1, true, 0.0f, FRAME);
		}
		check(share == 1.0f, "a shot that hardly moves the slide locks it too");
	}
	if (failures == 0) {
		std::puts("all passed");
	}
	return failures;
}
