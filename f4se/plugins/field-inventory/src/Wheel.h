#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <numbers>

// Where the mouse points on the radial menu. No game code in here, so it is tested without the game.
namespace Wheel
{
	// Clockwise from the top.
	enum Slice : std::int32_t
	{
		kNone = -1,
		kPrimary2,
		kSidearm,
		kMelee,
		kStimpak,
		kGrenade,
		kPrimary1,
		kCount
	};

	// The place in Slots::KINDS that a slice stands for. The Stimpak has none.
	inline constexpr std::array<std::int32_t, kCount> SLOTS{ 1, 2, 3, -1, 4, 0 };

	class Pointer
	{
	public:
		void Reset() { *this = {}; }

		// Mouse counts, right and down. The pointer can't leave the wheel, so turning back answers at once.
		void Move(float a_right, float a_down)
		{
			x += a_right;
			y += a_down;
			if (const float far = std::hypot(x, y); far > REACH) {
				x *= REACH / far;
				y *= REACH / far;
			}
			if (std::hypot(x, y) < DEAD) {
				return;  // near the middle the last slice stays chosen
			}
			const float turn = std::atan2(x, -y) / (2.0F * std::numbers::pi_v<float>);  // 0 at the top, clockwise
			const auto  part = static_cast<std::int32_t>(std::floor(turn * COUNT + 0.5F));  // from -3 to 3
			chosen = static_cast<Slice>((part + kCount) % kCount);
		}

		Slice Chosen() const { return chosen; }

	private:
		static constexpr float COUNT{ 6.0F };
		static_assert(kCount == 6);
		static constexpr float REACH{ 120.0F };
		static constexpr float DEAD{ 40.0F };

		float x{ 0.0F };
		float y{ 0.0F };
		Slice chosen{ kNone };
	};
}
