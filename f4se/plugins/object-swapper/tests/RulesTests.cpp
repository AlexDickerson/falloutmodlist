#include "Rules.h"

#include <cmath>
#include <cstdio>

namespace
{
	int failed = 0;

	void Check(bool a_ok, const char* a_what)
	{
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failed;
		}
	}

	bool Near(float a_left, float a_right) { return std::abs(a_left - a_right) < 0.001f; }
}

int main()
{
	using namespace Rules;

	// names
	const auto mod = ReadName(" 0x0001A2B3~Some Mod.esp ");
	Check(mod && mod->id == 0x1A2B3u && mod->plugin == "Some Mod.esp", "an ID of a plugin");
	Check(ReadName("1A2B3~Some Mod.esp")->id == 0x1A2B3u, "an ID of a plugin without 0x");
	Check(!ReadName("CoffeeCup01")->id, "an editor ID");
	Check(!ReadName("Bed01")->id && !ReadName("FADED")->id, "an editor ID that could be hex stays an editor ID");
	Check(ReadName("0x1F")->id == 0x1Fu && ReadName("0x1F")->plugin.empty(), "an ID alone");
	Check(!ReadName("") && !ReadName("xyz~Mod.esp") && !ReadName("0x1~") && !ReadName("0xZZ"), "broken names");

	Check(FullID(0x01001234, 0x0A, 0) == 0x0A001234, "the load order in the file doesn't count");
	Check(FullID(0x801, 0xFE, 0x123) == 0xFE123801, "a light plugin");

	// lines
	const auto simple = ReadLine("CoffeeCup01|CoffeeCupCracked01", Kind::kForms);
	Check(simple && simple->to.size() == 1 && !simple->properties.Any() && simple->chance.percent == 100.0f, "a simple swap");

	const auto full = ReadLine("0x1~A.esp|0x2~A.esp, 0x3~B.esl|posR(10.0,5.0,50.0/100.0),rot(0,0,180),scale(1.0/1.5),flags(0x20000000),flagsC(0x400,0x800)|chanceL(25)", Kind::kForms);
	Check(full && full->to.size() == 2 && full->to[1].plugin == "B.esl", "several targets");
	Check(full && full->properties.position->relative && full->properties.position->z.low == 50.0f && full->properties.position->z.high == 100.0f, "a position");
	Check(full && !full->properties.rotation->relative && Near(full->properties.rotation->z.low, 3.14159f), "a rotation");
	Check(full && !full->properties.scale->absolute && full->properties.scale->value.high == 1.5f, "a scale");
	Check(full && full->properties.setFlags == 0x20000000u && full->properties.clearFlags == 0xC00u, "flags");
	Check(full && full->chance.dice == Dice::kLocation && full->chance.percent == 25.0f, "a chance");

	Check(ReadLine("A|B|NONE|chanceR(50)", Kind::kForms)->chance.dice == Dice::kRandom, "NONE as properties");
	Check(ReadLine("Bowl|rotR(-90,0,0),scaleA(200)", Kind::kProperties)->properties.scale->absolute, "properties alone");
	Check(!ReadLine("A", Kind::kForms) && !ReadLine("A|", Kind::kForms) && !ReadLine("|B", Kind::kForms), "a missing name");
	Check(!ReadLine("A|B|pos(1,2)", Kind::kForms) && !ReadLine("A|B|jump(1)", Kind::kForms) && !ReadLine("A|B|NONE|chance(x)", Kind::kForms), "a broken line");
	Check(!ReadLine("A|NONE", Kind::kProperties), "properties that do nothing");

	// sections
	const auto section = ReadSection("Forms|DiamondCityLocation, -SomeCell");
	Check(section && section->only.size() == 1 && section->notIn.size() == 1 && section->notIn[0] == "SomeCell", "conditions");
	Check(ReadSection("transforms")->kind == Kind::kProperties && ReadSection("References")->kind == Kind::kReferences, "section names");
	Check(!ReadSection("General"), "an unknown section");

	// files
	const auto lines = ReadFile("\xEF\xBB\xBF; note\r\n[Forms] ; more\r\nA|B\r\n\r\n#x\r\nC|D = 1");
	Check(lines.size() == 3 && lines[0].section && lines[0].text == "Forms" && lines[0].number == 2, "a section in a file");
	Check(lines.size() == 3 && lines[1].text == "A|B" && lines[2].text == "C|D" && lines[2].number == 6, "lines in a file");

	// chance
	Check(Roll(0x1234, 0) == Roll(0x1234, 0) && Roll(0x1234, 0) != Roll(0x1234, 1), "the same roll each time, another for another use");
	int hits = 0;
	for (std::uint32_t id = 0; id < 10000; ++id) {
		const auto roll = Roll(id, 0);
		Check(roll >= 0.0f && roll < 1.0f, "a roll is from 0 to below 1");
		hits += roll * 100.0f < 25.0f;
	}
	Check(hits > 2300 && hits < 2700, "neighboring IDs are spread evenly");

	std::printf(failed ? "%d failed\n" : "all passed\n", failed);
	return failed ? 1 : 0;
}
