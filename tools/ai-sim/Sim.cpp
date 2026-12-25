// Plays the squad's decisions on the killhouse floor plan, much faster than the game. See README.md.
//
// sim <killhouse.txt> <axioms.tsv> [name=value ...] prints one line of results.
// runs, seed, place (x,y in modules), brain (0: a rough stand-in for today's enemies), player (0 sits still, 1 shoots
// back, 2 is gone), start (0: at their spots, 1: around the front door), trace (a file in the format of the game tests),
// any axiom, and any of the squad's settings.

#include "Building.h"

#include <cstdio>
#include <cstdlib>
#include <map>
#include <set>
#include <utility>

namespace
{
	using Squad::Job;
	using Squad::Vec;

	constexpr float MODULE{ 128.0f / 70.0f };
	constexpr float TICK{ 0.1f };
	constexpr int   HOUSE{ 7 };

	struct Options
	{
		std::map<std::string, std::pair<float, float>> axioms;
		std::map<std::string, std::string>             text;

		float Get(const std::string& a_name, float a_default) const
		{
			const auto it = text.find(a_name);
			return it == text.end() ? a_default : std::strtof(it->second.c_str(), nullptr);
		}
	};

	struct Enemy
	{
		Vec                  at;
		float                run{ 0.0f }, walk{ 0.0f };
		int                  hits{ 0 };
		bool                 dead{ false }, justHit{ false }, inside{ false };
		Squad::Order         order;
		float                obeyFrom{ 0.0f };   // reacts, or ignores the order, until then
		float                pauseAt{ 0.0f }, moveAt{ 0.0f };
		std::optional<float> noticed, shootsFrom;
		std::optional<Vec>   wander;
		bool                 fired{ false };
	};

	struct Entry
	{
		float time;
		int   enemy, doorway;
	};

	struct Result
	{
		std::vector<Entry>  entries;
		std::vector<float>  covered, pushed;
		std::optional<float> playerDead;
		int                 lost{ 0 }, worstDoorway{ 0 };
		float               walked{ 0.0f };
		bool                together{ false };
	};

	class Run
	{
	public:
		Run(const Building& a_building, const Options& a_options, unsigned a_seed) :
			building(a_building), options(a_options), random(a_seed), siege(a_building, a_seed + 1)
		{
			auto& s = siege.settings;
			s.waitMin = options.Get("waitMin", s.waitMin);
			s.waitMax = options.Get("waitMax", s.waitMax);
			s.hitDelay = options.Get("hitDelay", s.hitDelay);
			s.stackLimit = options.Get("stackLimit", s.stackLimit);
			s.gatherLimit = options.Get("gatherLimit", s.gatherLimit);
			s.support = options.Get("support", 1) > 0;
			s.lossesPerDoorway = static_cast<int>(options.Get("losses", 2));
			s.grenades = options.Get("grenades", 1) > 0;
			player = { 3.1f * MODULE, 10.0f * MODULE };
			if (const auto it = options.text.find("place"); it != options.text.end()) {
				std::sscanf(it->second.c_str(), "%f,%f", &player.x, &player.y);
				player = { player.x * MODULE, player.y * MODULE };
			}
			room = building.Room(player);
			doorways = building.DoorwaysTo(player);
			playerHits = std::round(Draw("kill_player"));
			const bool front = options.Get("start", 0) > 0;
			for (int i = 0; i < HOUSE; ++i) {
				Enemy enemy;
				enemy.at = front ? building.RandomPlace(random, { 10.5f * MODULE, 10.0f * MODULE }, 16.0f) : building.spots[i];
				enemy.run = Draw("run");
				enemy.walk = Draw("walk");
				enemies.push_back(enemy);
			}
		}

		Result Play(float a_seconds, std::FILE* a_trace)
		{
			const int  mode = static_cast<int>(options.Get("player", 0));
			const bool brain = options.Get("brain", 1) > 0;
			for (; now < a_seconds; now += TICK) {
				if (brain) {
					Command();
				}
				for (int i = 0; i < HOUSE; ++i) {
					if (!enemies[i].dead) {
						Move(i, brain);
					}
				}
				if (mode != 2 && !result.playerDead) {
					EnemiesShoot();
					if (mode == 1) {
						PlayerShoots();
					}
				}
				if (a_trace) {
					Write(a_trace);
				}
				if (result.playerDead && !a_trace) {
					break;
				}
			}
			result.covered = siege.coveredAt;
			result.pushed = siege.pushedAt;
			std::map<int, int> losses;
			for (const auto& [enemy, doorway] : fell) {
				if (doorway < 0) {
					continue;
				}
				result.worstDoorway = std::max(result.worstDoorway, ++losses[doorway]);
			}
			std::map<int, float> first;
			for (const auto& entry : result.entries) {
				first.try_emplace(entry.doorway, entry.time);
			}
			if (first.size() >= 2) {
				std::vector<float> times;
				for (const auto& [doorway, time] : first) {
					times.push_back(time);
				}
				std::ranges::sort(times);
				result.together = times[1] - times[0] <= 2.0f;
			}
			return result;
		}

	private:
		float Uniform(float a_low, float a_high) { return std::uniform_real_distribution{ a_low, a_high }(random); }

		float Draw(const std::string& a_axiom)
		{
			const auto [low, high] = options.axioms.at(a_axiom);
			return low < high ? Uniform(low, high) : low;
		}

		bool Chance(float a_share) { return Uniform(0.0f, 1.0f) < a_share; }

		void Command()
		{
			std::vector<Squad::Soldier> soldiers;
			for (int i = 0; i < HOUSE; ++i) {
				soldiers.push_back({ i, enemies[i].at, !enemies[i].dead, std::exchange(enemies[i].justHit, false) });
			}
			for (const auto& [id, order] : siege.Think(soldiers, player, now)) {
				auto& enemy = enemies[id];
				if (order.job != enemy.order.job || Building::Distance(order.place, enemy.order.place) > 0.5f) {
					// The react time goes by, or the game has other ideas for a while.
					enemy.obeyFrom = std::max(enemy.obeyFrom, now) + Draw("react") + (Chance(Draw("obey")) ? 0.0f : Draw("ignore"));
					enemy.pauseAt = now + Draw("leg");
				}
				enemy.order = order;
				if (order.job == Job::kThrow && thrownStep != order.step && now >= enemy.obeyFrom) {
					thrownStep = order.step;
					lands = now + siege.settings.fuse;
				}
			}
			if (lands && now >= *lands) {
				lands.reset();
				playerTaken += Draw("grenade");
			}
		}

		void Move(int a_index, bool a_brain)
		{
			auto&      enemy = enemies[a_index];
			const auto before = enemy.at;
			const bool wasInside = building.Room(enemy.at) == room;
			if (now >= enemy.pauseAt && now >= enemy.moveAt) {
				enemy.moveAt = now + Draw("stop");
				enemy.pauseAt = enemy.moveAt + Draw("leg");
			}
			const bool pausing = now < enemy.moveAt;
			if (enemy.noticed && enemy.shootsFrom && now >= *enemy.shootsFrom) {
				// Stands and shoots.
			} else if (a_brain) {
				const auto job = enemy.order.job;
				// Nobody stops for cover in a doorway or on the last steps in.
				if (job != Job::kFree && now >= enemy.obeyFrom && (!pausing || job == Job::kEnter)) {
					enemy.at = building.Step(enemy.at, enemy.order.place, job == Job::kEnter ? -1 : room, enemy.run * TICK);
				}
			} else if (!pausing) {
				Wander(enemy);
			}
			result.walked += Building::Distance(before, enemy.at) / HOUSE;
			if (!wasInside && building.Room(enemy.at) == room && !std::exchange(enemy.inside, true)) {
				int nearest = 0;
				for (int d = 1; d < static_cast<int>(doorways.size()); ++d) {
					if (Building::Distance(enemy.at, doorways[d].inside) < Building::Distance(enemy.at, doorways[nearest].inside)) {
						nearest = d;
					}
				}
				result.entries.push_back({ now, a_index, nearest });
			}
		}

		// Today's enemies: each walks from one place to look at to the next, around where the group lost the player.
		void Wander(Enemy& a_enemy)
		{
			if (!a_enemy.wander || Building::Distance(a_enemy.at, *a_enemy.wander) < 1.0f) {
				a_enemy.wander = building.RandomPlace(random, player, options.Get("radius", 45.0f));
				a_enemy.pauseAt = now;
			}
			const auto speed = Chance(0.2f) ? a_enemy.run : a_enemy.walk;
			a_enemy.at = building.Step(a_enemy.at, *a_enemy.wander, -1, speed * TICK);
		}

		void EnemiesShoot()
		{
			for (auto& enemy : enemies) {
				enemy.fired = false;
				if (enemy.dead || !building.Sees(enemy.at, player)) {
					enemy.noticed.reset();
					enemy.shootsFrom.reset();
					continue;
				}
				if (!enemy.noticed) {
					enemy.noticed = now + Draw("notice");
					enemy.shootsFrom = *enemy.noticed + Draw("first_shot");
				}
				if (now >= *enemy.shootsFrom) {
					enemy.fired = true;
					playerTaken += Chance(Draw("enemy_hits") * TICK) ? 1.0f : 0.0f;
				}
			}
			if (playerTaken >= playerHits) {
				result.playerDead = now;
			}
		}

		void PlayerShoots()
		{
			if (target >= 0 && (enemies[target].dead || !building.Sees(player, enemies[target].at))) {
				target = -1;
			}
			if (target < 0) {
				for (int i = 0; i < HOUSE; ++i) {
					if (!enemies[i].dead && building.Sees(player, enemies[i].at) &&
						(target < 0 || Building::Distance(player, enemies[i].at) < Building::Distance(player, enemies[target].at))) {
						target = i;
						aimedAt = now + Draw("player_aim");
					}
				}
			}
			if (target >= 0 && now >= aimedAt && Chance(Draw("player_hits") * TICK)) {
				auto& enemy = enemies[target];
				enemy.justHit = true;
				if (++enemy.hits >= Draw("kill_enemy")) {
					enemy.dead = true;
					++result.lost;
					fell.emplace_back(target, enemy.order.doorway);
				}
			}
		}

		void Write(std::FILE* a_file) const
		{
			const auto time = now + 0.05f;
			std::fprintf(a_file, "player\t%.2f\t%.0f\t%.0f\t0\n", time, player.x * 70, player.y * 70);
			for (int i = 0; i < HOUSE; ++i) {
				const auto& enemy = enemies[i];
				std::fprintf(a_file, "enemy\t%.2f\t%X\t%.0f\t%.0f\t0\t%s\n", time, 0x805 + i, enemy.at.x * 70, enemy.at.y * 70,
					enemy.dead ? "D" : enemy.fired ? "CF" : "C");
			}
		}

		const Building&                 building;
		const Options&                  options;
		std::mt19937                    random;
		Squad::Siege                    siege;
		Vec                             player;
		int                             room{ -1 };
		std::vector<Squad::Doorway>     doorways;
		std::vector<Enemy>              enemies;
		std::vector<std::pair<int, int>> fell;
		float                           now{ 0.0f }, playerTaken{ 0.0f }, playerHits{ 0.0f }, aimedAt{ 0.0f };
		int                             target{ -1 }, thrownStep{ -1 };
		std::optional<float>            lands;
		Result                          result;
	};

	float Middle(std::vector<float> a_values)
	{
		if (a_values.empty()) {
			return -1.0f;
		}
		std::ranges::sort(a_values);
		return a_values[a_values.size() / 2];
	}
}

int main(int a_count, char** a_args)
{
	if (a_count < 3) {
		std::puts("sim <killhouse.txt> <axioms.tsv> [name=value ...]");
		return 1;
	}
	const Building building(a_args[1]);
	Options        options;
	std::ifstream  file(a_args[2]);
	std::string    line;
	std::getline(file, line);
	while (std::getline(file, line)) {
		std::istringstream in(line);
		std::string        name;
		float              low = 0, high = 0;
		in >> name >> low >> high;
		options.axioms[name] = { low, high };
	}
	for (int i = 3; i < a_count; ++i) {
		const std::string item = a_args[i];
		const auto        at = item.find('=');
		const auto        name = item.substr(0, at), value = item.substr(at + 1);
		options.text[name] = value;
		if (const auto it = options.axioms.find(name); it != options.axioms.end()) {
			it->second.first = it->second.second = std::strtof(value.c_str(), nullptr);
		}
	}
	const int   runs = static_cast<int>(options.Get("runs", 1000));
	const auto  seed = static_cast<unsigned>(options.Get("seed", 1));
	const float seconds = options.Get("seconds", 100);

	std::FILE* trace = options.text.contains("trace") ? std::fopen(options.text["trace"].c_str(), "w") : nullptr;
	int        together = 0, inTime = 0, entered = 0, killed = 0, crowded = 0;
	std::vector<float> covered, first, dead, lost, walked, went;
	for (int i = 0; i < runs; ++i) {
		if (trace) {
			std::fprintf(trace, "run\t%d\t%s\t2026-01-01 00:00:00.000\n", i + 1, options.text.contains("name") ? options.text["name"].c_str() : "hole-up");
		}
		const auto result = Run(building, options, seed + static_cast<unsigned>(i) * 7919).Play(seconds, trace);
		if (trace) {
			std::fprintf(trace, "end\t%.2f\tfinished\n", seconds);
		}
		together += result.together;
		if (!result.covered.empty()) {
			covered.push_back(result.covered.front());
			if (!result.entries.empty()) {
				const auto wait = result.entries.front().time - result.covered.front();
				inTime += wait >= 8 && wait <= 20;
			}
		}
		if (!result.entries.empty()) {
			++entered;
			first.push_back(result.entries.front().time);
		}
		if (result.playerDead) {
			++killed;
			dead.push_back(*result.playerDead);
		}
		lost.push_back(static_cast<float>(result.lost));
		walked.push_back(result.walked);
		std::set<int> who;
		for (const auto& entry : result.entries) {
			who.insert(entry.enemy);
		}
		went.push_back(static_cast<float>(who.size()));
		crowded += result.worstDoorway > 2;
	}
	if (trace) {
		std::fclose(trace);
	}
	const auto Share = [&](int a_number) { return 100.0f * static_cast<float>(a_number) / static_cast<float>(runs); };
	std::printf("together %.0f%% | waited 8-20 s %.0f%% | covered %.1f s | first in %.1f s (%.0f%%) | went in %.0f | player dead %.0f%% at %.1f s | enemies lost %.0f | over 2 in one doorway %.0f%% | walked %.0f m\n",
		Share(together), Share(inTime), Middle(covered), Middle(first), Share(entered), Middle(went), Share(killed), Middle(dead), Middle(lost), Share(crowded), Middle(walked));
}
