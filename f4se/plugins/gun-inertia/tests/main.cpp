#include "Body.h"
#include "Crawl.h"
#include "Hip.h"

#include <array>
#include <cstdio>
#include <sstream>

namespace
{
	int failures = 0;

	void Check(bool a_ok, const char* a_what)
	{
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	}

	bool Near(float a_left, float a_right, float a_by = 1e-3f) { return std::abs(a_left - a_right) <= a_by; }
	bool Near(const Body::Vec& a_left, const Body::Vec& a_right, float a_by = 1e-3f) { return (a_left - a_right).Length() <= a_by; }

	Motion::Input Still(float a_seconds)
	{
		Motion::Input input;
		input.seconds = a_seconds;
		input.ready = true;
		input.gunWeight = 8.0f;
		return input;
	}

	Motion::Offset Run(Motion::Gun& a_gun, const Motion::Settings& a_settings, Motion::Input a_input, float a_for, int a_fps)
	{
		a_input.seconds = 1.0f / static_cast<float>(a_fps);
		Motion::Offset offset;
		for (int i = 0; i < static_cast<int>(a_for * static_cast<float>(a_fps) + 0.5f); ++i) {
			offset = a_gun.Update(a_settings, a_input);
		}
		return offset;
	}

	Motion::Gun Rested(const Motion::Settings& a_settings)
	{
		Motion::Gun gun;
		Run(gun, a_settings, Still(0.0f), 5.0f, 60);  // over the kick of the draw
		return gun;
	}
}

int main()
{
	const Motion::Settings usual;

	{
		auto gun = Rested(usual);
		Check(Run(gun, usual, Still(0.0f), 0.1f, 60).AtRest(), "a gun nobody moves is exactly at rest");

		auto turn = Still(0.0f);
		turn.turnRight = 120.0f;
		turn.turnDown = 60.0f;
		const auto lag = Run(gun, usual, turn, 0.5f, 60);
		Check(lag.turnZ > 0.5f && lag.turnX > 0.2f, "turning right and down leaves the muzzle to the left and up");
		Check(Run(gun, usual, Still(0.0f), 3.0f, 60).AtRest(), "it comes back to rest exactly");
	}

	for (const float seconds : { 0.1f, 0.3f, 1.0f }) {
		auto slow = Rested(usual);
		auto fast = Rested(usual);
		auto move = Still(0.0f);
		move.turnRight = 90.0f;
		move.right = 300.0f;
		move.forward = 300.0f;
		const auto a = Run(slow, usual, move, seconds, 30);
		const auto b = Run(fast, usual, move, seconds, 240);
		Check(Near(a.turnZ, b.turnZ) && Near(a.moveX, b.moveX) && Near(a.turnY, b.turnY), "the same motion at 30 and 240 frames a second");
		Check(Near(a.moveY, b.moveY, 0.05f), "about the same push at 30 and 240 frames a second");
	}

	{
		auto wild = Still(0.0f);
		wild.turnRight = 1e6f;
		wild.turnDown = -1e6f;
		wild.right = wild.forward = 1e6f;
		wild.up = -1e6f;
		wild.inAir = true;
		wild.gunWeight = 1e6f;
		Motion::Settings most;
		most.turning = most.moving = most.jumping = 3.0f;
		most.bounce = 1.0f;
		auto gun = Rested(most);
		bool inside = true;
		for (int i = 0; i < 600; ++i) {
			wild.turnRight = i % 40 < 20 ? 1e6f : -1e6f;
			const auto o = Run(gun, most, wild, 1.0f / 60.0f, 60);
			for (const float turn : { o.turnX, o.turnY, o.turnZ }) {
				inside = inside && std::abs(turn) <= Motion::Gun::MOST_TURN * 1.31f;
			}
			for (const float way : { o.moveX, o.moveY, o.moveZ }) {
				inside = inside && std::abs(way) <= Motion::Gun::MOST_MOVE * 1.31f;
			}
		}
		Check(inside, "nothing moves it further than the limits");
	}

	{
		auto hip = Rested(usual);
		auto eye = Rested(usual);
		auto turn = Still(0.0f);
		turn.turnRight = 60.0f;
		const auto a = Run(hip, usual, turn, 1.0f, 60);
		turn.aiming = true;
		const auto b = Run(eye, usual, turn, 1.0f, 60);
		Check(Near(b.turnZ, a.turnZ * usual.aimed, 0.01f) && Near(b.aimed, 1.0f), "aiming leaves the set part of it");
	}

	{
		auto pistol = Rested(usual);
		auto heavy = Rested(usual);
		auto turn = Still(0.0f);
		turn.turnRight = 60.0f;
		turn.gunWeight = 2.0f;
		const auto a = Run(pistol, usual, turn, 2.0f, 60);
		turn.gunWeight = 25.0f;
		const auto b = Run(heavy, usual, turn, 2.0f, 60);
		Check(b.turnZ > a.turnZ * 1.2f, "a heavy gun lags more than a pistol");
		Check(Motion::Gun::Heavy(2.0f, 0.0f) == Motion::Gun::Heavy(25.0f, 0.0f), "unless weight is set not to matter");
	}

	{
		auto gun = Rested(usual);
		auto air = Still(0.0f);
		air.inAir = true;
		air.up = 300.0f;
		Check(Run(gun, usual, air, 0.2f, 60).moveZ < -0.1f, "the gun sinks on the way up");
		air.up = -400.0f;
		Check(Run(gun, usual, air, 0.4f, 60).moveZ > 0.1f, "and rises on the way down");
		Check(Run(gun, usual, Still(0.0f), 0.15f, 60).moveZ < -0.1f, "a landing pushes it down");
		auto stairs = Still(0.0f);
		stairs.up = 200.0f;
		Run(gun, usual, Still(0.0f), 3.0f, 60);
		Check(Run(gun, usual, stairs, 0.5f, 60).AtRest(), "stairs do nothing");
	}

	{
		auto gun = Rested(usual);
		auto run = Still(0.0f);
		run.forward = 500.0f;
		Check(Run(gun, usual, run, 0.2f, 60).moveY < -0.1f, "a sprint leaves the gun behind at first");
		Check(Near(Run(gun, usual, run, 4.0f, 60).moveY, 0.0f, 0.01f), "but not for long");
		Check(Run(gun, usual, Still(0.0f), 0.2f, 60).moveY > 0.1f, "and it goes on as the player stops");
	}

	{
		auto gun = Rested(usual);
		auto turn = Still(0.0f);
		turn.turnRight = 120.0f;
		Run(gun, usual, turn, 0.5f, 60);
		Check(gun.Update(usual, Still(5.0f)).AtRest(), "a break starts it anew");
		Motion::Settings off;
		off.enabled = false;
		Check(Run(gun, off, turn, 0.5f, 60).AtRest(), "switched off, nothing moves");
		turn.ready = false;
		Run(gun, usual, turn, 3.0f, 60);
		Check(Run(gun, usual, turn, 0.1f, 60).AtRest(), "a gun that is put away isn't moved");
	}

	{
		std::istringstream file{ "# comment\r\n\r\nGun.esp|1|0 0 -1|0 0 0|a gun\r\nGun.esp|86D|0.3 0 -2.5|0 0 0.5|a scope\nGone.esp|1|0 0 9|0 0 0|not loaded\n"
								 "Gun.esp|zz|0 0 1|0 0 0|\nGun.esp|2|0 1|0 0 0|\nGun.esp|3|0 0 100|0 0 0|\nGun.esp|4|0 0 1 1|0 0 0|\nGun.esp|5\n" };
		Hip::Table         table;
		const auto         broken = table.Load(file, [](std::string_view a_plugin, std::uint32_t a_id) { return a_plugin == "Gun.esp" ? 0x05000000u + a_id : 0u; });
		Check(broken == 5 && table.Size() == 2, "broken lines are counted, and those of plugins that aren't loaded are skipped");
		const std::array<std::uint32_t, 2> parts{ 0x0500086D, 0x05000999 };
		const auto                         place = table.Find(0x05000001, parts);
		Check(Near(place.moveX, 0.3f) && Near(place.moveZ, -3.5f) && Near(place.turnZ, 0.5f), "a gun's line and its part's line add up");
		Check(table.Find(0x05000002, {}).AtRest(), "other guns stay where they are");

		Hip::Hold hip;
		const auto run = [&](bool a_aiming, float a_for) {
			Motion::Offset offset;
			for (float time = 0.0f; time < a_for; time += 0.01f) {
				offset = hip.Update(place, a_aiming, 0.01f);
			}
			return offset;
		};
		Check(Near(run(false, 0.1f).moveZ, -3.5f), "at the hip the whole of it counts");
		const auto aimed = run(true, 1.0f);
		Check(aimed.AtRest() && aimed.aimed == 1.0f, "aimed, nothing of it is left");
		Check(Near(run(false, 1.0f).moveZ, -3.5f), "and it comes back");
	}

	// root, camera, spine, chest, hand
	const std::array<std::int16_t, 5> parents{ -1, 0, 0, 2, 3 };
	const auto                        pose = [&](float a_bend) {
        std::array<Body::Bone, 5> bones{};
        bones[1].place = { 0.0f, 0.0f, 120.0f };
        bones[2].place = { 0.0f, 0.0f, 90.0f };
        bones[2].turn = Body::Quat::Degrees({ 0.0f, -90.0f, 10.0f });
        bones[3].place = { 10.0f, 0.0f, 1.0f };
        bones[3].turn = Body::Quat::Degrees({ a_bend, 5.0f, 0.0f });
        bones[4].place = { 12.0f, 20.0f, 3.0f };
        return bones;
	};
	const Body::Vec eye{ 0.0f, 0.0f, 120.0f };
	const Body::Vec sight{ 1.0f, -6.0f, 2.0f };
	{
		auto       bones = pose(20.0f);
		const auto hand = Body::Find(bones, parents, 4);
		Body::Shift(bones, parents, 3, eye, sight, {});
		Check(Near(Body::Find(bones, parents, 4).place, hand.place, 1e-3f), "no offset changes nothing");

		Motion::Offset aimed{ 2.0f, 0.0f, 3.0f, 0.5f, 0.0f, 0.0f, 1.0f };
		Body::Shift(bones, parents, 3, eye, sight, aimed);
		const auto from = eye + sight;
		const auto wanted = from + Body::Quat::Degrees({ 2.0f, 0.0f, 3.0f }) * (hand.place - from) + Body::Vec{ 0.5f, 0.0f, 0.0f };
		Check(Near(Body::Find(bones, parents, 4).place, wanted, 1e-2f), "aimed, the hands turn around the place the player looks from");
		Check(Near(Body::Find(bones, parents, 1).place, eye), "the camera stays");
	}
	{
		// Which way the numbers point.
		const Body::Vec ahead{ 0.0f, 10.0f, 0.0f };
		Check((Body::Quat::Degrees({ 5.0f, 0.0f, 0.0f }) * ahead).z > 0.0f, "+x raises the muzzle");
		Check((Body::Quat::Degrees({ 0.0f, 0.0f, 5.0f }) * ahead).x < 0.0f, "+z points it left");
		Check((Body::Quat::Degrees({ 0.0f, 5.0f, 0.0f }) * Body::Vec{ 0.0f, 0.0f, 1.0f }).x > 0.0f, "+y tips it right");
	}
	{
		// Two animations halfway into each other: moved before the blend is the same as after it.
		const Motion::Offset offset{ 3.0f, 2.0f, 5.0f, 1.0f, -1.0f, 0.5f, 0.4f };
		const auto           blend = [](const auto& a_left, const auto& a_right) {
            auto        out = a_left;
            auto&       q = out[3].turn;
            const auto& r = a_right[3].turn;
            q = { q.x + r.x, q.y + r.y, q.z + r.z, q.w + r.w };
            const float size = std::sqrt(q.x * q.x + q.y * q.y + q.z * q.z + q.w * q.w);
            q = { q.x / size, q.y / size, q.z / size, q.w / size };
            out[3].place = (a_left[3].place + a_right[3].place) * 0.5f;
            return out;
		};
		auto left = pose(0.0f);
		auto right = pose(40.0f);
		auto after = blend(left, right);
		Body::Shift(after, parents, 3, eye, sight, offset);
		Body::Shift(left, parents, 3, eye, sight, offset);
		Body::Shift(right, parents, 3, eye, sight, offset);
		const auto before = blend(left, right);
		Check(Near(Body::Find(before, parents, 4).place, Body::Find(after, parents, 4).place, 1e-2f), "blended animations move alike");
	}

	// Crawling.
	{
		Crawl::Cycle cycle;
		Crawl::Input low{ 1.0f / 60.0f, 28.0f, true, false };
		Check(cycle.Update(1.0f, 1.0f, { 1.0f / 60.0f, 28.0f, false, false }).weight == 0.0f, "no crawl while not prone");
		float near = 100.0f;
		float far = 0.0f;
		for (int i = 0; i < 240; ++i) {
			const auto pose = cycle.Update(1.0f, 1.0f, low);
			near = std::min(near, pose.right.y);
			far = std::max(far, pose.right.y);
			Check(std::abs(pose.view.x) <= 2.5f && std::abs(pose.roll) <= 3.0f, "the view moves a little");
			Check(std::abs((pose.right.y - 26.0f) / 7.0f + (pose.left.y - 26.0f) / 9.0f) < 1e-3f, "the arms move in turn");
		}
		Check(far > 32.0f && near < 20.0f, "the right hand goes out and comes back");
		low.busy = true;
		Crawl::Pose pose;
		for (int i = 0; i < 60; ++i) {
			pose = cycle.Update(1.0f, 1.0f, low);
		}
		Check(pose.weight == 0.0f, "aiming gives gun and hands back");
		Check(cycle.Update(0.0f, 1.0f, { 1.0f / 60.0f, 28.0f, true, false }).weight == 0.0f, "0 switches the crawl off");
	}

	// Placing an arm: chest, upper arm, forearm, hand.
	{
		const std::array<std::int16_t, 4> parents{ -1, 0, 1, 2 };
		std::array<Body::Bone, 4>         pose{};
		pose[1].place = { -6.0f, 0.0f, 0.0f };
		pose[2].place = { 0.0f, 14.0f, -2.0f };
		pose[3].place = { 0.0f, 13.0f, 3.0f };
		const Body::Vec target{ -14.0f, 22.0f, -12.0f };
		const Body::Vec way{ 0.7071f, 0.7071f, 0.0f };
		const auto      turn = Body::Quat::Degrees({ 0.0f, -90.0f, 0.0f });
		const float     length = pose[3].place.Length();
		auto            bent = pose;
		Body::Arm(bent, parents, 1, 2, 3, target, way, turn, 1.0f);
		Check(Near(Body::Find(bent, parents, 3).place, target, 1e-2f), "the wrist gets to its place");
		Check(Near(Body::Find(bent, parents, 2).place, target - way * length, 1e-2f), "the forearm comes along its line");
		Check(Near(Body::Find(bent, parents, 3).turn * Body::Vec{ 1.0f, 0.0f, 0.0f }, turn * Body::Vec{ 1.0f, 0.0f, 0.0f }, 1e-2f), "the hand is turned as asked");
		auto same = pose;
		Body::Arm(same, parents, 1, 2, 3, target, way, turn, 0.0f);
		Check(Near(Body::Find(same, parents, 3).place, Body::Find(pose, parents, 3).place, 1e-2f), "no part, no change");
	}

	// A left hand pointing forward with the palm to the right, so that it has to be turned too.
	{
		std::array<std::int16_t, 16> parents{};
		std::array<Body::Bone, 16>   pose{};
		parents[0] = -1;
		Body::Fingers fingers{};
		for (int finger = 0; finger < 5; ++finger) {
			for (int joint = 0; joint < 3; ++joint) {
				const int bone = 1 + finger * 3 + joint;
				fingers[finger][joint] = bone;
				parents[bone] = static_cast<std::int16_t>(joint == 0 ? 0 : bone - 1);
				pose[bone].place = joint == 0 ? Body::Vec{ 0.0f, finger == 0 ? 1.0f : 4.0f, 2.0f - finger } : Body::Vec{ 0.0f, 1.5f, 0.0f };
			}
		}
		pose[0].turn = Body::PalmDown(pose, parents, 0, fingers, { 0.0f, 1.0f, 0.0f });
		Body::LeftFist(pose, parents, 0, fingers, 1.0f);
		const auto at = [&](int a_bone) { return Body::Find(pose, parents, a_bone).place; };
		Check(Near(at(fingers[2][0]).z, at(fingers[4][0]).z, 0.1f), "the knuckles lie flat");
		Check(at(fingers[1][0]).x > at(fingers[4][0]).x, "the left thumb side is inward");
		Check(at(fingers[2][2]).z < at(fingers[2][0]).z - 0.5f, "the fingers close downward");
		Check(at(fingers[2][2]).y < at(fingers[2][1]).y, "the finger tips curl back");
	}

	if (failures == 0) {
		std::puts("all passed");
	}
	return failures == 0 ? 0 : 1;
}
