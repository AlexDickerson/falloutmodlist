#include "Rules.h"

#include <cstdio>

using namespace Rules;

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

	constexpr ID STIMPAK{ 0x23736 }, PSYCHO{ 7 }, RIFLE{ 1 }, OTHER{ 2 }, PISTOL{ 3 };
	constexpr Layout HARNESS{ 4, 2, 1, 1, 2 };

	void FirstGun()
	{
		Check(!CarriedGun(0, false, false), "no inventory and no slots cannot grant a rig");
		Check(!CarriedGun(1, false, false), "a melee primary is not a gun");
		Check(!CarriedGun(1, false, true), "grenades and mines do not qualify");
		Check(!CarriedGun(0, true, false), "an empty gun stack does not qualify");
		Check(CarriedGun(1, true, false), "a carried gun qualifies even without a slot");
	}

	void Migrations()
	{
		const Layout small{ 2, 2, 0, 1, 2 }, big{ 6, 2, 3, 2, 2 };
		auto setup = DefaultSetup(HARNESS);
		Check(!Fit(small, setup, HARNESS) && !Added(small, setup) && !Remove(small, setup, Pouch::kMagazine, 2), "shrinking creates no removable magazines");
		Add(small, setup, Pouch::kMagazine);
		setup.magazines.back() = 3;
		Check(!Fit(big, setup, small) && Added(big, setup) == 1 && setup.magazines[6].use == 3, "paid magazine follows a growing base");
		Add(big, setup, Pouch::kAid);
		setup.aid.back() = PSYCHO;
		auto copy = setup;
		Check(!Fit(big, copy, big) && copy == setup, "unchanged setup keeps paid assignments");
		const auto refund = Fit(small, setup, big);
		Check(refund == 1 && Added(small, setup) == 1 && Remove(small, setup, Pouch::kMagazine, 2) && !Added(small, setup), "one refund and one removal recover two payments");
		Check(!Fit(small, setup, small), "no repeat refund");
		auto old = DefaultSetup(HARNESS);
		Add(HARNESS, old, Pouch::kAid);
		Check(!Fit(big, old, LegacyBase(big, old, 0x800)) && Added(big, old) == 1, "legacy shipped rig keeps its paid aid pouch");
	}

	void Records()
	{
		const auto load = [](unsigned a_version, const std::vector<ID>& a_data, unsigned a_missing = 0) {
			std::size_t next = 0;
			return ReadRecord(a_version, static_cast<ID>(a_data.size() * sizeof(ID)) + a_missing,
				[&](ID& a_value) {
					if (next == a_data.size()) {
						return false;
					}
					a_value = a_data[next++];
					return true;
				},
				[](ID a_id) { return a_id + 10; },
				[](ID a_id) {
					struct Rig { Layout layout; ID original; };
					static constexpr Rig rig{ HARNESS, 0x800 };
					return a_id == 99 ? nullptr : &rig;
				});
		};
		// Two paid magazines on a smaller base. Only one still fits.
		std::vector<ID> current{ 1, 1, 5, 0, 0, 4, 1, 1, 3, 2, 0, 2, 0, 0, 0, 0, 2, 5 };
		const auto migrated = load(3, current);
		Check(migrated && migrated->returns == 3 && migrated->setups.at(15).magazines == std::vector<MagazinePouch>{ 1, 1, 0, 0, 3 }, "resize and preserve pending returns");
		Check(migrated && migrated->worn == 15, "restore a remapped worn rig");
		auto loads = current;
		loads.insert(loads.begin() + 10, { 0, 40, 41, 0 });
		const auto four = load(4, loads);
		Check(four && four->setups.at(15).magazines == std::vector<MagazinePouch>{ 1, { 1, 50 }, 0, 0, { 3, 51 } }, "version four has the ammo of each pouch");
		current.back() = 89;
		const auto missing = load(3, current);
		Check(missing && !missing->worn, "a missing layout leaves pockets");
		current.pop_back();
		Check(!load(3, current), "missing worn word drops the whole record");
		current.push_back(0);
		current[11] = 5;
		Check(!load(3, current), "built-in count cannot exceed saved list");
		Check(!load(2, { 1, 1, 5, 1000, 0, 0, 0, 0, 0, 0 }), "reject impossible paid count");
		const auto old = load(1, { 1, 1, 5, 0, 1, 2, 0, 1, 0 });
		Check(old && old->setups.contains(15) && old->fight.GrenadesLeft() == POCKET_GRENADES, "version one without grenades");
		std::vector<ID> data{ 1, 2, 5, 0, 0, 0, 0, 6, 0, 0, 0, 0, 1, 1, 7, 2, 3, 1 };
		const auto saved = load(2, data);
		Check(saved && !saved->worn && saved->given && saved->setups.size() == 2 && saved->fight.Left(17) == 2, "complete version two");
		const auto length = static_cast<unsigned>(data.size() * sizeof(ID));
		while (!data.empty()) {
			data.pop_back();
			Check(!load(2, data) && !load(2, data, length - static_cast<unsigned>(data.size() * sizeof(ID))), "no partial rig state");
		}
		Check(!load(2, { 1, 0xffffffff, 0, 0, 0 }), "impossible setup count");
	}

	void Setups()
	{
		auto setup = DefaultSetup(HARNESS);
		Check(setup.magazines == std::vector<MagazinePouch>{ 1, 1, 2, 3 }, "a new harness spreads its pouches");
		Check(DefaultSetup({ 1, 0, 0, 0 }).magazines == std::vector<MagazinePouch>{ 1 }, "one pouch goes to the first primary");
		Check(DefaultSetup({ 8, 0, 0, 0 }).magazines == std::vector<MagazinePouch>{ 1, 1, 1, 1, 2, 2, 3, 3 }, "eight pouches");
		Check(setup.aid.size() == 1 && Added(HARNESS, setup) == 0, "nothing added yet");

		Check(!Remove(HARNESS, setup, Pouch::kMagazine, 0) && !Remove(HARNESS, setup, Pouch::kAid, 0) && !Remove(HARNESS, setup, Pouch::kStimpak, 0), "the rig's own pouches stay");
		Check(Add(HARNESS, setup, Pouch::kAid) && setup.aid.size() == 2 && Added(HARNESS, setup) == 1, "one pouch added");
		Check(!Add(HARNESS, setup, Pouch::kMagazine), "no room for a second");
		Check(!Remove(HARNESS, setup, Pouch::kAid, 2) && Remove(HARNESS, setup, Pouch::kAid, 1) && Added(HARNESS, setup) == 0, "and off again");
		Check(Add(HARNESS, setup, Pouch::kStimpak) && Reach(&HARNESS, &setup, STIMPAK)[STIMPAK] == 4, "a Stimpak pouch holds two");
		Check(Remove(HARNESS, setup, Pouch::kStimpak, 0) && !Remove(HARNESS, setup, Pouch::kGrenade, 0) && Grenades(&HARNESS, &setup) == 2, "two grenades");
		Check(Add(HARNESS, setup, Pouch::kGrenade) && Grenades(&HARNESS, &setup) == 3 && Added(HARNESS, setup) == 1, "an added pouch holds one more");
		Check(Grenades(nullptr, nullptr) == 1, "no rig, one grenade");

		Setup old{ { 1, 9 }, {}, 0 };
		Fit(HARNESS, old, LegacyBase(HARNESS, old, 0));
		Check(old.magazines == std::vector<MagazinePouch>{ 1, 0, 0, 0 } && old.aid.size() == 1, "an old setup grows to the layout");
	}

	void Counts()
	{
		const std::array<ID, GUN_SLOTS> guns{ RIFLE, OTHER, PISTOL };
		const auto                      setup = DefaultSetup(HARNESS);
		Check(Magazines(&setup, guns, RIFLE, 30) == 2, "two pouches, two magazines");
		Check(Magazines(&setup, guns, RIFLE, 100) == 1, "a drum takes both");
		Check(Magazines(&setup, guns, OTHER, 100) == 1, "one pouch is too small for a drum, so it is in a pocket");
		Check(Magazines(&setup, guns, PISTOL, 12) == 2, "two pistol magazines in a pouch");
		Check(Magazines(&setup, guns, 99, 30) == 1, "a gun without a slot gets a pocket");
		Check(Magazines(nullptr, guns, RIFLE, 30) == 1, "no rig, one magazine");
		Check(Magazines(&setup, { RIFLE, RIFLE, 0 }, RIFLE, 30) == 3, "the same gun twice");
		Check(Magazines(&setup, { 0, 0, 0 }, 0, 30) == 1, "empty slots match nothing");

		constexpr ID AP{ 40 };
		auto         mixed = DefaultSetup({ 8, 0, 0, 0 });
		Check(Assign(mixed, 1, 1, AP, 3.0f) && Loads(&mixed, guns, RIFLE, 30) == std::vector<ID>{ 0, NOT_READY, 0, 0 }, "a changed magazine isn't there yet");
		Check(Assign(mixed, 6, 3, AP, 3.0f) && mixed.magazines[6].packing == 6.0f, "a sidearm pouch has two to fill");
		Check(!Pack(mixed, 3.0f) && Loads(&mixed, guns, RIFLE, 30) == std::vector<ID>{ 0, AP, 0, 0 }, "until it is filled");
		Check(!Pack(mixed, 5.0f) && Pack(mixed, 1.0f) && !Pack(mixed, 1.0f) && Loads(&mixed, guns, PISTOL, 12) == std::vector<ID>{ AP, AP, 0, 0 }, "one pouch after the other");
		Check(Loads(&mixed, guns, RIFLE, 100) == std::vector<ID>{ 0, AP }, "one pouch chooses for a drum");
		Assign(mixed, 0, 1, AP, 0.0f);
		Check(Loads(&mixed, guns, RIFLE, 100) == std::vector<ID>{ AP, 0 }, "and two of a kind go together");
		Check(Assign(mixed, 0, 0, AP, 3.0f) && mixed.magazines[0] == MagazinePouch{}, "an unused pouch has no ammo");
		Check(!Assign(mixed, 8, 1, 0, 0.0f) && !Assign(mixed, 0, 4, 0, 0.0f), "no such pouch or slot");

		Check(Reach(nullptr, nullptr, STIMPAK) == std::map<ID, std::uint32_t>{ { STIMPAK, 1 } }, "no rig, one Stimpak");
		Setup two{ {}, { PSYCHO, PSYCHO, 0, STIMPAK }, 0 };
		Check(Reach(&HARNESS, &two, STIMPAK) == std::map<ID, std::uint32_t>{ { STIMPAK, 2 }, { PSYCHO, 4 } }, "two pouches of one kind");
	}

	void Fights()
	{
		std::map<ID, std::uint32_t> bag{ { STIMPAK, 10 }, { PSYCHO, 1 } };
		Fight                       fight;
		const auto                  reach = [] { return std::map<ID, std::uint32_t>{ { STIMPAK, 2 }, { PSYCHO, 2 } }; };
		const auto                  count = [&](ID a_id) { return bag[a_id]; };
		const auto                  frame = [&](bool a_combat, float a_seconds = 0.1f) { return fight.Update(a_combat, a_seconds, reach, 2, count); };

		using Answer = Fight::Answer;
		Check(!frame(false) && fight.Use(99, 1) == Answer::kYes, "in peace anything goes");
		Check(frame(true) && fight.On() && fight.Left(STIMPAK) == 2 && fight.Left(PSYCHO) == 1, "a fight starts with what is on the rig");
		Check(fight.Use(99, 5) == Answer::kNotOnRig, "the backpack is out of reach");

		Check(fight.Use(STIMPAK, 10) == Answer::kYes && fight.Left(STIMPAK) == 1, "the first");
		// Both while the game is paused, so no frame in between, and the inventory hasn't changed.
		Check(fight.Use(STIMPAK, 10) == Answer::kBusy && fight.Left(STIMPAK) == 1, "the next one waits for it");
		bag[STIMPAK] = 9;
		frame(true);
		Check(fight.Left(STIMPAK) == 1, "it isn't counted twice");
		Check(fight.Use(STIMPAK, 9) == Answer::kYes && fight.Use(STIMPAK, 9) == Answer::kNoneLeft, "the second, and no third before the inventory changes");
		bag[STIMPAK] = 8;
		Check(fight.Use(STIMPAK, 8) == Answer::kNoneLeft, "nor after it");

		bag[STIMPAK] = 12;
		frame(true);
		Check(fight.Use(STIMPAK, 12) == Answer::kNoneLeft, "picked up ones go to the backpack");

		Check(fight.Use(PSYCHO, 1) == Answer::kYes, "a use that the game calls off");
		frame(true, 0.5f);
		Check(fight.Left(PSYCHO) == 0, "not yet");
		frame(true, 0.8f);
		Check(fight.Left(PSYCHO) == 1, "is given back");
		bag[PSYCHO] = 0;
		frame(true);
		Check(fight.Left(PSYCHO) == 0, "one that is dropped or given away is gone");

		frame(false, 4.0f);
		Check(fight.On(), "four seconds are not enough");
		frame(true);
		frame(false, 4.0f);
		Check(fight.On(), "combat starts the count again");
		Check(frame(false, 1.5f) && !fight.On() && fight.Use(STIMPAK, 12) == Answer::kYes, "peace");
		frame(true);
		Check(fight.Left(STIMPAK) == 2 && fight.Left(PSYCHO) == 0, "the next fight starts full");
	}

	void Throws()
	{
		constexpr ID                FRAG{ 20 }, MINE{ 21 };
		std::map<ID, std::uint32_t> bag{ { FRAG, 5 }, { MINE, 5 } };
		Fight                       fight;
		const auto                  frame = [&](bool a_combat, float a_seconds = 0.1f) {
			return fight.Update(a_combat, a_seconds, [] { return std::map<ID, std::uint32_t>{}; }, 2, [&](ID a_id) { return bag[a_id]; });
		};
		Check(fight.Throw(FRAG, 5), "in peace any number");
		frame(true);
		Check(fight.GrenadesLeft() == 2 && fight.Throw(FRAG, 5) && fight.GrenadesLeft() == 2, "aiming doesn't use it up");
		frame(true);
		Check(fight.Throw(FRAG, 5), "a throw that was called off");
		bag[FRAG] = 4;
		frame(true);
		Check(fight.GrenadesLeft() == 1, "thrown");
		bag[FRAG] = 6;
		frame(true);
		Check(fight.GrenadesLeft() == 1 && fight.Throw(MINE, 5), "picked up ones go to the backpack, and the kinds share the pouches");
		bag[MINE] = 4;
		frame(true);
		Check(fight.GrenadesLeft() == 0 && !fight.Throw(MINE, 4) && !fight.Throw(FRAG, 6), "none left");
		fight.Restore(true, {}, 1);
		Check(fight.Throw(FRAG, 6), "a loaded save knows what is left");
		bag[FRAG] = 5;
		frame(true);
		Check(!fight.Throw(FRAG, 5), "and counts on");
		Check(frame(false, 6.0f) && fight.Throw(FRAG, 5) && fight.Thrown().empty(), "peace");
		frame(true);
		Check(fight.GrenadesLeft() == 2, "the next fight starts full");
	}

	void Lines()
	{
		const auto line = ParseLine("IronManRig.esp|00080A|4|2|1|1|3\r");
		Check(line && line->plugin == "IronManRig.esp" && line->form == 0x80A && line->layout.magazines == 4 && line->layout.extra == 1 && line->layout.grenades == 3, "a line");
		Check(!ParseLine("# IronManRig.esp|00080A|4|2|1|1|2") && !ParseLine("") && !ParseLine("a.esp|800|4|2|1|1") && !ParseLine("a.esp|800|4|x|1|1|1") && !ParseLine("a.esp|800|40|2|1|1|1"), "not a line");
	}
}

int main()
{
	Check(!LimitEnabled(true, 0), "no layouts disable combat limits");
	Check(LimitEnabled(true, 1) && !LimitEnabled(false, 1), "resolved layouts respect each limit setting");
	FirstGun();
	Migrations();
	Records();
	Setups();
	Counts();
	Fights();
	Throws();
	Lines();
	std::printf(failures ? "%d failed\n" : "all passed\n", failures);
	return failures ? 1 : 0;
}
