#include "Flash.h"

#include <bit>
#include <cstdio>
#include <sstream>
#include <vector>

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

	bool Near(float a_left, float a_right) { return std::abs(a_left - a_right) < 0.001f; }

	void TestTable()
	{
		std::istringstream file{
			"# a comment\n"
			"muzzle|gun.esp|000010|flash\r\n"
			"muzzle|gun.esp|000011|supp\n"
			"muzzle|gun.esp|000012|brake\n"
			"muzzle|absent.esp|000010|comp\n"
			"gun|gun.esp|000001|Ammo556|40|50\n"
			"barrel|gun.esp|000001|gun.esp|000020|25\n"
			"barrel|gun.esp|000001|gun.esp|zz|25\n"
			"muzzle|gun.esp|000013|banana\n"
			"nonsense\n"
		};
		GunParts::Table table;
		const auto      broken = table.Load(file, [](std::string_view a_plugin, std::uint32_t a_id) {
			return a_plugin == "gun.esp" ? 0x05000000u + a_id : 0u;
		});
		Check(broken == 3, "three lines are broken");
		Check(table.Guns() == 1 && table.Muzzles() == 3, "a plugin that isn't loaded is left out");
		Check(!table.Find(0x05000002, {}), "an unknown gun isn't found");

		const auto plain = table.Find(0x05000001, {});
		Check(plain && plain->device == GunParts::Device::kBare && Near(plain->Length(), 0.8f) && plain->ammo == "Ammo556", "the default build");

		const std::vector<std::uint32_t> parts{ 0x05000020, 0x05000010 };
		const auto                       built = table.Find(0x05000001, parts);
		Check(built && built->device == GunParts::Device::kFlashHider && Near(built->Length(), 0.5f), "a barrel and a flash hider");

		const std::vector<std::uint32_t> both{ 0x05000011, 0x05000012 };
		Check(table.Find(0x05000001, both)->device == GunParts::Device::kSuppressor, "a suppressor wins over a brake");
	}

	void TestLooks()
	{
		const Flash::Settings settings;
		const auto            look = [&](GunParts::Device a_device, float a_cm = 50.0f, std::string_view a_model = "Effects\\MuzMachineGun01.nif") {
			return Flash::LookOf({ "Ammo556", a_cm, 50.0f, a_device }, a_model, settings);
		};
		using enum GunParts::Device;
		Check(look(kBare) == Flash::Look{}, "a usual barrel without a device changes nothing");
		Check(look(kFlashHider).size < 0.5f && look(kFlashHider).light < 0.5f, "a flash hider hides the flash");
		Check(look(kSuppressor).size < look(kFlashHider).size, "a suppressor hides more");
		const auto brake = look(kBrake);
		Check(brake.size > 1.1f && brake.width == 1.0f && brake.length == 1.0f && brake.height == 1.0f, "a brake makes it bigger, not lopsided");
		Check(look(kCompensator).tilt > 0.0f, "a compensator sends it up");
		Check(look(kBare, 25.0f).size > 1.3f && look(kBare, 100.0f).size < 0.8f, "a short barrel has a bigger flash than a long one");
		Check(look(kBare, 1.0f).size <= 1.6f && look(kBare, 5000.0f).size >= 0.6f, "extreme barrels stay within bounds");
		Check(look(kSuppressor, 25.0f) == look(kSuppressor), "the barrel doesn't matter behind a suppressor");
		Check(look(kSuppressor, 50.0f, "Effects\\MuzMachineGunSupp.nif") == Flash::Look{}, "a flash made for a suppressor stays as it is");
		Check(look(kCompensator, 50.0f, "Effects\\T6MMuzzleBrake.nif").width == 1.0f, "a flash made for a brake keeps its shape");
		Check(Flash::IsPowder("Munitions_Ammo9mm") && !Flash::IsPowder("AmmoFusionCell") && !Flash::IsPowder("Ammo2mmEC"), "energy guns are left alone");
	}
}

int main()
{
	// A new flash inherits both gaps from a previous one with the same look.
	float mark = std::bit_cast<float>(3u);
	auto check = Flash::CheckOf(3, 1);
	const auto valid = [&] { return check == Flash::CheckOf(std::bit_cast<std::uint32_t>(mark), 1); };
	Check(valid(), "the previous flash had a valid look");
	Flash::ResetMark(mark, check);
	Check(!valid(), "a recycled flash must set its light again");
	mark = std::bit_cast<float>(3u);
	check = Flash::CheckOf(3, 1);
	Check(valid(), "the same look is cached again for later shots");
	TestTable();
	TestLooks();
	return failures;
}
