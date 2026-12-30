#pragma once

// The data file and how many rounds each magazine shows. No game code, so tests/ can check it.

#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <istream>
#include <string>
#include <string_view>
#include <vector>

namespace Show
{
	// How the follower moves from where the model has it, for one number of rounds shown.
	struct Move
	{
		float forward{ 0.0f };
		float up{ 0.0f };
		float degrees{ 0.0f };
		bool  set{ false };
	};

	// A shape that shows for some numbers of rounds: one round, several that are never seen apart, or a spring that
	// reaches the follower at one height.
	struct Round
	{
		std::string shape;
		int         first{ 0 };
		int         last{ 200 };

		bool Shows(int a_shown) const { return a_shown >= first && a_shown <= last; }
	};

	struct Magazine
	{
		std::string        name;
		std::string        follower;         // the shape below the rounds
		int                positions{ 0 };   // rounds the model has
		int                full{ 0 };        // what the magazine holds
		std::string        spare;            // the node of the second magazine, the one a reload brings
		std::string        model;            // for the log
		int                drainFrom{ 0 };   // the first round the window shows, to drain evenly; 0 for one round a shot
		std::vector<Round> rounds;
		std::vector<Move>  moves;            // of the follower, by rounds shown, 0 to positions
	};

	inline std::vector<std::string> Split(std::string_view a_line)
	{
		std::vector<std::string> fields;
		for (std::size_t start = 0;;) {
			const auto end = a_line.find('|', start);
			fields.emplace_back(a_line.substr(start, end - start));
			if (end == std::string_view::npos) {
				return fields;
			}
			start = end + 1;
		}
	}

	inline bool Number(const std::string& a_text, float& a_value)
	{
		char* end{ nullptr };
		a_value = std::strtof(a_text.c_str(), &end);
		return !a_text.empty() && *end == '\0' && a_value > -1000.0f && a_value < 1000.0f;
	}

	inline bool Whole(const std::string& a_text, int& a_value, int a_low, int a_high)
	{
		float value{ 0.0f };
		if (!Number(a_text, value) || value < static_cast<float>(a_low) || value > static_cast<float>(a_high) || value != static_cast<float>(static_cast<int>(value))) {
			return false;
		}
		a_value = static_cast<int>(value);
		return true;
	}

	// magazine|name|follower shape|rounds in the model|capacity|spare node|model
	// round|name|shape|first[|last]
	// follower|name|rounds shown|forward|up|degrees
	// even|name|first round the window shows
	// A magazine without rounds, or without a follower line for every number of rounds, is left out.
	inline std::vector<Magazine> Read(std::istream& a_file, std::vector<std::string>& a_wrong)
	{
		std::vector<Magazine> magazines;
		std::string           line;
		while (std::getline(a_file, line)) {
			if (!line.empty() && line.back() == '\r') {
				line.pop_back();
			}
			if (line.empty() || line.front() == '#') {
				continue;
			}
			const auto fields = Split(line);
			const auto named = [&] { return fields.size() > 1 ? std::ranges::find(magazines, fields[1], &Magazine::name) : magazines.end(); };
			bool       ok = false;
			if (fields[0] == "magazine" && fields.size() == 7) {
				Magazine magazine;
				magazine.name = fields[1];
				magazine.follower = fields[2];
				magazine.spare = fields[5];
				magazine.model = fields[6];
				ok = !magazine.name.empty() && !magazine.follower.empty() && Whole(fields[3], magazine.positions, 1, 200) &&
				     Whole(fields[4], magazine.full, 1, 200) && named() == magazines.end();
				if (ok) {
					magazine.moves.resize(static_cast<std::size_t>(magazine.positions) + 1);
					magazines.push_back(std::move(magazine));
				}
			} else if (fields[0] == "round" && (fields.size() == 4 || fields.size() == 5)) {
				const auto magazine = named();
				Round      round{ fields[2] };
				ok = magazine != magazines.end() && !round.shape.empty() && Whole(fields[3], round.first, 0, magazine->positions) &&
				     (fields.size() == 4 || Whole(fields[4], round.last, round.first, 200));
				if (ok) {
					magazine->rounds.push_back(std::move(round));
				}
			} else if (fields[0] == "even" && fields.size() == 3) {
				const auto magazine = named();
				ok = magazine != magazines.end() && Whole(fields[2], magazine->drainFrom, 1, magazine->full);
			} else if (fields[0] == "follower" && fields.size() == 6) {
				const auto magazine = named();
				int        shown{ 0 };
				Move       move;
				ok = magazine != magazines.end() && Whole(fields[2], shown, 0, magazine->positions) && Number(fields[3], move.forward) &&
				     Number(fields[4], move.up) && Number(fields[5], move.degrees);
				if (ok) {
					move.set = true;
					magazine->moves[static_cast<std::size_t>(shown)] = move;
				}
			}
			if (!ok) {
				a_wrong.push_back(line);
			}
		}
		std::erase_if(magazines, [&](const Magazine& a_magazine) {
			const bool short_of = a_magazine.rounds.empty() || !std::ranges::all_of(a_magazine.moves, &Move::set);
			if (short_of) {
				a_wrong.push_back(a_magazine.name + ": round or follower lines are missing");
			}
			return short_of;
		});
		return magazines;
	}

	// How many of the model's rounds to show for what is in the magazine: one less for each round fired. A magazine that holds
	// more than its model has shows the model full until the rest would fit.
	inline int Shown(int a_rounds, int a_capacity, int a_positions)
	{
		return std::clamp(a_rounds - std::max(0, a_capacity - a_positions), 0, a_positions);
	}

	// The gun as it is this frame.
	struct Gun
	{
		int           loaded{ 0 };
		int           capacity{ 0 };
		int           carried{ 0 };  // of its ammo, the loaded rounds included
		std::uint32_t ammo{ 0 };
		bool          reloading{ false };
		bool          away{ false };  // the gun's own magazine is far from the gun, where nobody sees it change
	};

	// The same, or with drainFrom the window's rounds spread evenly over the whole magazine: any round loaded shows in
	// the window, a full magazine fills it, and an empty one shows nothing.
	inline int Shown(int a_rounds, int a_capacity, const Magazine& a_magazine)
	{
		if (a_magazine.drainFrom <= 0 || a_capacity <= 0) {
			return Shown(a_rounds, a_capacity, a_magazine.positions);
		}
		if (a_rounds <= 0) {
			return 0;
		}
		const int hidden = a_magazine.drainFrom - 1;
		const int window = std::min(a_magazine.full, a_magazine.positions) - hidden;
		const int loaded = std::min(a_rounds, a_capacity);
		return hidden + (window * loaded + a_capacity - 1) / a_capacity;  // rounded up
	}

	// What the two magazines of a model hold, through a reload.
	class Reload
	{
	public:
		struct Counts
		{
			int main;   // the magazine of the gun
			int spare;  // the second one, which a reload brings in
		};

		// How long the old count stays after a change of ammo that no reload follows.
		static constexpr float WAIT_SECONDS{ 3.0f };

		// Whether to ask Magazines for the next count: as a reload starts, and again while it has no answer. Not once the
		// gun has been filled, because Magazines then answers for the reload after.
		bool Asks(int a_loaded) const { return !running || (next < 0 && a_loaded == start); }

		// a_next: what the spare magazine that is being loaded holds, or -1 if nothing says. The first answer of a reload
		// counts.
		Counts Update(const Gun& a_gun, int a_next, float a_seconds)
		{
			// Ammo Switch empties the gun as it changes the ammo, before the animation starts. The magazine that goes out still
			// holds what it held.
			if (!running) {
				if (ammo != 0 && a_gun.ammo != ammo && a_gun.loaded == 0) {
					outgoing = last;
					waited = 0.0f;
				} else if (a_gun.loaded != 0) {
					outgoing = -1;
				}
			}
			ammo = a_gun.ammo;

			if (!a_gun.reloading) {
				waited += a_seconds;
				if (running || waited > WAIT_SECONDS) {
					outgoing = -1;
				}
				running = false;
				if (outgoing >= 0) {
					return { outgoing, outgoing };
				}
				last = a_gun.loaded;
				return { a_gun.loaded, a_gun.loaded };
			}
			if (!running) {
				running = true;
				swapped = false;
				start = a_gun.loaded;
				before = outgoing >= 0 ? outgoing : a_gun.loaded;
				next = a_next;
			} else if (next < 0 && a_gun.loaded == start) {
				next = a_next;
			}
			// Until the game has filled the gun, the new magazine holds what Magazines says it will, or else what it can: the
			// game takes rounds from the inventory only as they are fired, so what is carried includes what is still loaded.
			const int expected = next >= 0 ? next : a_gun.capacity;
			const int incoming = a_gun.loaded != start ? a_gun.loaded : std::min({ expected, a_gun.capacity, a_gun.carried });
			swapped = swapped || a_gun.away;
			return { swapped ? incoming : before, incoming };
		}

		void Reset() { *this = {}; }

	private:
		bool          running{ false };
		bool          swapped{ false };
		std::uint32_t ammo{ 0 };
		int           last{ 0 };       // loaded, when last not reloading
		int           outgoing{ -1 };  // what the magazine held before a change of ammo emptied the gun
		float         waited{ 0.0f };
		int           start{ 0 };
		int           before{ 0 };
		int           next{ -1 };
	};
}
