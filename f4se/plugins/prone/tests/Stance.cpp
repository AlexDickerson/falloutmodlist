#include "Stance.h"
#include <cstdlib>
using namespace Stance;
void check(bool x)
{
	if (!x)
		std::abort();
}
int main()
{
	Constraints c{true, true, true};
	check(c.Allowed());
	for (auto flag :
	     {&Constraints::first, &Constraints::protectedView, &Constraints::grounded, &Constraints::swimming, &Constraints::armor,
	      &Constraints::furniture, &Constraints::scene, &Constraints::dead, &Constraints::blockedMenu})
	{
		auto bad = c;
		bad.*flag = !(bad.*flag);
		check(!bad.Allowed());
	}
	const auto stock = [](float bottom, float top, float radius = .2572f, float side = .3072f) {
		return StockBounds(radius, bottom, top, -side, side, -side, side);
	};
	check(stock(-.9644f, .9644f));
	check(stock(-.9644f, 1.0106f));
	check(stock(-.9875f, .9875f));
	check(!stock(-.9644f, 1.05f));
	check(!stock(-.95f, 1.00f));
	check(!stock(-.9644f, .9644f, .28f));
	check(!stock(-.9644f, .9644f, .2572f, .28f));
	check(FootKey(-.9875f) == 988 && FootKey(-.9644f) == 965);
	State steps;
	check(!steps.Supported(false, .01f));
	steps.Enter(true);
	check(steps.Supported(false, .29f));
	check(steps.Supported(true, .01f) && steps.airborne == 0);
	check(steps.Supported(false, .1f));
	check(steps.Supported(false, .1f));
	check(!steps.Supported(false, .1f));
	check(steps.Supported(true, 0));
	Constraints wet{true, true, steps.Supported(false, .01f), true};
	check(!wet.Allowed());
	check(BodyHeight(false, 1.f / 70) == .32f);
	check(std::abs(BodyHeight(true, 1.f / 70) - .5f) < .0001f);
	for (bool crouched : {false, true})
	{
		for (auto exit : {Action::toggle, Action::jump, Action::crouch})
		{
			State s;
			check(!s.Locked());
			s.Enter(crouched);
			check(s.Locked() && s.Low());
			for (int i = 0; i < 6; ++i)
				s.Advance(.1f, Action::none, false, false);
			check(s.phase == Phase::prone && s.Ease() == 1);
			s.Advance(.1f, exit, false, false);
			check(s.phase == Phase::prone);
			s.Advance(.1f, exit, true, false);
			check(s.phase == Phase::rising && s.Locked());
			s.Advance(.1f, Action::none, false, false);
			check(s.phase == Phase::prone);
			s.Advance(.1f, exit, true, false);
			for (int i = 0; i < 6; ++i)
				s.Advance(.1f, Action::none, true, false);
			check(!s.Low() && s.Locked() && s.Ease() == 0);
			check(s.stayDown == (exit == Action::toggle ? crouched : exit == Action::crouch));
		}
	}
	// A blocked request during entry must not queue an exit for the next clear frame.
	State blocked;
	blocked.Enter(false);
	blocked.Advance(.05f, Action::jump, false, false);
	check(blocked.Low() && blocked.Ease() > 0 && blocked.Ease() < 1);
	for (int i = 0; i < 6; ++i)
		blocked.Advance(.1f, Action::none, true, false);
	check(blocked.phase == Phase::prone);
	blocked.Advance(.05f, Action::crouch, true, false);
	blocked.Advance(.1f, Action::none, true, true);
	check(blocked.Locked() && blocked.amount == 0);
	blocked.Advance(.1f, Action::toggle, true, false);
	check(blocked.phase == Phase::restoring);
	check(Blend(1, .85f, 0) == 1 && Blend(1, .9f, 1) == .9f);

	State forced;
	forced.Enter(false);
	forced.Advance(.1f, Action::none, false, true);
	check(forced.phase == Phase::prone && forced.Locked() && forced.Ease() == 1);
	forced.Advance(.1f, Action::none, true, true);
	check(forced.Locked() && !forced.Low());
	Recovery wait;
	for (int i = 0; i < 4; ++i)
		check(!wait.Done(.1f, false, false));
	check(wait.Done(.1f, false, false));
	wait = {};
	for (int i = 0; i < 119; ++i)
		check(!wait.Done(0, false, false));
	check(!wait.Done(0, false, true));
	check(wait.Done(0, false, false));
	wait = {};
	check(!wait.Done(.01f, true, false));
	check(wait.Done(.01f, true, false));

	for (float angle : {0.f, 1.57f, -1.57f, 3.14f})
	{
		auto head = BodyOffset(.5f, .7f, 1.7f, angle, true);
		check(head.x == 0 && head.y == 0);
		auto along = [angle](Offset b) { return b.x * std::sin(angle) + b.y * std::cos(angle); };
		auto torso = BodyOffset(.5f, .8f, .75f, angle, false);
		const auto aim = ChestTarget({1,2}, {1,2}, torso, 1.f / 70);
		check(std::abs(along(aim) + 28.f) < .001f);
		const auto moved = ChestTarget({101,102}, {101.1f,101.8f}, torso, 1.f / 70);
		check(std::abs(moved.x - aim.x - 7) < .001f && std::abs(moved.y - aim.y + 14) < .001f);
		auto foot = BodyOffset(.5f, .8f, .12f, angle, false);
		check(along(torso) < 0 && along(foot) < along(torso));
	}
	check(Key(1) == 'Y' && Key(99) == 0 && Blend(1, .5f, .5f) == .75f);
}
