#include "Rule.h"
#include "Settings.h"

#include <cmath>
#include <cstdio>

int main()
{
	int        failures = 0;
	const auto check = [&](const char* a_name, bool a_ok) {
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_name);
			++failures;
		}
	};
	const auto near = [](float a_left, float a_right) { return std::abs(a_left - a_right) < 0.001f; };

	check("player criticals by default", CriticalSettings{}.AppliesTo(true));
	check("NPC criticals stay vanilla by default", !CriticalSettings{}.AppliesTo(false));

	const auto critical = [](float a_luck, float a_perLuck, float a_extra, float a_roll) { return a_luck / 100.0f >= CriticalRule::RollAgainstLuck(a_roll, a_perLuck, a_extra); };
	// An NPC with 25 CritChance would win this roll if the shotgun scaling leaked through.
	check("shotgun scaling would turn a vanilla miss into a critical", critical(25.0f, 3.0f, 0.0f, 0.5f));
	check("15 percent, below", critical(5.0f, 3.0f, 0.0f, 0.149f));
	check("15 percent, above", !critical(5.0f, 3.0f, 0.0f, 0.151f));
	check("2.5 percent, below", critical(5.0f, 0.5f, 0.0f, 0.024f));
	check("2.5 percent, above", !critical(5.0f, 0.5f, 0.0f, 0.026f));
	check("extra adds up, below", critical(5.0f, 3.0f, 5.0f, 0.199f));
	check("extra adds up, above", !critical(5.0f, 3.0f, 5.0f, 0.201f));
	check("extra lowers it", !critical(5.0f, 3.0f, -5.0f, 0.101f));
	check("only extra, below", critical(5.0f, 0.0f, 5.0f, 0.049f));
	check("only extra, above", !critical(5.0f, 0.0f, 5.0f, 0.051f));
	check("no chance at all", !critical(10.0f, 0.0f, 0.0f, 0.0f));

	check("passes beside", near(CriticalRule::DistanceToRay({ 10.0f, 3.0f, 4.0f }, { 0.0f, 0.0f, 0.0f }, { 1.0f, 0.0f, 0.0f }), 5.0f));
	check("a hit", near(CriticalRule::DistanceToRay({ 11.0f, 1.0f, 1.0f }, { 1.0f, 1.0f, 1.0f }, { 1.0f, 0.0f, 0.0f }), 0.0f));
	check("behind the shooter", std::isinf(CriticalRule::DistanceToRay({ -10.0f, 0.0f, 0.0f }, { 0.0f, 0.0f, 0.0f }, { 1.0f, 0.0f, 0.0f })));

	{
		CriticalRule::Deadlines deadlines;
		check("nothing runs", deadlines.Left(1, 10.0f) == 0.0f);
		check("starts", deadlines.Start(1, 10.0f, 3.0f));
		check("time left", near(deadlines.Left(1, 11.0f), 2.0f));
		check("renewed", !deadlines.Start(1, 12.0f, 3.0f) && near(deadlines.Left(1, 12.0f), 3.0f));
		check("other key", deadlines.Left(2, 11.0f) == 0.0f);
		check("over", deadlines.Left(1, 15.0f) == 0.0f);
		check("no key", deadlines.Left(0, 0.0f) == 0.0f);
		check("starts again", deadlines.Start(1, 16.0f, 3.0f));
		for (std::uintptr_t key = 100; key < 163; ++key) {
			deadlines.Start(key, 17.0f, 3.0f);
		}
		check("all fit", deadlines.Left(1, 17.0f) > 0.0f && deadlines.Left(100, 17.0f) > 0.0f && deadlines.Left(162, 17.0f) > 0.0f);
		deadlines.Start(200, 17.0f, 3.0f);
		check("the first to end makes way", deadlines.Left(1, 17.0f) == 0.0f && deadlines.Left(200, 17.0f) > 0.0f);
		deadlines.Clear();
		check("cleared", deadlines.Left(200, 17.0f) == 0.0f);
	}

	{
		CriticalRule::SharedRolls rolls;
		int               made = 0;
		const auto        roll = [&] { return static_cast<float>(++made); };
		check("first pellet rolls", rolls.Get(1, 10, 5.0f, roll) == 1.0f);
		check("second pellet, a frame later", rolls.Get(1, 10, 5.03f, roll) == 1.0f);
		check("next shot", rolls.Get(1, 10, 5.2f, roll) == 2.0f);
		check("other shooter", rolls.Get(2, 10, 5.0f, roll) == 3.0f);
		check("other gun", rolls.Get(1, 11, 5.0f, roll) == 4.0f);
		check("late pellet of the first shot", rolls.Get(1, 10, 5.0f, roll) == 1.0f);
		for (int i = 0; i < 100; ++i) {
			rolls.Get(3, 10, static_cast<float>(i), roll);
		}
		check("old shots make room", rolls.Get(1, 10, 5.0f, roll) == 105.0f);
	}

	{
		std::vector<std::string> problems;
		const auto               settings = CriticalSettings::Parse(
            "\xEF\xBB\xBF; comment\r\n[General]\r\nfActionPoints = 30 ; more\r\nfSuppressSeconds = 0\r\nfStagger = -1\r\nbLuckForNPCs=1\r\nbLogCriticals = 0\r\n"
            "bHitMarker = 0\r\nsMarkerColor = 40FF08\r\nsMarkerColor = red\r\nfMarkerScale = 2\r\n"
            "[ChancePerLuck]\r\nbolt = 3\r\nsemi=1.5\r\nsmg = -1\r\n"
            "[Effect]\r\nbolt = ap\r\nlmg=suppress\r\npistol = magic\r\n[StaggerImmune]\r\nFallout4.esm|0AE0B7\r\nnobody\r\n"
            "[ExtraChance]\r\nFallout4.esm|04F46A = +5\r\nMy Gun.esp | 000800 = -2.5\r\nnonsense = 5\r\nMy Gun.esp|zz = 5\r\n",
            problems);
		check("action points", near(settings.actionPoints, 30.0f));
		check("suppression off", settings.suppressSeconds == 0.0f);
		check("negative stagger is refused", near(settings.stagger, 2.0f));
		check("bolt effect", settings.EffectOf("bolt") == CriticalSettings::Effect::ActionPoints);
		check("lmg effect", settings.EffectOf("lmg") == CriticalSettings::Effect::Suppress);
		check("unknown effect", settings.EffectOf("pistol") == CriticalSettings::Effect::None);
		check("one immune race", settings.staggerImmune.size() == 1 && settings.staggerImmune[0].formID == 0xAE0B7);
		check("npcs", settings.luckForNPCs && settings.AppliesTo(false) && settings.AppliesTo(true));
		check("log", !settings.logCriticals);
		check("no hit marker", !settings.hitMarker);
		check("marker color", settings.markerColor == 0x40FF08);
		check("marker scale", near(settings.markerScale, 2.0f));
		check("bolt", near(settings.PerLuck("bolt"), 3.0f));
		check("semi", near(settings.PerLuck("semi"), 1.5f));
		check("negative chance is refused", settings.PerLuck("smg") == 0.0f);
		check("seven bad lines", problems.size() == 7);
		check("two bonuses", settings.bonuses.size() == 2);
		if (settings.bonuses.size() == 2) {
			check("bonus", settings.bonuses[0].plugin == "Fallout4.esm" && settings.bonuses[0].formID == 0x4F46A && near(settings.bonuses[0].chance, 5.0f));
			check("negative bonus, spaces", settings.bonuses[1].plugin == "My Gun.esp" && settings.bonuses[1].formID == 0x800 && near(settings.bonuses[1].chance, -2.5f));
		}
	}

	return failures;
}
