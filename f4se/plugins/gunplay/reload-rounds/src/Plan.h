#pragma once

#include <algorithm>
#include <array>
#include <cstddef>
#include <optional>
#include <string_view>

// Where to rewind the Model 1895's partial reload so that it shows the rounds that are missing. Knows nothing about the
// game, so it is tested without it. Times are seconds in the gun mod's own animation, measured from its files.
namespace Plan
{
	inline bool IsPlayerGraph(std::string_view a_name)
	{
		const auto lower = [](char a_c) { return a_c >= 'A' && a_c <= 'Z' ? static_cast<char>(a_c + 32) : a_c; };
		return std::ranges::equal(a_name, std::string_view{ "RootBehavior.hkb" }, {}, lower, lower);
	}

	struct Loop
	{
		float lasts;  // the animation's length, which tells it from another magazine's and from a replaced file
		float from;   // once it has played this far,
		float to;     // it goes on from here
		float blend;  // seconds over which the body moves to the new pose
	};

	// One loading puts in two rounds. Only the standard magazine (8 rounds) loads in pairs: the extended ones (10 and 12)
	// swap the whole box and the stripper clip (6) is one push, so their animations have nothing to repeat.
	inline constexpr std::array LOOPS{ Loop{ 3.367f, 2.05f, 0.95f, 0.30f } };

	// The bones that are rounds. They jump to their new place; blended, they would fly there.
	inline bool IsRound(std::string_view a_bone)
	{
		return a_bone == "WeaponMagazineChild1" || a_bone == "WeaponOptics1";
	}

	// The loop of an animation this long, if it has one. Anything else plays as its author made it.
	inline const Loop* Find(float a_duration)
	{
		for (const auto& loop : LOOPS) {
			if (a_duration > loop.lasts - 0.02f && a_duration < loop.lasts + 0.02f) {
				return &loop;
			}
		}
		return nullptr;
	}

	// How often the loading plays again. An odd number of rounds shows one too many.
	inline int Again(int a_missing)
	{
		return a_missing > 2 ? (a_missing - 1) / 2 : 0;
	}

	// One animation from start to end.
	class Run
	{
	public:
		// Keep last so only a restart of this clip can arm it again.
		void Cancel()
		{
			cancelled = true;
			left = jumps = 0;
		}

		// Before the game moves the animation on by a_delta. Returns the time it should go on from, if it is to jump.
		std::optional<float> Update(float a_duration, int a_missing, float a_time, float a_delta)
		{
			if (a_time < last - 0.001f) {
				*this = {};  // it started over
			}
			last = a_time;
			if (cancelled) {
				return std::nullopt;
			}
			since += a_delta;
			const auto found = Find(a_duration);
			if (!found || a_time < found->from) {
				return std::nullopt;
			}
			if (!loop) {
				// Counted once, the first time round. Too far past: the plugin met this animation late.
				loop = found;
				left = a_time > found->from + 0.25f ? 0 : Again(a_missing);
			}
			if (left <= 0) {
				return std::nullopt;
			}
			--left;
			++jumps;
			last = loop->to;
			since = a_delta;
			return loop->to;
		}

		int Jumps() const { return jumps; }

		// How much of the new pose to show, from 0 to 1.
		float Weight() const
		{
			if (jumps == 0 || since >= loop->blend) {
				return 1.0f;
			}
			const float share = since / loop->blend;
			return share * share * (3.0f - 2.0f * share);
		}

	private:
		const Loop* loop{ nullptr };
		float       last{ 0.0f };
		float       since{ 0.0f };
		int         left{ 0 };
		int         jumps{ 0 };
		bool        cancelled{ false };
	};
}
