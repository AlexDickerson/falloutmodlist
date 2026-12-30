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
	check(forced.Locked() && !forced.Low());
	check(Key(1) == 'Y' && Key(99) == 0 && Blend(1, .5f, .5f) == .75f);
}
