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

	// The player being in a scene is no reason: ordinary play puts them in short ones, and each would end prone.
	struct Constraints
	{
		bool first, protectedView, grounded, swimming, armor, furniture, dead, blockedMenu;
		bool Allowed() const
		{
			return first && protectedView && grounded && !swimming && !armor && !furniture && !dead && !blockedMenu;
		}
	};

	// Relative to the camera's horizontal plane, in Havok units. Preserve lateral animation
	// but remove forward offsets from crouch, leaning and weapon animations.
	struct Offset
	{
		float x, y;
	};
	inline Offset BodyOffset(float dx, float dy, float height, float yaw, bool head)
	{
		const float sx = std::sin(yaw), cy = std::cos(yaw);
		const float side = head ? 0.f : std::clamp(dx * cy - dy * sx, -.30f, .30f);
		const float along = head ? 0.f : std::clamp(height - 1.15f, -1.50f, -.12f);
		return {side * cy + along * sx, -side * sx + along * cy};
	}

	// Limits for the human slot-1 compound, in Havok units. Permit small outward padding,
	// never a materially smaller footprint or an arbitrary replacement controller.
	constexpr float StockFoot = .9644f;
	constexpr float Padding = .050f;

	inline bool StockBounds(float radius, float minZ, float maxZ, float minX, float maxX, float minY, float maxY)
	{
		const auto side = [](float v) { return v >= .307f && v <= .3072f + Padding; };
		return std::abs(radius - .2572f) < .005f && minZ <= -.963f && minZ >= -StockFoot - Padding &&
			maxZ >= .963f && maxZ <= StockFoot + Padding && maxZ - minZ <= 2 * StockFoot + Padding &&
			side(-minX) && side(maxX) && side(-minY) && side(maxY);
	}

	inline int FootKey(float minZ)
	{
		// Quantize outward within the existing clearance query tolerance (.001).
		return std::clamp(static_cast<int>(std::ceil(-minZ * 1000.f)), 963, 1015);
	}

	// Store a displacement rather than a world position so player motion between sync and aim
	// does not leave the target at the previous frame's location.
	constexpr Offset ChestTarget(Offset origin, Offset eye, Offset body, float units)
	{
		return {(eye.x - origin.x + body.x) / units, (eye.y - origin.y + body.y) / units};
	}

	struct Recovery
	{
		float elapsed{};
		unsigned frames{}, quiet{};
		bool Done(float dt, bool synced, bool busy)
		{
			elapsed += std::clamp(dt, 0.f, .10f);
			++frames;
			quiet = synced && !busy ? quiet + 1 : 0;
			// A detached or suspended graph may never call the biped hook again.
			return !busy && (quiet >= 2 || elapsed >= .5f || frames >= 120);
		}
	};

	struct State
	{
		Phase phase{Phase::up};
		float amount{};
		bool stayDown{};
		float airborne{};

		// Entry needs firm support. Only an existing low pose can coast over a short drop.
		bool Supported(bool grounded, float dt)
		{
			if (grounded || !Low())
			{
				airborne = 0;
				return grounded;
			}
			airborne += std::max(0.f, dt);
			return airborne < .30f;
		}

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
			if (forced && !clear)
			{
				// A bump or a menu cannot justify growing through a ceiling.
				phase = Phase::prone;
				amount = 1;
				return;
			}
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

	// Place the head center at the measured prone eye height. Keep every other center unchanged.
	constexpr float BodyHeight(bool head, float unitsPerGameUnit)
	{
		return head ? 35.f * unitsPerGameUnit : .32f;
	}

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
