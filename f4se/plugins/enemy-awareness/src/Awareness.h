#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <optional>
#include <unordered_map>
#include <utility>
#include <vector>

struct Point
{
	float x{ 0.0f };
	float y{ 0.0f };
	float z{ 0.0f };

	float DistanceTo(const Point& a_other) const { return std::hypot(x - a_other.x, y - a_other.y, z - a_other.z); }

	friend bool operator==(const Point&, const Point&) = default;
};

// What each enemy knows about where the player is. Times are the game's combat clock in seconds, distances are game
// units (about 70 to a meter). Enemies are told apart by a key that is unique while they are in combat.
class Awareness
{
public:
	using Key = std::uintptr_t;

	struct Settings
	{
		float trackSeconds{ 2.0f };     // how long an enemy still follows the player after losing sight
		float trackDistance{ 256.0f };  // and how far the player can get before that ends early
		float shoutDelay{ 1.5f };
		float shoutRepeat{ 5.0f };
		float shoutRange{ 2100.0f };
	};

	enum class Source
	{
		kNone,
		kDetected,
		kNoise,
		kTold,
		kGuess  // worked out from where the player was seen last
	};

	struct Report
	{
		Key           enemy{ 0 };
		Key           group{ 0 };
		std::uint32_t formID{ 0 };
		Point         position;  // of the enemy
	};

	struct Belief
	{
		Point  position;
		float  time{ 0.0f };
		Source source{ Source::kNone };
		Point  heading;  // how the player moved when last seen, units per second. Zero if unknown
	};

	// A shot or another noise, where it really was.
	struct Noise
	{
		Point place;
		float time{ 0.0f };
	};

	struct Member
	{
		Report               report;
		Belief               belief;
		Belief               sighting;  // the last one that somebody really saw, also when the belief is a guess by now
		bool                 following{ false };
		std::optional<Noise> noise;  // the latest
	};

	struct Shout
	{
		Key           enemy{ 0 };
		std::uint32_t formID{ 0 };
	};

	Settings settings;

	void Clear()
	{
		enemies.clear();
		echoes.clear();
	}

	// An enemy's regular look for the player. True if it has just started or stopped following the player.
	bool Look(const Report& a_report, bool a_detected, const Point& a_player, float a_now)
	{
		auto& enemy = Refresh(a_report, a_now);
		if (a_detected) {
			if (!enemy.lastDetected || a_now - *enemy.lastDetected > settings.shoutRepeat) {
				enemy.nextShout = a_now + settings.shoutDelay;
				enemy.isRepeat = false;
			}
			enemy.lastDetected = a_now;
			enemy.detectedAt = a_player;
		}
		if (IsFollowing(enemy, a_player, a_now)) {
			enemy.belief = enemy.sighting = { a_player, a_now, Source::kDetected, Heading(enemy.belief, a_player, a_now) };
			return !std::exchange(enemy.following, true);
		}
		return std::exchange(enemy.following, false);
	}

	// A noise or a shot gives a place, but no sight of the player.
	// a_place is what the enemy makes of it, a_source where it really was.
	void Hear(const Report& a_report, const Point& a_place, float a_now, const Point& a_source)
	{
		auto& enemy = Refresh(a_report, a_now);
		enemy.noise = { a_source, a_now };
		if (!enemy.following) {
			enemy.belief = { a_place, a_now, Source::kNoise, {} };
		}
	}

	bool Knows(Key a_enemy) const { return enemies.contains(a_enemy); }

	// Whether this enemy may use the player's real position.
	bool IsFollowing(Key a_enemy, const Point& a_player, float a_now) const
	{
		const auto it = enemies.find(a_enemy);
		return it != enemies.end() && IsFollowing(it->second, a_player, a_now);
	}

	// Where this enemy thinks the player is. Empty if it has no idea.
	std::optional<Belief> BeliefOf(Key a_enemy) const
	{
		const auto it = enemies.find(a_enemy);
		if (it == enemies.end() || it->second.belief.source == Source::kNone) {
			return std::nullopt;
		}
		return it->second.belief;
	}

	// Where an enemy that has no idea should head: to the nearest one in its group that does.
	std::optional<Point> AllyInTheKnow(Key a_enemy) const
	{
		const auto self = enemies.find(a_enemy);
		if (self == enemies.end()) {
			return std::nullopt;
		}
		std::optional<Point> nearest;
		for (const auto& [key, other] : enemies) {
			if (key != a_enemy && other.report.group == self->second.report.group && other.belief.source != Source::kNone &&
				(!nearest || Distance(self->second, other.report.position) < Distance(self->second, *nearest))) {
				nearest = other.report.position;
			}
		}
		return nearest;
	}

	// The enemies whose shout is due.
	std::vector<Shout> TakeShouts(float a_now)
	{
		std::vector<Shout> due;
		for (auto& [key, enemy] : enemies) {
			if (enemy.nextShout && a_now >= *enemy.nextShout) {
				enemy.nextShout.reset();
				// Right after spotting the player it shouts even if they got away, and then only while it follows them.
				if (enemy.following || !enemy.isRepeat) {
					due.push_back({ key, enemy.report.formID });
				}
				if (enemy.following) {
					enemy.nextShout = a_now + settings.shoutRepeat;
					enemy.isRepeat = true;
				}
			}
		}
		return due;
	}

	// Tells everyone near the shouter, who learns the place the shouter knows and nothing newer. Returns who learned it.
	// Enemies that the shout brings into the fight learn it when they join.
	std::vector<std::uint32_t> Tell(Key a_shouter, float a_now)
	{
		std::vector<std::uint32_t> told;
		const auto                 shouter = enemies.find(a_shouter);
		if (shouter == enemies.end() || shouter->second.belief.source == Source::kNone) {
			return told;
		}
		const auto& from = shouter->second;
		echoes.push_back({ from.report, from.belief, a_now });
		for (auto& [key, enemy] : enemies) {
			if (key != a_shouter && enemy.report.group == from.report.group && !enemy.following &&
				(enemy.belief.source == Source::kNone || enemy.belief.time < from.belief.time) &&
				Distance(enemy, from.report.position) <= settings.shoutRange) {
				enemy.belief = enemy.sighting = { from.belief.position, from.belief.time, Source::kTold, from.belief.heading };
				told.push_back(enemy.report.formID);
			}
		}
		return told;
	}

	// Where enemies think the player is, once none of them follows the player any more. Only what they saw counts.
	std::optional<Point> LastSeen(const Point& a_player, float a_now) const
	{
		std::optional<Belief> newest;
		for (const auto& [key, enemy] : enemies) {
			if (IsFollowing(enemy, a_player, a_now)) {
				return std::nullopt;
			}
			if (IsSighting(enemy.sighting) && (!newest || enemy.sighting.time > newest->time)) {
				newest = enemy.sighting;
			}
		}
		return newest ? std::optional{ newest->position } : std::nullopt;
	}

	// A better idea than the place where the player was seen last. Older than anything newly seen or told.
	void Suspect(Key a_enemy, const Point& a_place)
	{
		if (const auto it = enemies.find(a_enemy); it != enemies.end() && !it->second.following) {
			it->second.belief.position = a_place;
			it->second.belief.source = Source::kGuess;
		}
	}

	// Add to the groups already searching those in which somebody saw the player in the last a_seconds, or was told about it. Not those who only heard a noise.
	std::vector<Key> GroupsInTheKnow(float a_now, float a_seconds, std::vector<Key> groups = {}) const
	{
		for (const auto& [key, enemy] : enemies) {
			const auto group = enemy.report.group;
			if (IsSighting(enemy.sighting) && a_now >= enemy.sighting.time && a_now - enemy.sighting.time <= a_seconds && std::ranges::find(groups, group) == groups.end()) {
				groups.push_back(group);
			}
		}
		return groups;
	}

	static bool IsSighting(const Belief& a_belief) { return a_belief.source == Source::kDetected || a_belief.source == Source::kTold; }

	std::vector<Member> Members() const
	{
		std::vector<Member> members;
		for (const auto& [key, enemy] : enemies) {
			members.push_back({ enemy.report, enemy.belief, enemy.sighting, enemy.following, enemy.noise });
		}
		return members;
	}

	// Everyone's belief, by form ID, for the log.
	std::vector<std::pair<std::uint32_t, Belief>> All() const
	{
		std::vector<std::pair<std::uint32_t, Belief>> all;
		for (const auto& [key, enemy] : enemies) {
			all.emplace_back(enemy.report.formID, enemy.belief);
		}
		return all;
	}

	void Forget(Key a_enemy) { enemies.erase(a_enemy); }

	// Enemies that died or left combat stop looking.
	void ForgetIdle(float a_now)
	{
		constexpr float IDLE_SECONDS{ 15.0f };
		std::erase_if(echoes, [&](const auto& a_echo) { return a_now - a_echo.time > ECHO_SECONDS; });
		std::erase_if(enemies, [&](const auto& a_entry) { return a_now - a_entry.second.lastLook > IDLE_SECONDS; });
	}

private:
	struct Enemy
	{
		Report               report;
		float                lastLook{ 0.0f };
		std::optional<float> lastDetected;
		Point                detectedAt;
		bool                 following{ false };  // as of the last look
		Belief               belief;
		Belief               sighting;
		std::optional<Noise> noise;
		std::optional<float> nextShout;
		bool                 isRepeat{ false };
	};

	// A shout, for those who join the fight because of it.
	struct Echo
	{
		Report from;
		Belief belief;
		float  time{ 0.0f };
	};

	static constexpr float ECHO_SECONDS{ 4.0f };

	Enemy& Refresh(const Report& a_report, float a_now)
	{
		auto& enemy = enemies[a_report.enemy];
		if (enemy.report.formID != a_report.formID || enemy.report.group != a_report.group) {
			enemy = {};  // a new fight, or the key now belongs to someone else
			for (const auto& echo : echoes) {
				if (echo.from.group == a_report.group && a_now - echo.time <= ECHO_SECONDS &&
					echo.from.position.DistanceTo(a_report.position) <= settings.shoutRange && echo.belief.time >= enemy.belief.time) {
					enemy.belief = enemy.sighting = { echo.belief.position, echo.belief.time, Source::kTold, echo.belief.heading };
				}
			}
		}
		enemy.report = a_report;
		enemy.lastLook = a_now;
		return enemy;
	}

	bool IsFollowing(const Enemy& a_enemy, const Point& a_player, float a_now) const
	{
		return a_enemy.lastDetected && a_now - *a_enemy.lastDetected <= settings.trackSeconds &&
		       a_enemy.detectedAt.DistanceTo(a_player) <= settings.trackDistance;
	}

	// Enemies look every second or so. Standing still keeps the last way they went for a moment, not for good.
	static Point Heading(const Belief& a_before, const Point& a_player, float a_now)
	{
		const float passed = a_now - a_before.time;
		if (a_before.source != Source::kDetected || passed <= 0.0f || passed > 3.0f) {
			return {};
		}
		return { (a_player.x - a_before.position.x) / passed, (a_player.y - a_before.position.y) / passed, 0.0f };
	}

	static float Distance(const Enemy& a_enemy, const Point& a_place) { return a_enemy.report.position.DistanceTo(a_place); }

	std::unordered_map<Key, Enemy> enemies;
	std::vector<Echo>              echoes;
};
