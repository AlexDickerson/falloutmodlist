#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <mutex>

// The maths of critical hits, without any game types.
namespace CriticalRule
{
	// The game makes a hit critical if luck / 100 >= roll. This changes the roll, from 0 to 1, so that the same comparison
	// means: luck * a_perLuck + a_extra percent >= roll. It works without the luck, which only the game knows.
	float RollAgainstLuck(float a_roll, float a_perLuck, float a_extra);

	struct Point
	{
		float x, y, z;
	};

	// How far a point is from the path of a shot. a_direction has length 1. Infinite for points behind the shooter.
	float DistanceToRay(const Point& a_point, const Point& a_origin, const Point& a_direction);

	// Things that last for some seconds, one for each key: who is suppressed, who was staggered. Room for 64. When that is
	// full, the one that ends first makes way.
	class Deadlines
	{
	public:
		bool  Start(std::uintptr_t a_key, float a_now, float a_seconds);  // or renews; true if the key had none running
		float Left(std::uintptr_t a_key, float a_now);                    // seconds, 0 if none
		void  Clear();

	private:
		struct Entry
		{
			std::uintptr_t key{ 0 };
			float          until{ 0.0f };
		};

		Entry* Find(std::uintptr_t a_key, float a_now);

		std::mutex            lock;
		std::array<Entry, 64> entries;
	};

	// Every pellet of a shotgun blast hits on its own. This gives those of one blast the same roll.
	class SharedRolls
	{
	public:
		// a_launched is when the pellet left the gun, on any clock in seconds. a_roll makes a new roll, from 0 to 1.
		template <class F>
		float Get(std::uint32_t a_shooter, std::uint32_t a_weapon, float a_launched, F a_roll)
		{
			const std::lock_guard guard(lock);
			if (const auto shot = Find(a_shooter, a_weapon, a_launched)) {
				return shot->roll;
			}
			shots[next] = { a_shooter, a_weapon, a_launched, a_roll(), true };
			const auto roll = shots[next].roll;
			next = (next + 1) % shots.size();
			return roll;
		}

	private:
		struct Shot
		{
			std::uint32_t shooter{ 0 };
			std::uint32_t weapon{ 0 };
			float         launched{ 0.0f };
			float         roll{ 0.0f };
			bool          used{ false };
		};

		const Shot* Find(std::uint32_t a_shooter, std::uint32_t a_weapon, float a_launched) const;

		std::mutex           lock;
		std::array<Shot, 32> shots;
		std::size_t          next{ 0 };
	};
}
