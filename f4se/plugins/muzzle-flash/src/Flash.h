#pragma once

// How the flash of a shot looks. No game code, so it is tested without the game.

#include <GunParts.h>

#include <algorithm>
#include <array>
#include <cctype>
#include <cstdint>
#include <cmath>
#include <string_view>

namespace Flash
{
	using GunParts::Device;

	inline std::uint32_t CheckOf(std::uint32_t a_index, std::uint32_t a_settings)
	{
		return (a_index * 0x9E3779B1u) ^ 0x4D5A464Cu ^ (a_settings << 20);
	}

	// CheckOf(0, settings) always has nonzero low bits, even after a settings change.
	inline void ResetMark(float& a_mark, std::uint32_t& a_check)
	{
		a_mark = 0.0f;
		a_check = 0;
	}

	struct Settings
	{
		struct Amount
		{
			float size{ 1.0f };
			float light{ 1.0f };
		};

		// In the order of GunParts::Device.
		std::array<Amount, 5> devices{ { { 1.0f, 1.0f }, { 0.45f, 0.35f }, { 0.9f, 0.9f }, { 1.0f, 1.1f }, { 0.12f, 0.05f } } };

		float barrel{ 0.8f };   // how much the barrel length counts, 0 for not at all
		bool  jets{ true };     // brakes and compensators send the flash where their ports point
		bool  everyone{ true };  // or only the player
	};

	// The flash as the gun's mod made it is size 1, light 1 and no change of shape.
	struct Look
	{
		float size{ 1.0f };
		float light{ 1.0f };  // brightness; how far it reaches goes with the square root
		float width{ 1.0f };
		float length{ 1.0f };
		float height{ 1.0f };
		float tilt{ 0.0f };  // degrees upward

		bool operator==(const Look&) const = default;
	};

	inline bool Contains(std::string_view a_text, std::string_view a_lowerCase)
	{
		return !std::ranges::search(a_text, a_lowerCase, [](char a_left, char a_right) {
			return std::tolower(static_cast<unsigned char>(a_left)) == a_right;
		}).empty();
	}

	// A longer barrel burns more of the powder before the bullet leaves.
	inline float BarrelFactor(float a_length, float a_strength)
	{
		constexpr float LEAST{ 0.6f };
		constexpr float MOST{ 1.6f };
		return a_length > 0.0f ? std::clamp(std::pow(a_length, -a_strength), LEAST, MOST) : 1.0f;
	}

	// These don't burn powder at the muzzle.
	inline bool IsPowder(std::string_view a_ammo)
	{
		constexpr std::string_view OTHERS[]{ "fusioncell", "plasma", "2mmec", "cryo", "gamma", "alien", "flamer", "fusioncore", "missile" };
		return std::ranges::none_of(OTHERS, [&](std::string_view a_other) { return Contains(a_ammo, a_other); });
	}

	// a_model is the flash model the shot already has. Some muzzle parts bring their own.
	inline Look LookOf(const GunParts::Gun& a_gun, std::string_view a_model, const Settings& a_settings)
	{
		if (a_gun.device == Device::kSuppressor && Contains(a_model, "supp")) {
			return {};  // its mod has already taken the flash away
		}
		const auto amount = a_settings.devices[static_cast<std::size_t>(a_gun.device)];
		const auto barrel = a_gun.device == Device::kSuppressor ? 1.0f : BarrelFactor(a_gun.Length(), a_settings.barrel);

		Look look;
		look.size = amount.size * barrel;
		look.light = amount.light * barrel;
		if (a_settings.jets && !Contains(a_model, "brake")) {
			if (a_gun.device == Device::kBrake) {
				look.width = 1.8f;
				look.length = 0.55f;
				look.height = 0.8f;
			} else if (a_gun.device == Device::kCompensator) {
				look.width = 0.8f;
				look.height = 1.3f;
				look.tilt = 35.0f;
			}
		}
		return look;
	}
}
