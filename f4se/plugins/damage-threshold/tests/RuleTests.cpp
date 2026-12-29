#include "Rule.h"
#include "Settings.h"

#include <array>
#include <cmath>
#include <cstdio>
#include <limits>

namespace
{
	int failures = 0;

	void Check(bool a_passed, const char* a_what)
	{
		if (!a_passed) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	}

	bool Dealt(float a_damage, float a_threshold, float a_expected)
	{
		return std::abs(a_damage * Rule::Through(a_damage, a_threshold, 0.10f) - a_expected) < 0.001f;
	}

	bool Covers(int a_slot, Rule::Part a_part)
	{
		return (Rule::SlotsCovering(a_part) & (1u << (a_slot - 30))) != 0;
	}

	void TestDamage()
	{
		Check(Dealt(100, 40, 60), "armor subtracts");
		Check(Dealt(65, 0, 65), "no armor changes nothing");
		Check(Dealt(35, 40, 3.5f), "a tenth always gets through");
		Check(Dealt(45, 41, 4.5f), "the minimum also applies just above the threshold");
		Check(Dealt(100, 1000, 10), "very strong armor still lets the minimum through");
		Check(Rule::Through(0, 40, 0.10f) == 1.0f, "no damage is left alone");
		Check(Rule::Through(35, 40, 0.0f) == 0.0f, "the minimum can be turned off");
	}

	void TestTyped()
	{
		const auto near = [](float a_value, float a_expected) { return std::abs(a_value - a_expected) < 0.001f; };

		// 52 energy, of which the game let 15.45 through; the rule gives 17 on an armored part, 52 on a bare one
		const Rule::TypedDamage armored[]{ { 52, 15.45f / 52, Rule::Through(52, 35, 0.10f) } };
		Check(near(15.45f + Rule::TypedChange(armored), 17), "energy on an armored part");
		const Rule::TypedDamage bare[]{ { 52, 15.45f / 52, 1 } };
		Check(near(15.45f + Rule::TypedChange(bare), 52), "energy on a bare part");

		const Rule::TypedDamage mixed[]{ { 40, 0.25f, 0.5f }, { 10, 1, 1 } };
		Check(near(20 + Rule::TypedChange(mixed), 30), "other types keep their share");

		// 50 energy, doubled by a perk to 100; the game let 20% through. Against 35 the rule must give 65, not 2 * 15.
		Rule::TypedDamage perk[]{ { 50, 0.2f, 0.2f } };
		const auto        bonus = Rule::BonusOf(perk, 20);
		Check(near(bonus, 2), "a perk's bonus is found");
		perk[0].raw *= bonus;
		perk[0].ruleShare = Rule::Through(perk[0].raw, 35, 0.10f);
		Check(near(20 + Rule::TypedChange(perk), 65), "bonuses count before armor");
		Check(Rule::BonusOf({}, 20) == 1.0f, "no typed damage has no bonus");
		Check(Rule::BonusOf(perk, 0) == 0.0f, "damage the game took away for another reason than armor stays away");

		Check(Rule::TypedChange({}) == 0.0f, "no typed damage is left alone");
		const Rule::TypedDamage blocked[]{ { 40, 0, Rule::Through(40, 1000, 0.05f) } };
		Check(Rule::BonusOf(blocked, 0) == 1.0f, "damage the game's armor stopped shows no bonus");
		Check(near(Rule::TypedChange(blocked), 2), "the minimum gets through where the game's armor stopped everything");
		const Rule::TypedDamage partlyBlocked[]{ { 40, 0, 0.05f }, { 10, 1, 1 } };
		Check(near(10 + Rule::TypedChange(partlyBlocked), 12), "also next to poison that got through");

		// 12 types of 10 damage, a tenth of each through in the game and half by the rule
		std::array<Rule::TypedDamage, 12> many;
		many.fill({ 10, 0.1f, 0.5f });
		Check(near(12 + Rule::TypedChange(many), 60), "any number of types follows the rule");
	}

	void TestUnreadArmor()
	{
		using enum Rule::Kind;
		// 53 in all, of which 10 are the target's own and 43 from armor nobody could read
		const auto own = Rule::WithoutArmor({ { 53, 25, 0, 5 } }, { { 10, 0, 0, 8 } });
		Check(own[Physical] == 10 && own[Energy] == 0, "armor that can't be read counts on no part");
		Check(own[Cold] == 5, "a lowered resistance stays lowered");
		Check(Rule::WithoutArmor({ { -5 } }, { { 10 } })[Physical] == 0, "a resistance below zero adds nothing");
		Check(Rule::ThresholdOf({}, own, Rule::Part::LeftLeg, Physical).Total() == 10, "a bare leg then has only the target's own resistance");
	}

	void TestModifiers()
	{
		const auto dealt = [](float a_damage, float a_threshold, const Rule::Modifiers& a_modifiers) {
			return a_damage * Rule::Through(a_damage, a_threshold, a_modifiers, 0.10f);
		};
		const auto near = [](float a_value, float a_expected) { return std::abs(a_value - a_expected) < 0.001f; };
		const auto nan = std::numeric_limits<float>::quiet_NaN();

		Check(near(dealt(55, 35, {}), 20), "neutral modifiers change nothing");
		Check(near(dealt(55, 35, { 1, 1, 15 }), 35), "a reduction takes armor away");
		Check(near(dealt(55, 35, { 1, 0.5f, 0 }), 37.5f), "a multiplier scales armor");
		Check(near(dealt(55, 40, { 1, 0.5f, 10 }), 45), "the multiplier comes before the reduction");
		Check(near(dealt(55, 10, { 1, 1, 50 }), 55), "piercing never adds damage");
		Check(near(dealt(40, 10, { 1.75f, 3, 0 }), 40), "hollow point against light armor");
		Check(near(dealt(40, 100, { 1.75f, 3, 0 }), 7), "the minimum follows the changed damage");
		Check(near(dealt(55, 35, { nan, -1, nan }), 20), "bad values count as neutral");
		Check(near(dealt(55, 35, { 1, std::numeric_limits<float>::infinity(), 0 }), 20), "infinity counts as neutral");
	}

	void TestParts()
	{
		using enum Rule::Part;
		Check(Rule::PartFromLimb(0) == Torso, "torso limb");
		Check(Rule::PartFromLimb(1) == Head, "head limb");
		Check(Rule::PartFromLimb(7) == LeftArm, "left arm limb");
		Check(Rule::PartFromLimb(9) == RightArm, "right arm limb");
		Check(Rule::PartFromLimb(11) == LeftLeg, "left leg limb");
		Check(Rule::PartFromLimb(14) == RightLeg, "right leg limb");
		Check(Rule::PartFromLimb(0xFFFFFFFF) == Torso, "no limb counts as torso");

		Check(Covers(41, Torso) && !Covers(41, LeftArm) && !Covers(41, RightLeg) && !Covers(41, Head), "a chest piece covers only the torso");
		Check(Covers(33, Torso) && Covers(33, LeftArm) && Covers(33, RightLeg) && !Covers(33, Head), "an outfit covers all but the head");
		Check(Covers(42, LeftArm) && !Covers(42, RightArm), "arms are separate");
		Check(Covers(46, Head) && !Covers(46, Torso), "a helmet covers only the head");
	}

	void TestThreshold()
	{
		using enum Rule::Part;
		using enum Rule::Kind;
		constexpr auto slot = [](int a_slot) { return 1u << (a_slot - 30); };

		// outfit, chest piece with a fire rating, helmet without energy rating
		const Rule::Piece     worn[]{ { slot(33), { { 10, 5 } } }, { slot(41), { { 35, 20, 30 } } }, { slot(46), { { 8 } } } };
		const Rule::Ratings   resistances{ { 53, 25, 30 } };
		const auto            armor = [&](Rule::Part a_part, Rule::Kind a_kind) { return Rule::ThresholdOf(worn, resistances, a_part, a_kind).armor; };

		Check(armor(Torso, Physical) == 45, "layers on a part add up");
		Check(armor(LeftLeg, Physical) == 10, "a leg has only the outfit");
		Check(std::abs(armor(WholeBody, Physical) - 93.0f / 6) < 0.001f, "an explosion meets the average of all six parts");
		Check(armor(LeastCovered, Physical) == 8, "burning meets the least covered part");
		Check(armor(LeastCovered, Energy) == 0, "energy looks for its own least covered part");
		Check(armor(Torso, Fire) == 35, "a fire rating where there is one, energy otherwise");
		Check(armor(LeftLeg, Fire) == 5, "fire meets the energy rating");
		Check(armor(Torso, Cold) == 25, "cold meets the energy rating");
		Check(Rule::ThresholdOf(worn, resistances, Torso, Physical).natural == 0, "worn armor is not natural resistance");
		Check(Rule::ThresholdOf(worn, resistances, Torso, Fire).natural == 0, "nor is it for fire");

		const Rule::Ratings robot{ { 176, 100, 0, 40 } };
		Check(Rule::ThresholdOf({}, robot, WholeBody, Physical).Total() == 176, "a creature has its own resistance");
		Check(Rule::ThresholdOf({}, robot, Torso, Fire).Total() == 100, "natural energy resistance also stops fire");
		Check(Rule::ThresholdOf({}, robot, Torso, Cold).Total() == 40, "unless there is a value of its own");

		const Rule::Piece bareHead[]{ { slot(33), { { 10, 5 } } }, { slot(41), { { 35, 20 } } } };
		Check(Rule::ThresholdOf(bareHead, { { 45, 25 } }, LeastCovered, Physical).Total() == 0, "one bare part lets burning through");

		// a light suit with a heavy left arm over clothes with a rating of 5; the game counts the suit as 14 for the whole body
		const Rule::Piece suit[]{ { slot(33), { { 5, 0 } } }, { slot(36) | slot(41) | slot(42), { { 14, 6 } }, true, { 10, 0, 30, 10, 10, 10 } } };
		const auto        suitArmor = [&](Rule::Part a_part, Rule::Kind a_kind) { return Rule::ThresholdOf(suit, { { 19, 6 } }, a_part, a_kind); };
		Check(suitArmor(LeftArm, Physical).Total() == 35, "a suit's heavy arm protects that arm");
		Check(suitArmor(RightArm, Physical).Total() == 15, "and no other part");
		Check(suitArmor(Head, Physical).Total() == 0, "a suit leaves the head bare");
		Check(std::abs(suitArmor(WholeBody, Physical).Total() - 95.0f / 6) < 0.001f, "an explosion meets the average of a suit's parts");
		Check(suitArmor(LeftArm, Energy).Total() == 6, "energy keeps the suit's one rating");
	}

	void TestMet()
	{
		Check(Rule::Met(40, {}) == 40, "no modifiers leave the threshold");
		Check(Rule::Met(40, { 1.0f, 1.0f, 25.0f }) == 15, "piercing takes a flat amount off");
		Check(Rule::Met(20, { 1.0f, 1.0f, 25.0f }) == 0, "piercing can't go below zero");
	}

	void TestSpray()
	{
		const auto near = [](float a_value, float a_expected) { return std::abs(a_value - a_expected) < 0.01f; };
		const auto hits = Rule::SPRAY_HITS_PER_SECOND;
		Check(near(9 * hits * Rule::Through(9 * hits, 30, 0.05f), 60), "a second of fire, 90, meets 30 armor once");
	}

	void TestPellets()
	{
		const auto blast = [](float a_threshold, const Rule::Modifiers& a_modifiers = {}) {
			return 200 * Rule::Through(Rule::Together(200, 1, 8), a_threshold, a_modifiers, 0.05f);
		};
		const auto near = [](float a_value, float a_expected) { return std::abs(a_value - a_expected) < 0.01f; };

		Check(near(blast(0), 200), "buckshot does everything without armor");
		Check(near(blast(10), 120), "each of 8 pellets loses 10");
		Check(near(blast(20), 40), "each of 8 pellets loses 20");
		Check(near(blast(30), 10), "the minimum is a share of the whole blast");
		Check(near(blast(30, { 1, 1, 20 }), 120), "piercing counts for every pellet");
		Check(Rule::Together(110, 1, 1) == 110 && Rule::Together(110, 1, 0) == 110, "a slug meets armor as a whole");
	}

	void TestLasting()
	{
		Check(Rule::TotalDamage(5, 8, true) == 40, "a burn counts as a whole");
		Check(Rule::TotalDamage(5, 0, true) == 5, "an instant effect");
		Check(Rule::TotalDamage(5, 8, false) == 5, "an effect that is applied once");
	}

	void TestSettings()
	{
		std::vector<std::string> problems;

		const auto empty = Settings::Parse("", problems);
		Check(!empty.applyRule && empty.logHits && empty.minimumDamage == 0.05f, "defaults only record");

		const auto set = Settings::Parse("[General]\r\n; note\r\nbApplyRule = 1  ; on\r\nbLogHits=0\r\nfMinimumDamage=0.2\r\n", problems);
		Check(set.applyRule && !set.logHits && set.minimumDamage == 0.2f, "values are read");
		Check(problems.empty(), "a good file has no problems");

		const auto bad = Settings::Parse("fMinimumDamage=20\nbApplyRule=yes\nbTypo=1\nfMinimumDamage=nan", problems);
		Check(!bad.applyRule && bad.minimumDamage == 0.05f, "bad values keep the defaults");
		Check(problems.size() == 4, "each bad line is reported");
	}
}

int main()
{
	TestDamage();
	TestTyped();
	TestUnreadArmor();
	TestModifiers();
	TestParts();
	TestThreshold();
	TestMet();
	TestSpray();
	TestPellets();
	TestLasting();
	TestSettings();
	if (failures == 0) {
		std::puts("all passed");
	}
	return failures == 0 ? 0 : 1;
}
