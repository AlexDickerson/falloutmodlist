#pragma once

// What doesn't need the game: which shapes are a laser beam, which key a setting means, and when to look at the gun again.

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <map>
#include <string>
#include <string_view>
#include <utility>

namespace Rules
{
	// The places in the MCM dropdowns.
	inline constexpr std::array<std::int32_t, 19> KEYS{
		0, 'B', 'F', 'G', 'H', 'K', 'L', 'N', 'O', 'P', 'U', 'V', 'X', 'Y', 'Z',
		0x14, 0xA4, 0xA2, 0xA0  // Caps Lock, left Alt, left Ctrl, left Shift
	};

	constexpr std::int32_t KeyCode(float a_place)
	{
		return a_place >= 0.0f && a_place < static_cast<float>(KEYS.size()) ? KEYS[static_cast<std::size_t>(a_place)] : 0;
	}

	// The beam and the dot. Nearly all guns use the base game's names. The lens, the case and the sights have others.
	constexpr bool IsBeam(std::string_view a_name)
	{
		constexpr std::array<std::string_view, 5> STARTS{ "LaserSightBeam", "LaserSightDot", "_LaserBeam", "_LaserDot", "BeamL:" };
		return std::ranges::any_of(STARTS, [&](std::string_view a_start) { return a_name.starts_with(a_start); });
	}

	// One author's guns have the beam as a plain cylinder. Its dot has the name of a night sight's, so it only counts
	// right next to such a beam.
	constexpr bool IsCylinderBeam(std::string_view a_name) { return a_name == "Cylinder.003_Cylinder.003_None"; }
	constexpr bool IsCylinderDot(std::string_view a_name) { return a_name == "TritiumDot019:0"; }

	constexpr bool IsDot(std::string_view a_name) { return a_name.starts_with("LaserSightDot") || a_name.starts_with("_LaserDot"); }

	// A camera sees a laser's spot as a small white hot middle in a faint glow of the laser's color. Our texture has that
	// shape. The color needs a little white in it, or the middle would stay flat however bright it gets.
	struct Color
	{
		float r, g, b;
	};

	constexpr Color DotColor(Color a_own)
	{
		constexpr float WHITE{ 0.12f };
		const float     most = std::max({ a_own.r, a_own.g, a_own.b });
		if (most <= 0.0f) {
			return { 1.0f, WHITE, WHITE };
		}
		// Squared, because the mods' reds lean to orange or pink and a laser has one pure color.
		const auto mix = [&](float a_part) { return a_part / most * (a_part / most) * (1.0f - WHITE) + WHITE; };
		return { mix(a_own.r), mix(a_own.g), mix(a_own.b) };
	}

	// Night vision is a filter over the picture (an image space modifier), and what sets one apart is its name: the goggles,
	// helmets and scopes on the list all have one of these in it. Thermal ones don't count, since they see heat and no laser.
	// The short fade after switching off has "Off" in its name.
	inline bool IsNightVision(std::string_view a_filter)
	{
		std::string name{ a_filter };
		std::ranges::transform(name, name.begin(), [](char a_letter) { return a_letter >= 'A' && a_letter <= 'Z' ? static_cast<char>(a_letter + ('a' - 'A')) : a_letter; });
		const auto has = [&](std::string_view a_part) { return name.find(a_part) != std::string::npos; };
		// Thermal sights whose filter is a renamed copy of the night vision one (SR2.esp, CombinedArmsNV.esp).
		constexpr std::array<std::string_view, 4> THERMAL{ "zd_scopenightvision_sr2", "zd_scopenightvision_akm", "zd_scopenightvision_akm1", "zd_scopenightvision_asvalexperimental" };
		if (std::ranges::find(THERMAL, name) != THERMAL.end()) {
			return false;
		}
		return !has("thermal") && !has("off") && (has("nightvision") || has("nvg") || has("_nv") || has("scopetargetingir"));
	}

	// What the player can pick. The first keeps the mod's own color.
	struct LaserColor
	{
		std::string_view name;
		Color            color;
	};

	inline constexpr std::array<LaserColor, 6> LASER_COLORS{ {
		{ "original", { 0.0f, 0.0f, 0.0f } },
		{ "red", { 1.0f, 0.05f, 0.02f } },
		{ "green", { 0.0f, 1.0f, 0.04f } },
		{ "blue", { 0.02f, 0.1f, 1.0f } },
		{ "purple", { 0.6f, 0.0f, 1.0f } },
		{ "infrared", { 1.5f, 1.5f, 1.5f } },
	} };

	// Only shows in night vision. White and brighter than the rest: goggles turn everything into their own color, and a
	// laser is the brightest thing in them.
	inline constexpr std::size_t INFRARED{ 5 };
	static_assert(LASER_COLORS[INFRARED].name == "infrared");

	// A line for each laser whose color was picked: "000183|SomeGun.esp=green". The number comes first because plugin names
	// can start with a bracket. What can't be read is dropped.
	using Picks = std::map<std::string, std::size_t, std::less<>>;

	inline Picks ReadPicks(std::string_view a_text)
	{
		Picks picks;
		while (!a_text.empty()) {
			const auto end = std::min(a_text.find('\n'), a_text.size());
			auto       line = a_text.substr(0, end);
			a_text.remove_prefix(std::min(end + 1, a_text.size()));
			if (line.ends_with('\r')) {
				line.remove_suffix(1);
			}
			const auto equals = line.rfind('=');
			if (equals == std::string_view::npos || equals == 0) {
				continue;
			}
			const auto color = std::ranges::find(LASER_COLORS, line.substr(equals + 1), &LaserColor::name);
			if (color != LASER_COLORS.begin() && color != LASER_COLORS.end()) {
				picks.insert_or_assign(std::string{ line.substr(0, equals) }, static_cast<std::size_t>(color - LASER_COLORS.begin()));
			}
		}
		return picks;
	}

	inline std::string WritePicks(const Picks& a_picks)
	{
		std::string text;
		for (const auto& [laser, color] : a_picks) {
			if (color != 0) {
				text.append(laser).append("=").append(LASER_COLORS[color].name).append("\n");
			}
		}
		return text;
	}

	// One key for two things: a tap, and holding it, which repeats. So the tap only counts once the key is let go.
	class TapOrHold
	{
	public:
		enum class Event
		{
			kNone,
			kTap,
			kHold
		};

		static constexpr float FIRST{ 0.5f }, NEXT{ 0.7f };

		Event Look(bool a_down, float a_seconds)
		{
			if (!a_down) {
				const bool tap = std::exchange(pressed, false) && next == FIRST;
				next = FIRST;
				return tap ? Event::kTap : Event::kNone;
			}
			if (!std::exchange(pressed, true)) {
				next = FIRST;
			}
			if (a_seconds < next) {
				return Event::kNone;
			}
			next += NEXT;
			return Event::kHold;
		}

	private:
		bool  pressed{ false };
		float next{ FIRST };
	};

	// The middle of our texture is a tenth of its width, so it can be brighter than the mods' textures, which are bright
	// nearly all over.
	inline constexpr float DOT_BRIGHTNESS{ 10.0f };
	inline constexpr float DOT_BRIGHTNESS_MOD_TEXTURE{ 4.0f };

	// How often the texture fits across the shape, which is ten centimeters wide on nearly every gun: that sets the dot's
	// size. Far away the shape shows only the middle of our texture, or the dot would be smaller than a pixel. The mods'
	// textures have no small middle, so they shrink more nearby and never grow. a_distance is in game units.
	constexpr float DotShrink(float a_distance, float a_size, bool a_ourTexture)
	{
		const float nearBy = a_ourTexture ? 1.0f : 2.5f;
		const float farAway = a_ourTexture ? 700.0f : 2600.0f;
		const float least = a_ourTexture ? 0.35f : 1.0f;
		return std::max(least, std::min(nearBy, farAway / std::max(a_distance, 1.0f)) / a_size);
	}

	// Night vision multiplies all light and turns the whole shape white. So the dot is dimmer there, and nearby it gets no
	// larger on the screen than it is at a_near. Matched in the game to West Tek's goggles at all three strengths.
	inline constexpr float NIGHT_DOT_BRIGHTNESS{ 3.0f };
	inline constexpr float NIGHT_DOT_NEAR{ 450.0f };

	constexpr float NightShrink(float a_shrink, float a_distance, float a_near)
	{
		return a_shrink * std::max(1.0f, a_near / std::max(a_distance, 1.0f));
	}

	struct Vector
	{
		float x, y, z;

		constexpr Vector operator+(Vector a_other) const { return { x + a_other.x, y + a_other.y, z + a_other.z }; }
		constexpr Vector operator-(Vector a_other) const { return { x - a_other.x, y - a_other.y, z - a_other.z }; }
		constexpr Vector operator*(float a_by) const { return { x * a_by, y * a_by, z * a_by }; }
		constexpr float  Dot(Vector a_other) const { return x * a_other.x + y * a_other.y + z * a_other.z; }
		constexpr Vector Cross(Vector a_other) const
		{
			return { y * a_other.z - z * a_other.y, z * a_other.x - x * a_other.z, x * a_other.y - y * a_other.x };
		}
	};

	// The turn from one direction to another. Only for a small correction: a beam that points elsewhere is left alone.
	class Turn
	{
	public:
		static constexpr float LIMIT{ 0.05f };  // sine of about 3 degrees

		Turn(Vector a_from, Vector a_to)
		{
			const auto length = std::sqrt(a_from.Dot(a_from) * a_to.Dot(a_to));
			if (length <= 0.0f) {
				return;
			}
			const auto sine = a_from.Cross(a_to) * (1.0f / length);
			cosine = a_from.Dot(a_to) / length;
			small = cosine > 0.0f && sine.Dot(sine) < LIMIT * LIMIT;
			axis = sine;
		}

		bool Small() const { return small; }

		Vector operator()(Vector a_vector) const
		{
			const auto once = axis.Cross(a_vector);
			return a_vector + once + axis.Cross(once) * (1.0f / (1.0f + cosine));
		}

	private:
		Vector axis{ 0.0f, 0.0f, 0.0f };  // as long as the sine of the angle
		float  cosine{ 1.0f };
		bool   small{ false };
	};

	// The game can rebuild a gun at any time, which brings its light and beam back to how the mod made them.
	class Recheck
	{
	public:
		static constexpr float SECONDS{ 0.25f };

		bool Due(float a_seconds, bool a_changed)
		{
			age += a_seconds;
			if (!a_changed && age < SECONDS) {
				return false;
			}
			age = 0.0f;
			return true;
		}

	private:
		float age{ 0.0f };
	};
}
