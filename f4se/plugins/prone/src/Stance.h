#pragma once

#include <algorithm>
#include <array>
#include <cmath>

namespace Stance
{
	enum class Action
	{
		none,
		toggle,
		crouch,
		jump
	};
	enum class Phase
	{
		up,
		entering,
		prone,
		rising,
		restoring
	};

	struct Constraints
	{
		bool first, protectedView, grounded, swimming, armor, furniture, scene, dead, blockedMenu;
		bool Allowed() const
		{
			return first && protectedView && grounded && !swimming && !armor && !furniture && !scene && !dead && !blockedMenu;
		}
	};

	struct State
	{
		Phase phase{Phase::up};
		float amount{};
		bool stayDown{};

		bool Locked() const { return phase != Phase::up; }
		bool Low() const { return Locked() && phase != Phase::restoring; }

		void Enter(bool sneaking)
		{
			phase = Phase::entering;
			stayDown = sneaking;
		}

		void Advance(float dt, Action request, bool clear, bool forced)
		{
			if (!Low())
				return;
			if (forced)
			{
				phase = Phase::restoring;
				amount = 0;
				stayDown = true;
				return;
			}
			if (!clear && phase == Phase::rising)
				phase = Phase::entering;
			if (clear && request != Action::none)
			{
				if (request != Action::toggle)
					stayDown = request == Action::crouch;
				phase = Phase::rising;
			}
			const float step = std::clamp(dt, 0.0f, 0.1f) / 0.35f;
			if (phase == Phase::rising)
			{
				amount = std::max(0.0f, amount - step);
				if (amount == 0)
					phase = Phase::restoring;
			}
			else
			{
				amount = std::min(1.0f, amount + step);
				if (amount == 1)
					phase = Phase::prone;
			}
		}

		float Ease() const { return amount * amount * (3 - 2 * amount); }
	};

	// Keyboard virtual keys in MCM order.
	inline constexpr std::array<unsigned, 7> keys{0, 'Y', 'X', 'Z', 0x71, 0x72, 0x73};
	constexpr unsigned Key(unsigned index)
	{
		return index < keys.size() ? keys[index] : 0;
	}
	constexpr float Blend(float normal, float low, float amount)
	{
		return normal + (low - normal) * amount;
	}
}
