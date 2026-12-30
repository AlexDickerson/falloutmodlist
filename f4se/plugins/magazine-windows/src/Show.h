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

	struct Magazine
	{
		std::string       rounds;     // the shape whose triangles are the rounds, from the top of the stack down
		std::string       follower;   // the shape below them
		int               triangles{ 0 };  // of one round
		int               positions{ 0 };  // rounds the model has
		int               full{ 0 };       // what the magazine holds
		std::string       spare;      // the node of the second magazine, the one a reload brings
		std::string       model;      // for the log
		std::vector<Move> moves;      // by rounds shown, 0 to positions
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

	// magazine|rounds shape|follower shape|triangles of one round|rounds in the model|capacity|spare node|model
	// follower|rounds shape|rounds shown|forward|up|degrees
	// A magazine that doesn't get a follower line for every number of rounds is left out.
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
			bool       ok = false;
			if (fields[0] == "magazine" && fields.size() == 8) {
				Magazine magazine;
				magazine.rounds = fields[1];
				magazine.follower = fields[2];
				magazine.spare = fields[6];
				magazine.model = fields[7];
				// 65535 triangles is all a shape can have.
				ok = !magazine.rounds.empty() && Whole(fields[3], magazine.triangles, 1, 65535) && Whole(fields[4], magazine.positions, 1, 200) &&
				     Whole(fields[5], magazine.full, 1, 200) && magazine.triangles * magazine.positions <= 65535 &&
				     std::ranges::none_of(magazines, [&](const Magazine& a_other) { return a_other.rounds == magazine.rounds; });
				if (ok) {
					magazine.moves.resize(static_cast<std::size_t>(magazine.positions) + 1);
					magazines.push_back(std::move(magazine));
				}
			} else if (fields[0] == "follower" && fields.size() == 6) {
				const auto magazine = std::ranges::find(magazines, fields[1], &Magazine::rounds);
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
			const bool short_of = !std::ranges::all_of(a_magazine.moves, &Move::set);
			if (short_of) {
				a_wrong.push_back(a_magazine.rounds + ": follower lines are missing");
			}
			return short_of;
		});
		return magazines;
	}

	// How many of the model's rounds to draw for what is in the magazine: one less for each round fired. A magazine that holds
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

		// Whether a reload is being followed. Magazines is asked for the next count only when one starts, because once the
		// game has filled the gun it answers for the reload after.
		bool Running() const { return running; }

		// a_next: what the spare magazine that is being loaded holds, or -1 if nothing says. Read as a reload starts.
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
