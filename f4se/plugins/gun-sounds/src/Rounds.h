#pragma once

// What each round does to the sound: its powder charge, how fast the bullet leaves and how big it is. Typical values,
// not taken from load data. Whether a round is slower than sound comes from GunNoise.esp, not from here.

#include "Shot.h"

#include <GunParts.h>

#include <algorithm>
#include <cmath>
#include <optional>
#include <string>
#include <string_view>

namespace Rounds
{
	// Each family of rounds is made from its own recording.
	enum class Family
	{
		kPistol,  // submachine guns too
		kBigHandgun,
		kRifle,
		kFullRifle,
		kFifty,
		kShotgun
	};
	inline constexpr std::size_t FAMILIES{ 6 };

	struct Entry
	{
		std::string_view ammo;  // editor ID
		Shot::Round      round;
		Family           family;
	};

	inline constexpr Entry ALL[]{
		{ "Munitions_Ammo22Caliber", { 1.7f, 1.1f, 5.7f, 12.0f }, Family::kPistol },
		{ "Munitions_Ammo32Caliber", { 3.0f, 0.8f, 7.9f, 12.0f }, Family::kPistol },
		{ "Ammo38Caliber", { 4.5f, 0.8f, 9.1f, 17.0f }, Family::kPistol },
		{ "Munitions_Ammo9mm", { 5.5f, 1.05f, 9.0f, 15.0f }, Family::kPistol },
		{ "Ammo45Caliber", { 6.0f, 0.75f, 11.5f, 17.0f }, Family::kPistol },
		{ "Munitions_Ammo455Caliber", { 6.0f, 0.6f, 11.5f, 20.0f }, Family::kPistol },
		{ "MAC_Ammo_46mm", { 6.5f, 2.0f, 4.6f, 13.0f }, Family::kPistol },
		{ "Munitions_Ammo57mm", { 6.5f, 2.0f, 5.7f, 21.0f }, Family::kPistol },
		{ "Munitions_Ammo762mmTokarev", { 7.0f, 1.35f, 7.8f, 14.0f }, Family::kPistol },
		{ "Munitions_Ammo4440Caliber", { 8.0f, 1.05f, 10.8f, 16.0f }, Family::kBigHandgun },
		{ "Ammo10mm", { 8.5f, 1.15f, 10.2f, 16.0f }, Family::kPistol },
		{ "Munitions_Ammo9x39mm", { 9.5f, 0.85f, 9.3f, 41.0f }, Family::kRifle },
		{ "Munitions_Ammo357Caliber", { 14.0f, 1.25f, 9.1f, 16.0f }, Family::kBigHandgun },
		{ "Munitions_Ammo410GaugeShell", { 14.0f, 1.1f, 7.6f, 7.6f }, Family::kShotgun },
		{ "Munitions_Ammo30Caliber", { 14.5f, 1.75f, 7.8f, 17.0f }, Family::kRifle },
		{ "IronMan_Ammo410GaugeSlug", { 15.0f, 1.5f, 10.0f, 13.0f }, Family::kShotgun },
		{ "Munitions_Ammo47mmCaseless", { 18.0f, 2.7f, 4.7f, 20.0f }, Family::kRifle },
		{ "MAC_Ammo_300BLK", { 19.0f, 0.9f, 7.8f, 35.0f }, Family::kRifle },
		{ "Ammo44", { 22.0f, 1.3f, 10.9f, 19.0f }, Family::kBigHandgun },
		{ "Munitions_Ammo20GaugeShell", { 22.0f, 1.15f, 7.6f, 7.6f }, Family::kShotgun },
		{ "Munitions_Ammo4GaugeShell", { 60.0f, 1.2f, 23.0f, 23.0f }, Family::kShotgun },  // the charge is a guess
		{ "Munitions_Ammo545mm", { 22.0f, 2.6f, 5.6f, 25.0f }, Family::kRifle },
		{ "Ammo5mm", { 25.0f, 2.6f, 5.0f, 20.0f }, Family::kRifle },
		{ "Ammo556", { 25.0f, 2.75f, 5.7f, 23.0f }, Family::kRifle },
		{ "Munitions_Ammo223Caliber", { 25.0f, 2.8f, 5.7f, 19.0f }, Family::kRifle },
		{ "DLC04_Ammo_HandmadeRound", { 25.0f, 2.1f, 7.9f, 27.0f }, Family::kRifle },
		{ "AmmoShotgunShell", { 27.0f, 1.17f, 8.4f, 8.4f }, Family::kShotgun },
		{ "Munitions_Ammo3030Caliber", { 31.0f, 2.1f, 7.8f, 25.0f }, Family::kFullRifle },
		{ "IronMan_Ammo12GaugeSlug", { 32.0f, 1.4f, 18.0f, 18.0f }, Family::kShotgun },
		{ "Munitions_Ammo127mm", { 32.0f, 1.3f, 12.7f, 22.0f }, Family::kBigHandgun },
		{ "Munitions_Ammo280Caliber", { 35.0f, 2.3f, 7.2f, 29.0f }, Family::kFullRifle },
		{ "Munitions_Ammo303Caliber", { 40.0f, 2.2f, 7.9f, 32.0f }, Family::kFullRifle },
		{ "Ammo308Caliber", { 43.0f, 2.5f, 7.8f, 29.0f }, Family::kFullRifle },
		{ "Munitions_Ammo762x54R", { 47.0f, 2.5f, 7.9f, 32.0f }, Family::kFullRifle },
		{ "Munitions_Ammo792mm", { 47.0f, 2.3f, 8.2f, 35.0f }, Family::kFullRifle },
		{ "DLC03_Ammo4570", { 50.0f, 1.6f, 11.6f, 23.0f }, Family::kFullRifle },
		{ "Munitions_Ammo3006Caliber", { 54.0f, 2.57f, 7.8f, 29.0f }, Family::kFullRifle },
		{ "Munitions_Ammo300Magnum", { 70.0f, 2.7f, 7.8f, 32.0f }, Family::kFullRifle },
		{ "MAC_Ammo_338lapua", { 92.0f, 2.65f, 8.6f, 42.0f }, Family::kFullRifle },
		{ "MAC_Ammo_338norma", { 90.0f, 2.45f, 8.6f, 44.0f }, Family::kFullRifle },
		{ "MAC_Ammo_408cheytac", { 130.0f, 2.6f, 10.4f, 53.0f }, Family::kFifty },
		{ "Ammo50Caliber", { 230.0f, 2.6f, 13.0f, 58.0f }, Family::kFifty },
		{ "Munitions_Ammo20mm", { 600.0f, 2.5f, 20.0f, 75.0f }, Family::kFifty }
	};

	// Null for energy weapons and rockets, which keep their own sound.
	inline const Entry* Lookup(std::string_view a_ammo)
	{
		const auto it = std::ranges::find(ALL, a_ammo, &Entry::ammo);
		return it != std::end(ALL) ? &*it : nullptr;
	}

	inline const Shot::Round* Find(std::string_view a_ammo)
	{
		const auto entry = Lookup(a_ammo);
		return entry ? &entry->round : nullptr;
	}

	// The sound page's rule, 0.6 dB for each doubling of the charge, carried across families. Against a .45's 6 grains.
	inline float FamilyLevel(float a_grains) { return 0.6f * std::log2(a_grains / 6.0f); }

	// Everything that can make two guns sound different.
	struct Key
	{
		std::string  ammo;
		int          barrel{ 0 };  // steps of 1 dB, each a quarter of a doubling of the length
		Shot::Muzzle muzzle{ Shot::Muzzle::kBare };
		bool         subsonic{ false };  // the loaded round, not the gun's usual one

		auto operator<=>(const Key&) const = default;
	};

	inline Key KeyOf(const GunParts::Gun& a_gun, bool a_subsonic)
	{
		constexpr float STEPS{ 4.0f };
		constexpr float MOST{ 1.25f };  // the sound stops changing there, see Shot::Make
		using enum GunParts::Device;
		return { a_gun.ammo, static_cast<int>(std::lround(std::clamp(std::log2(a_gun.Length()), -MOST, MOST) * STEPS)),
			a_gun.device == kCompensator ? Shot::Muzzle::kCompensator :
			a_gun.device == kBrake       ? Shot::Muzzle::kBrake :
			a_gun.device == kSuppressor  ? Shot::Muzzle::kSuppressor :
			                               Shot::Muzzle::kBare,
			a_subsonic };
	}

	// What Shot::Make needs. Nothing for a gun that keeps its own sound.
	inline std::optional<Shot::Gun> GunOf(const Key& a_key)
	{
		const auto round = Find(a_key.ammo);
		if (!round) {
			return std::nullopt;
		}
		Shot::Gun gun{ *round, std::exp2(static_cast<float>(a_key.barrel) / 4.0f), a_key.muzzle };
		if (a_key.subsonic) {
			gun.round.mach = std::min(gun.round.mach, 0.9f);
		}
		return gun;
	}
}
