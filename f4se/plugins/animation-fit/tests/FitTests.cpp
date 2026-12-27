#include "Fit.h"
#include "Rules.h"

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
	const auto near = [](const Fit::Vec& a_left, const Fit::Vec& a_right) { return (a_left - a_right).Length() < 0.01f; };
	const auto same = [](const Fit::Quat& a_left, const Fit::Quat& a_right) {
		return std::abs(a_left.x * a_right.x + a_left.y * a_right.y + a_left.z * a_right.z + a_left.w * a_right.w) > 0.99999f;
	};

	// 0 body, 1 upper arm, 2 forearm, 3 twist bone, 4 hand, 5 gun, 6 magazine, 7 bolt
	const std::array<std::int16_t, 8> parents{ -1, 0, 1, 2, 3, 0, 5, 5 };
	const auto                        turned = Fit::Quat::Around({ 0.0f, 0.0f, 1.0f }, 0.7f);
	std::array<Fit::Bone, 8>          start;
	start[0] = { .place = { 1.0f, 2.0f, 3.0f }, .turn = Fit::Quat::Around({ 0.0f, 1.0f, 0.0f }, 0.3f) };
	start[1] = { .place = { -8.0f, 0.0f, 0.0f }, .turn = Fit::Quat::Around({ 1.0f, 0.0f, 0.0f }, -0.9f) };
	start[2] = { .place = { 0.0f, 12.0f, 0.0f }, .turn = Fit::Quat::Around({ 1.0f, 0.0f, 0.0f }, 1.2f) };
	start[3] = { .place = { 0.0f, 5.0f, 0.0f } };
	start[4] = { .place = { 0.0f, 6.0f, 0.0f }, .turn = turned };
	start[5] = { .place = { 0.0f, 8.0f, -4.0f }, .turn = turned };
	start[6] = { .place = { 0.0f, 9.0f, 0.0f } };
	start[7] = { .place = { 0.0f, 9.0f, 4.0f } };
	const Fit::Arm arm{ 1, 2, 4 };

	{
		auto       pose = start;
		const auto before = Fit::Find(pose, parents, 4);
		const auto elbow = Fit::Find(pose, parents, 2);
		const Fit::Vec move{ 1.0f, -2.0f, 1.5f };
		check(Fit::Reach(pose, parents, arm, move) < 0.01f, "the hand gets there");
		const auto after = Fit::Find(pose, parents, 4);
		check(near(after.place, before.place + move), "the hand moved by that much");
		check(same(after.turn, before.turn), "the hand keeps its direction");
		check((Fit::Find(pose, parents, 2).place - elbow.place).Length() < 4.0f, "the elbow stays on its side");
		check(near(pose[2].place, start[2].place) && near(pose[4].place, start[4].place), "no bone gets longer");
	}
	{
		auto pose = start;
		check(Fit::Reach(pose, parents, arm, { 0.0f, 0.0f, 0.0f }) < 0.01f && same(pose[1].turn, start[1].turn) && same(pose[2].turn, start[2].turn), "no move, no change");
		check(Fit::Reach(pose, parents, arm, { 0.0f, 100.0f, 0.0f }) > 50.0f, "out of reach is reported");
		const auto length = (Fit::Find(pose, parents, 4).place - Fit::Find(pose, parents, 1).place).Length();
		check(length > 22.0f && length < 23.0f, "out of reach stretches the arm");
	}
	{
		// The hand holds the magazine, so both move together.
		auto pose = start;
		const auto gun = Fit::Find(pose, parents, 5);
		const auto hand = Fit::Find(pose, parents, 4);
		pose[6].place = gun.turn.Inverse() * (hand.place - gun.place) + Fit::Vec{ 1.0f, 0.0f, 0.0f };
		const auto place = pose[6].place;
		const std::array holds{ Fit::Hold{ { 5.0f, 0.0f, 0.0f }, 1.0f, 2.0f }, Fit::Hold{ { -1.0f, 0.0f, 0.0f }, 1.0f, 3.0f } };
		const std::array parts{ Fit::Part{ 6, { 0.1f, -0.2f, 1.5f }, {}, holds }, Fit::Part{ 7, { 1.0f, 0.0f, 0.0f }, {}, {} } };
		check(Fit::Apply(pose, parents, 5, arm, parts, {}, {}, { 0.0f, -3.0f, 0.0f }) < 0.01f, "holding: the hand gets there");
		check(near(pose[6].place, place + parts[0].move) && near(pose[7].place, start[7].place + parts[1].move), "the parts moved");
		check(near(Fit::Find(pose, parents, 4).place, hand.place + gun.turn * parts[0].move), "the hand went with the magazine");
	}
	{
		// The hand is far from the magazine.
		auto pose = start;
		pose[6].place = { 0.0f, 0.0f, -60.0f };
		const auto gun = Fit::Find(pose, parents, 5);
		const auto hand = Fit::Find(pose, parents, 4);
		const std::array holds{ Fit::Hold{ { 0.0f, 0.0f, 0.0f }, 4.0f, 8.0f } };
		const std::array parts{ Fit::Part{ 6, { 0.1f, -0.2f, 1.5f }, {}, holds } };
		Fit::Apply(pose, parents, 5, arm, parts, {}, {}, { 0.0f, -1.0f, 0.0f });
		check(near(Fit::Find(pose, parents, 4).place, hand.place + gun.turn * Fit::Vec{ 0.0f, -1.0f, 0.0f }), "the hand uses the arm's own move");
	}
	{
		// A bone in another place on the same part: a point of the part stays where it was, also while the part is turned.
		auto pose = start;
		pose[6].turn = Fit::Quat::Around({ 1.0f, 0.0f, 0.0f }, 1.1f);
		const auto           magazine = Fit::Find(pose, parents, 6);
		const auto           gun = Fit::Find(pose, parents, 5);
		const auto           hand = Fit::Find(pose, parents, 4);
		const Fit::Vec       pivot{ 0.2f, -3.0f, 0.5f };
		const Fit::Vec       grip{ 0.1f, 0.5f, -0.4f };
		const std::array     parts{ Fit::Part{ 6, {}, pivot, {} } };
		check(Fit::Apply(pose, parents, 5, arm, parts, grip, {}, {}) == 0.0f, "nothing for the arm to do");
		check(near(Fit::Find(pose, parents, 6).place, magazine.place + magazine.turn * pivot + gun.turn * grip), "the bone moved in the part's space, and with the gun");
		check(near(Fit::Find(pose, parents, 5).place, gun.place + gun.turn * grip) && near(Fit::Find(pose, parents, 4).place, hand.place), "the gun moved, the hand didn't");
	}
	{
		// The gun turns around its own bone, and its parts with it.
		auto            pose = start;
		const auto      gun = Fit::Find(pose, parents, 5);
		const auto      hand = Fit::Find(pose, parents, 4);
		const Fit::Quat turn = Fit::Quat::Degrees({ 0.0f, 0.0f, 90.0f });
		check(near(turn * Fit::Vec{ 1.0f, 0.0f, 0.0f }, { 0.0f, 1.0f, 0.0f }) && same(Fit::Quat::Degrees({}), {}), "degrees");
		Fit::Apply(pose, parents, 5, arm, {}, {}, turn, {});
		check(near(Fit::Find(pose, parents, 6).place, gun.place + gun.turn * (turn * start[6].place)), "the magazine turned with the gun");
		check(near(Fit::Find(pose, parents, 5).place, gun.place) && near(Fit::Find(pose, parents, 4).place, hand.place), "the gun's bone and the hand stayed");
	}
	check(Fit::Follow(3.0f, 4.0f, 8.0f) == 1.0f && Fit::Follow(9.0f, 4.0f, 8.0f) == 0.0f && std::abs(Fit::Follow(6.0f, 4.0f, 8.0f) - 0.5f) < 1e-5f, "follow");

	{
		std::istringstream       file{ "; a comment\npart WeaponBolt 1 2 3\n[mk18.esp|000F99]\r\nhold 1 2 3 4 5\npart WeaponMagazine 0 -0.2 1.5 ; seated\nhold 1 -2 -11 5 8\npart WeaponBolt 1 2 3\npart WeaponBolt 1 2\nhold 1 2 3 8 5\narm 0 -1 0\npivot WeaponExtra1 4 5 6\ngun 0.1 0.5 -0.4\ngun 1\nturn 0 0 180\nturn 1\nskip WPNReloadReserve\nwhat\n[bad]\nskip X\n[Other Gun.esp|1a]\n" };
		std::vector<std::string> wrong;
		const auto               guns = Rules::Read(file, wrong);
		check(guns.size() == 2 && wrong.size() == 9, "two guns, nine bad lines");
		check(guns.size() == 2 && guns[0].plugin == "mk18.esp" && guns[0].id == 0xF99 && guns[1].plugin == "Other Gun.esp" && guns[1].id == 0x1A, "names and numbers");
		check(!guns.empty() && guns[0].parts.size() == 3 && guns[0].parts[2].pivot.z == 6.0f && guns[0].parts[2].move.z == 0.0f && guns[0].grip.y == 0.5f && guns[0].turn.z > 0.999f && guns[0].parts[0].holds.size() == 1 && guns[0].parts[0].holds[0].beyond == 8.0f && guns[0].parts[1].holds.empty() && guns[0].arm.y == -1.0f, "parts and arm");
		check(!guns.empty() && Rules::Skips(guns[0], "Animations\\44Pistol\\WPNReloadReserve.hkt") && !Rules::Skips(guns[0], "Animations\\44Pistol\\WPNReload.hkt"), "skip");
	}

	std::printf(failures ? "%d failed\n" : "all passed\n", failures);
	return failures ? 1 : 0;
}
