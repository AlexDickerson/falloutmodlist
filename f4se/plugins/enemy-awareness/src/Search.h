#pragma once

#include <algorithm>
#include <cstdint>
#include <unordered_map>

// When a group that lost the player should be sent back to where it last knew them to be. Times are the game's combat
// clock in seconds.
class Search
{
public:
	using Key = std::uintptr_t;

	static constexpr float INTERVAL{ 15.0f };

	float seconds{ 0.0f };  // how long after the last detection, 0 for never

	void Clear() { groups.clear(); }

	// Whether any group detected the player lately enough to be still looking for them.
	bool IsActive(float a_now) const
	{
		return std::ranges::any_of(groups, [&](const auto& a_entry) {
			return a_now >= a_entry.second.lastDetected && a_now - a_entry.second.lastDetected <= seconds;
		});
	}

	// One member's regular look for the player. True if the group should go back now.
	bool Look(Key a_group, bool a_detected, float a_now)
	{
		if (a_detected) {
			groups[a_group] = { a_now, a_now };
			return false;
		}
		const auto it = groups.find(a_group);
		if (it == groups.end()) {
			return false;
		}
		if (a_now - it->second.lastDetected > seconds) {
			groups.erase(it);
			return false;
		}
		if (a_now - it->second.lastSent < INTERVAL) {
			return false;
		}
		it->second.lastSent = a_now;
		return true;
	}

private:
	struct Group
	{
		float lastDetected{ 0.0f };
		float lastSent{ 0.0f };
	};

	std::unordered_map<Key, Group> groups;
};
