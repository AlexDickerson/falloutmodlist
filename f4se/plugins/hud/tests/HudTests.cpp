#include "Implant.h"
#include "Loot.h"
#include "Log.h"
#include "Meters.h"
#include "Text.h"

#include <algorithm>
#include <cstdio>

int main()
{
	int        failures = 0;
	const auto same = [&](std::string_view a_name, std::string_view a_is, std::string_view a_expected) {
		if (a_is != a_expected) {
			std::printf("FAILED: %.*s gave \"%.*s\"\n", static_cast<int>(a_name.size()), a_name.data(), static_cast<int>(a_is.size()), a_is.data());
			++failures;
		}
	};
	const auto check = [&](const char* a_name, bool a_ok) {
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_name);
			++failures;
		}
	};

	same("padded count", Text::Count("017"), "17");
	same("empty gun", Text::Count("000"), "0");
	same("no count", Text::Count(""), "");
	same("count with a line end", Text::Count("120\r"), "120");

	same("standard ammo", Text::AmmoName("5.56 Round"), "5.56");
	same("special ammo", Text::AmmoName("5.56 AP Rounds"), "5.56 AP");
	same("sorting tag", Text::AmmoName("[Ammo] 10mm Round"), "10mm");
	same("only a tag", Text::AmmoName("[Ammo]"), "[Ammo]");
	same("no such word", Text::AmmoName("Fusion Cell"), "Fusion Cell");
	same("the word alone", Text::AmmoName("Round"), "Round");

	// Every character starts with a move, closes what it opens and stays near its cell.
	for (int code = Font::FIRST; code <= Font::LAST; ++code) {
		const char character = static_cast<char>(code);
		const auto steps = Text::Outline({ &character, 1 }, 1000.0, 0.0, 0.0);
		check("outline starts and ends", !steps.empty() && steps.front().kind == Font::M && steps.back().kind == Font::Z);
		bool open = false;
		for (const auto& step : steps) {
			check("contour order", (step.kind == Font::M) != open);
			open = step.kind != Font::Z;
			check("inside the cell", step.points[0] > -100.0 && step.points[0] < 600.0 && step.points[1] > -1000.0 && step.points[1] < 300.0);
		}
	}
	check("a space is a gap", Text::Outline(" ", 10.0, 0.0, 0.0).empty());
	check("the second letter is further right", Text::Outline(" 1", 1000.0, 0.0, 0.0).front().points[0] > Text::Advance(1000.0));

	// At the size of the spare rounds, a gap of half a unit is most of a pixel at 1080p.
	const auto edge = [](std::string_view a_text, bool a_right) {
		double found = a_right ? -1000.0 : 1000.0;
		for (const auto& step : Text::Outline(a_text, 24.0, 0.0, 0.0)) {
			const std::size_t numbers = step.kind == Font::Z ? 0 : step.kind == Font::Q ? 4 : 2;
			for (std::size_t i = 0; i < numbers; i += 2) {
				found = a_right ? std::max(found, step.points[i]) : std::min(found, step.points[i]);
			}
		}
		return found;
	};
	for (const char first : std::string_view{ "0123456789" }) {
		for (const char second : std::string_view{ "0123456789m" }) {
			check("characters keep apart", Text::Advance(24.0) + edge({ &second, 1 }, false) - edge({ &first, 1 }, true) > 0.5);
		}
	}

	check("nothing shows at full health", !Meters::ShowsHealth({}) && !Meters::ShowsPoints({}));
	check("a wound shows", Meters::ShowsHealth({ .health = 0.8 }));
	check("radiation shows at full health", Meters::ShowsHealth({ .radiation = 0.01 }));
	check("a sprint shows", Meters::ShowsPoints({ .points = 0.5 }));

	Meters::Fade fade;
	check("hidden at first", fade.Update(false, 0.1) == 0.0);
	check("shows at once", fade.Update(true, 0.1) == 1.0);
	check("stays for a moment", fade.Update(false, 1.9) == 1.0);
	check("fades", fade.Update(false, 0.35) < 0.6);
	check("goes", fade.Update(false, 1.0) == 0.0);
	check("comes back", fade.Update(true, 0.01) == 1.0);

	check("an unfilled health bar takes the player's share", Meters::HealthShare(0.0, 1.0) == 1.0 && Meters::HealthShare(0.0, 0.4) == 0.4);
	check("a filled health bar wins", Meters::HealthShare(0.6, 0.9) == 0.6);

	check("tags and other letters are taken out", Log::Plain("<font color='#fff'>Caf\xC3\xA9  added</font>\n") == "Caf? added");
	check("long messages break at spaces", Log::Rows(std::string(30, 'a') + " " + std::string(30, 'b')) == std::vector<std::string>{ std::string(30, 'a'), std::string(30, 'b') });
	check("a long word is cut", Log::Rows(std::string(50, 'a')).size() == 2);
	Log::Lines log;
	log.Add("Cloth added");
	log.Pass(2.0);
	log.Add("Cloth added");
	check("the same message counts up and starts over", log.All().size() == 1 && log.All()[0].Shown() == "Cloth added x2" && log.All()[0].age == 0.0);
	for (int i = 0; i < 20; ++i) {
		log.Add("item " + std::to_string(i));
	}
	check("the newest show at once", log.All().size() == Log::MOST_LINES && log.All().back().text == "item 19");
	check("a new message is opaque", log.All().back().Opacity() == 1.0);
	log.Pass(Log::STAY + Log::FADE);
	check("messages go", log.All().empty());

	check("fade steps keep the ends", Meters::Stepped(0.0) == 0.0 && Meters::Stepped(1.0) == 1.0 && Meters::Stepped(0.01) == 0.0625);

	check("a broken share is empty", Meters::Rounded(NAN) == 0.0 && Meters::Rounded(3.0) == 1.0);
	for (const double share : { 0.0, 0.005, 0.1, 0.5, 1.0 }) {
		constexpr Meters::Bar bar{ -16.0, 9.0 };
		const auto            stripes = Meters::Stripes(bar.At(1.0 - share), bar.InnerTop(), bar.At(1.0), bar.InnerBottom());
		check("stripes only with radiation", stripes.empty() == (share == 0.0));
		for (const auto& stripe : stripes) {
			for (std::size_t i = 0; i < 4; ++i) {
				check("stripes stay in the bar", stripe[i].points[0] >= bar.At(1.0 - share) && stripe[i].points[0] <= bar.At(1.0) && stripe[i].points[1] >= bar.InnerTop() && stripe[i].points[1] <= bar.InnerBottom());
			}
		}
	}
	check("a count goes to its column", Loot::Split("Bottle Cap (37)").name == "Bottle Cap" && Loot::Split("Bottle Cap (37)").count == "37");
	check("a sorting tag goes", Loot::Split("[Stimpak] Stimpak (2)").name == "Stimpak" && Log::Untagged("[Advanced]") == "[Advanced]");
	check("sorting tags of every kind go", Log::Untagged("[Scrap]{{{Lead, Wood, Acid}}} MAKESHIFT BATTERY") == "MAKESHIFT BATTERY" && Log::Untagged("Heavy Army Backpack - [Tan]") == "Heavy Army Backpack - [Tan]" && Log::Untagged("Scrap {{{Steel}}}") == "Scrap");
	check("one has no count", Loot::Split("Stimpak").count.empty() && Loot::Split("...").name == "...");
	check("brackets of words stay", Loot::Split("Pipe (Rusty)").name == "Pipe (Rusty)" && Loot::Split("Pipe ()").name == "Pipe ()");
	check("a two line verb is one", Loot::Verb("UNLOCK\r[ADVANCED]") == "UNLOCK [ADVANCED]");
	check("a key loses its bracket", Loot::Key("E)") == "E" && Loot::Key("Space)") == "Space" && Loot::Key(")") == ")");
	Implant::State state;
	check("a module must be found to fit", !Implant::Fit(state, Implant::LIST[0], 2));
	const auto three = [](std::string_view a_name) { return a_name == "navigation" || a_name == "stealth" || a_name == "ammunition" ? 1 : -1; };
	state = Implant::Changed(state, three, 2);
	check("two slots take two modules", Implant::Used(state.fitted) == 2 && Implant::Used(state.found) == 3);
	check("navigation is compass and markers", (state.fitted & (Implant::kCompass | Implant::kMarkers)) == (Implant::kCompass | Implant::kMarkers));
	const auto swap = [](std::string_view a_name) { return a_name == "navigation" ? 0 : a_name == "ammunition" ? 1 : -1; };
	state = Implant::Changed(state, swap, 2);
	check("a removal frees its slot", state.fitted == (Implant::kStealth | Implant::kAmmoName | Implant::kMagazines) && !(state.found & Implant::kCompass));
	check("a swap trades places", Implant::Swap(state, 3, 1, 2) == false);  // navigation isn't found any more
	state.found |= Implant::LIST[0].gives;
	check("a swap fits the new one", Implant::Swap(state, 3, 1, 2) && state.fitted == (Implant::LIST[0].gives | Implant::LIST[3].gives));
	check("a full implant takes no more", !Implant::Swap(state, 0, 3, 2) && !Implant::Swap(state, 9, 0, 2) && Implant::Used(state.fitted) == 2);
	check("a module comes out", Implant::Swap(state, 1, 0, 2) && Implant::Used(state.fitted) == 1);
	check("no module is in the base set", (Implant::BASE & Implant::MODULES) == 0);
	check("long names are cut", Loot::Fit("abcdef", 5) == "abc.." && Loot::Fit("abc", 5) == "abc" && Loot::Fit("abc", 1) == "..");
	return failures;
}
