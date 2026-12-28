#pragma once

#include <array>
#include <cstddef>
#include <optional>
#include <string_view>

// Where to cut one gun's partial reload so that it shows the rounds that are missing. Knows nothing about the game, so it
// is tested without it. Times are seconds in the gun mod's own animation, measured from its files.
namespace Plan
{
	enum class Gun
	{
		kNone,
		kSKS,        // one press pushes about six rounds off a stripper clip
		kWinchester  // Model 1895: one loading puts in two rounds
	};

	struct Cut
	{
		float from;        // once the animation has played this far,
		float to;          // it goes on from here
		float blend;       // seconds over which the body moves to the new pose
		bool  keepRounds;  // the rounds stay as deep as they were pushed
	};

	inline constexpr std::array<std::string_view, 5> SKS_ROUNDS{ "WeaponMagazineChild1", "WeaponMagazineChild2",
		"WeaponMagazineChild3", "WeaponMagazineChild4", "WeaponMagazineChild5" };
	inline constexpr std::array<std::string_view, 2> WINCHESTER_ROUNDS{ "WeaponMagazineChild1", "WeaponOptics1" };

	// The bones that are rounds. They jump to their new place; blended, they would fly there.
	inline bool IsRound(Gun a_gun, std::string_view a_bone)
	{
		const auto in = [a_bone](const auto& a_names) {
			for (const auto name : a_names) {
				if (name == a_bone) {
					return true;
				}
			}
			return false;
		};
		return a_gun == Gun::kSKS ? in(SKS_ROUNDS) : a_gun == Gun::kWinchester && in(WINCHESTER_ROUNDS);
	}

	// a_duration tells the standard magazine's animation from those of other magazines, and from a replaced file.
	// Anything else plays as its author made it.
	inline std::optional<Cut> Choose(Gun a_gun, float a_duration, int a_missing)
	{
		const auto lasts = [a_duration](float a_seconds) { return a_duration > a_seconds - 0.02f && a_duration < a_seconds + 0.02f; };
		if (a_gun == Gun::kSKS && lasts(5.0f)) {
			// When the push has gone 1 to 5 rounds deep. With six or more missing, the whole push plays.
			constexpr std::array STOP{ 2.79f, 2.83f, 2.87f, 2.907f, 2.943f };
			if (a_missing >= 1 && a_missing <= static_cast<int>(STOP.size())) {
				return Cut{ STOP[a_missing - 1], 3.60f, 0.22f, true };
			}
		}
		// Two more when three or four are missing, so an odd number shows one round too many.
		if (a_gun == Gun::kWinchester && lasts(3.367f) && a_missing >= 3) {
			return Cut{ 2.05f, 0.95f, 0.30f, false };
		}
		return std::nullopt;
	}

	// One animation from start to end, which is cut at most once.
	class Run
	{
	public:
		// Before the game moves the animation on by a_delta. Returns the time it should go on from, if it is to jump.
		std::optional<float> Update(Gun a_gun, float a_duration, int a_missing, float a_time, float a_delta)
		{
			if (a_time < last - 0.001f) {
				*this = {};  // it started over
			}
			last = a_time;
			if (cut) {
				since += a_delta;
				return std::nullopt;
			}
			const auto next = decided ? std::nullopt : Choose(a_gun, a_duration, a_missing);
			if (!next || a_time < next->from) {
				return std::nullopt;
			}
			decided = true;
			// Too far past: the plugin met this animation late, so it is left alone.
			if (a_time > next->from + 0.25f) {
				return std::nullopt;
			}
			cut = next;
			last = next->to;
			since = a_delta;
			return next->to;
		}

		const std::optional<Cut>& Done() const { return cut; }

		// How much of the new pose to show, from 0 to 1.
		float Weight() const
		{
			if (!cut || since >= cut->blend) {
				return 1.0f;
			}
			const float share = since / cut->blend;
			return share * share * (3.0f - 2.0f * share);
		}

	private:
		std::optional<Cut> cut;
		float              last{ 0.0f };
		float              since{ 0.0f };
		bool               decided{ false };
	};
}
