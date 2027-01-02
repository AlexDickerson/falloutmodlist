#include "Rule.h"

#include <algorithm>
#include <cmath>
#include <limits>

namespace CriticalRule
{
	float RollAgainstLuck(float a_roll, float a_perLuck, float a_extra)
	{
		constexpr float always = -1.0e6f;
		constexpr float never = 1.0e6f;

		const auto missing = a_roll - a_extra / 100.0f;  // what luck still has to cover
		return a_perLuck > 0.0f ? missing / a_perLuck : missing < 0.0f ? always : never;
	}

	float DistanceToRay(const Point& a_point, const Point& a_origin, const Point& a_direction)
	{
		const Point offset{ a_point.x - a_origin.x, a_point.y - a_origin.y, a_point.z - a_origin.z };
		const auto  along = offset.x * a_direction.x + offset.y * a_direction.y + offset.z * a_direction.z;
		if (along <= 0.0f) {
			return std::numeric_limits<float>::infinity();
		}
		return std::hypot(offset.x - along * a_direction.x, offset.y - along * a_direction.y, offset.z - along * a_direction.z);
	}

	bool Deadlines::Start(std::uintptr_t a_key, float a_now, float a_seconds)
	{
		const std::lock_guard guard(lock);
		const auto            old = Find(a_key, a_now);
		auto&                 entry = old ? *old : *std::ranges::min_element(entries, {}, &Entry::until);
		entry = { a_key, a_now + a_seconds };
		return !old;
	}

	float Deadlines::Left(std::uintptr_t a_key, float a_now)
	{
		const std::lock_guard guard(lock);
		const auto            entry = Find(a_key, a_now);
		return entry ? entry->until - a_now : 0.0f;
	}

	void Deadlines::Clear()
	{
		const std::lock_guard guard(lock);
		entries.fill({});
	}

	Deadlines::Entry* Deadlines::Find(std::uintptr_t a_key, float a_now)
	{
		const auto found = std::ranges::find_if(entries, [&](const Entry& a_entry) { return a_entry.key == a_key && a_entry.until > a_now; });
		return a_key && found != entries.end() ? &*found : nullptr;
	}

	const SharedRolls::Shot* SharedRolls::Find(std::uint32_t a_shooter, std::uint32_t a_weapon, float a_launched) const
	{
		// Pellets of one blast differ by a frame at most. The fastest automatic shotguns fire every 0.15 seconds or so.
		constexpr float sameBlast = 0.07f;
		const auto      found = std::ranges::find_if(shots, [&](const Shot& a_shot) {
			return a_shot.used && a_shot.shooter == a_shooter && a_shot.weapon == a_weapon && std::abs(a_shot.launched - a_launched) < sameBlast;
		});
		return found != shots.end() ? &*found : nullptr;
	}
}
