#include "FireRate.h"
#include "Text.h"
#include "Wording.h"

#include <ModCredits.h>

#include <cstdio>
#include <sstream>

int main()
{
	int        failures = 0;
	const auto expect = [&](const std::string& a_input, const std::string& a_text, const std::string& a_expected) {
		if (a_text != a_expected) {
			std::printf("FAILED: \"%s\" gave \"%s\", not \"%s\"\n", a_input.c_str(), a_text.c_str(), a_expected.c_str());
			++failures;
		}
	};
	const auto armor = [&](float a_pierce, const std::string& a_expected) {
		expect(std::to_string(a_pierce), ArmorText(a_pierce), a_expected);
	};
	const auto reword = [&](const std::string& a_text, const std::string& a_expected) {
		expect(a_text, Wording::Reword(a_text), a_expected);
	};
	const auto keep = [&](const std::string& a_text) {
		reword(a_text, a_text);
	};

	armor(0.0f, "");
	armor(25.0f, "-25");
	armor(7.5f, "-7.5");
	armor(-10.0f, "");

	expect("description", WithAuthor("Better focus.", "FafnyB"), "Better focus.\nBy FafnyB");
	expect("line at the end", WithAuthor("Better focus.\r\n", "FafnyB"), "Better focus.\nBy FafnyB");
	expect("no description", WithAuthor("", "FafnyB"), "By FafnyB");

	const auto nothing = [&](const std::string& a_name, bool a_expected) {
		expect(a_name, MeansNothing(a_name) ? "nothing" : "a part", a_expected ? "nothing" : "a part");
	};
	nothing("None", true);
	nothing("[Rail] None", true);
	nothing("[Lower Rail] None ", true);
	nothing("No Muzzle", true);
	nothing("no sights", true);
	nothing("", false);
	nothing("[Rail", false);
	nothing("No. 4 Scope", false);
	nothing("No 4 Scope", false);
	nothing("Nonesuch Grip", false);
	nothing("Noveske Muzzle Brake", false);
	nothing("Semi", false);

	// Texts of the base game and of the mods in the list.
	reword("DMG Resist", "DMG Threshold");
	reword("Damage Resistance", "Damage Threshold");
	reword("Adds Damage and Energy Resistance.", "Adds Damage and Energy Threshold.");
	reword("You now have +20 Damage Resistance.", "You now have +20 Damage Threshold.");
	reword("+15 Damage Resist for 1 hour.", "+15 Damage Threshold for 1 hour.");
	reword("Increases Damage & Energy Resistance.", "Increases Damage & Energy Threshold.");
	reword("Slightly increased physical damage resistance.", "Slightly increased physical damage threshold.");
	reword("Grants increasing energy and damage resistance the lower your health (up to +35).", "Grants increasing energy and damage threshold the lower your health (up to +35).");
	reword("view a target's damage resistances when", "view a target's damage thresholds when");
	reword("a bonus to all damage resistance types!", "a bonus to all damage threshold types!");
	reword("Better energy-resistance.", "Better energy threshold.");
	reword("Increases physical and electrical damage resistance.", "Increases physical and electrical damage threshold.");
	reword("Cryo Resist", "Cryo Threshold");
	reword("ENERGY RESISTANCE", "ENERGY THRESHOLD");
	reword("+10 Energy Resistance, +10 Damage Resistance", "+10 Energy Threshold, +10 Damage Threshold");

	// Radiation and poison keep the old word.
	reword("Better Stealth, Damage and Poison Resistance.", "Better Stealth, Damage Threshold and Poison Resistance.");
	reword("Better Damage, Radiation and Energy Resistance.", "Better Damage and Energy Threshold and Radiation Resistance.");
	reword("+1 Perception. Greatly improved Damage, Energy, and Radiation Resistence.", "+1 Perception. Greatly improved Damage and Energy Threshold and Radiation Resistence.");
	reword("Increased physical and radiation resistance.", "Increased physical threshold and radiation resistance.");

	reword("+100 DR while in ADS and +150 DR while reloading.", "+100 DT while in ADS and +150 DT while reloading.");
	keep("Specter DR sight");
	keep("Increases Radiation Resistance.");
	keep("+25 Rad Resist for 1 hour.");
	keep("Poison Resist");
	keep("Rad Resistant");
	keep("Resistance is futile!");
	keep("Resist Energy");
	keep("Your companion resists more damage in combat");
	keep("an operator's resistance to flinch");
	keep("Use an Armor Workbench to modify your armor and increase its resistances.");
	keep("EnchBot_DamageResist");
	keep("");

	// A load order with a full plugin at 1A, a light one at FE 012 and one that isn't loaded.
	std::istringstream file{ "# comment\n"
							 "Full.esp|*|Full Mod|Someone, Someone Else|Someone and others\r\n"
							 "Light.esl|*|Light Mod|Niero|Niero\n"
							 "Light.esl|80A|Another Mod|EvTital|EvTital\n"
							 "Full.esp|17000-17FFF|Merged Mod|First|First\n"
							 "Full.esp|18000-18FFF|Second Mod|Second|Second\n"
							 "Full.esp|17005|One Gun|Third|Third\n"
							 "Full.esp|19FFF-19000|Backwards|Nobody|Nobody\n"
							 "Missing.esp|*|Missing Mod|Nobody|Nobody\n"
							 "Broken.esp|xyz|Broken|Nobody|Nobody\n"
							 "Broken.esp|*|No author\n" };
	ModCredits::Table  credits;
	const auto         found = credits.Load(file, [](const std::string& a_plugin) -> std::optional<std::uint32_t> {
		return a_plugin == "Full.esp" ? std::optional{ 0x1A000000u } : a_plugin == "Light.esl" ? std::optional{ 0xFE012000u } : std::nullopt;
	});
	const auto credit = [&](std::uint32_t a_formID, const std::string& a_expected) {
		const auto entry = credits.Find(a_formID);
		expect(std::format("{:08X}", a_formID), entry ? entry->mod + "/" + entry->shortAuthor : "", a_expected);
	};
	expect("plugins found", std::to_string(found), "2");
	credit(0x1A00080A, "Full Mod/Someone and others");
	credit(0x1AFFFFFF, "Full Mod/Someone and others");
	credit(0x1A016FFF, "Full Mod/Someone and others");
	credit(0x1A017000, "Merged Mod/First");
	credit(0x1A017FFF, "Merged Mod/First");
	credit(0x1A017005, "One Gun/Third");
	credit(0x1A018000, "Second Mod/Second");
	credit(0x1A019000, "Full Mod/Someone and others");
	credit(0xFE012801, "Light Mod/Niero");
	credit(0xFE01280A, "Another Mod/EvTital");
	credit(0xFE013801, "");  // the next light plugin
	credit(0x0004D00C, "");  // the base game
	credit(0xFF000ABC, "");  // made while playing

	std::istringstream rates{ "# comment\n"
							  "Full.esp|80A|7.5\r\n"
							  "Light.esl|80A|8.88\n"
							  "Missing.esp|80A|1\n"
							  "Full.esp|80B|fast\n"
							  "Full.esp|80C|0\n"
							  "Full.esp|80D\n" };
	FireRate::Table    fireRates;
	fireRates.Load(rates, [](const std::string& a_plugin) -> std::optional<std::uint32_t> {
		return a_plugin == "Full.esp" ? std::optional{ 0x1A000000u } : a_plugin == "Light.esl" ? std::optional{ 0xFE012000u } : std::nullopt;
	});
	const auto rate = [&](std::uint32_t a_formID, float a_speed, const std::string& a_expected) {
		expect(std::format("rounds per minute of {:08X}", a_formID), std::format("{:.0f}", 60.0f * a_speed * fireRates.Of(a_formID)), a_expected);
	};
	expect("guns with a fire rate", std::to_string(fireRates.Size()), "2");
	rate(0x1A00080A, 1.5f, "675");
	rate(0xFE01280A, 1.76f, "938");
	rate(0x1A00080B, 1.5f, "818");  // not in the table, so the standard animation

	std::istringstream list{ "# comment\n"
							 "Full.esp|80A|A gun\r\n"
							 "Light.esl|00080A|Another gun\n"
							 "Missing.esp|80B|Not loaded\n"
							 "Full.esp|gun|Broken\n"
							 "Full.esp\n" };
	FireRate::AutomaticGuns automatic;
	automatic.Load(list, [](const std::string& a_plugin) -> std::optional<std::uint32_t> {
		return a_plugin == "Full.esp" ? std::optional{ 0x1A000000u } : a_plugin == "Light.esl" ? std::optional{ 0xFE012000u } : std::nullopt;
	});
	expect("automatic guns", std::to_string(automatic.Size()), "2");
	expect("automatic in a full plugin", automatic.Contains(0x1A00080A) ? "yes" : "no", "yes");
	expect("automatic in a light plugin", automatic.Contains(0xFE01280A) ? "yes" : "no", "yes");
	expect("semi-auto only", automatic.Contains(0x1A00080B) ? "yes" : "no", "no");

	return failures;
}
