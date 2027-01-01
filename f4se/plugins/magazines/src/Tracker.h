#pragma once

#include <algorithm>
#include <charconv>
#include <cstdint>
#include <map>
#include <optional>
#include <string_view>
#include <utility>
#include <vector>

// Splits loose ammo into magazines while there is a fight. The ammo itself never moves: this only
// remembers how full each spare magazine is. Knows nothing about the game, so it is tested without it.
class Tracker
{
public:
	using ID = std::uint32_t;
	using Rounds = std::uint32_t;

	// The gun in hand, as the game sees it right now.
	struct Gun
	{
		ID          weapon{ 0 };
		ID          ammo{ 0 };
		Rounds      capacity{ 0 };
		Rounds      loaded{ 0 };
		Rounds      carried{ 0 };  // includes the loaded rounds
		std::size_t spares{ 0 };   // how many spare magazines it gets, 0 if it loads from loose ammo

		ID                   standard{ 0 };  // the ammo it is chambered for, 0 if that is what is loaded
		std::map<ID, Rounds> others;         // the other types it can load, and how many are carried of each
		std::vector<ID>      plan;           // the ammo chosen for each spare. Missing or 0: nothing chosen, so its standard
		bool chamber{ false };  // enabled, player, eligible detachable magazine
	};

	static bool Eligible(const Gun& g) { return g.chamber && g.capacity > 1 && g.capacity < UINT32_MAX; }

	static Rounds Chamber(const Gun& g) { return Eligible(g) && g.loaded ? 1 : 0; }

	static Rounds InMagazine(const Gun& g) { return g.loaded - Chamber(g); }

	static bool Full(const Gun& g)
	{
		return InMagazine(g) >= g.capacity || g.loaded >= g.carried;
	}

	// Draw and attachment changes can preserve a round, never grant one.
	static Rounds Restore(const Gun& g, Rounds saved)
	{
		return std::min({ saved, g.carried, g.capacity + (Eligible(g) ? 1u : 0u) });
	}

	// In a gun's plan: this magazine is still being filled, so it isn't there.
	static constexpr ID NOT_READY{ 0xFFFFFFFF };

	struct Loaded
	{
		ID     ammo{ 0 };
		Rounds rounds{ 0 };
		bool   overfull{ false };
	};

	// The fourth field of a line in Magazines_LooseGuns.txt, "plugin|form ID|name|rounds": the gun loads
	// from loose ammo only while it holds at most that many, for a gun that also takes detachable
	// magazines. 0 without the field: loose whatever it holds.
	static Rounds LooseUpTo(std::string_view a_line)
	{
		for (int field = 0; field < 3; ++field) {
			const auto bar = a_line.find('|');
			if (bar == std::string_view::npos) {
				return 0;
			}
			a_line.remove_prefix(bar + 1);
		}
		Rounds rounds = 0;
		std::from_chars(a_line.data(), a_line.data() + a_line.size(), rounds);
		return rounds;
	}

	struct Magazine
	{
		ID     ammo{ 0 };
		Rounds rounds{ 0 };

		bool operator==(const Magazine&) const = default;
	};

	// Spare magazines, without the empty ones.
	using Pouch = std::vector<Magazine>;

	struct State
	{
		bool                          tracking{ false };
		std::map<ID, Pouch>           pouches;  // by weapon
		std::map<ID, Loaded>          loaded;   // by weapon, so that drawing it again doesn't fill it
	};

	enum class Change
	{
		kNone,
		kStarted,
		kEnded
	};

	// What the reload key should do now.
	struct Step
	{
		enum class Kind
		{
			kReload,  // the same ammo: a magazine, or whatever the game does by itself
			kSwitch,  // first change to this ammo, then reload
			kRefuse,  // every spare is emptier than the magazine in the gun
			kLoose    // no magazine is left, so loose rounds of this ammo
		};

		Kind kind{ Kind::kReload };
		ID   ammo{ 0 };

		bool operator==(const Step&) const = default;
	};

	static constexpr float REPEAT_SECONDS{ 0.75f };

	float peaceSeconds{ 5.0f };

	// A later scan can't add magazines to a pouch once it has been filled.
	bool NeedsRig(const std::optional<Gun>& a_gun, bool a_inCombat) const
	{
		return a_gun && (state.tracking ? a_gun->spares > 0 : a_inCombat || Fired(a_gun)) &&
		       !state.pouches.contains(a_gun->weapon);
	}

	// Once per frame.
	Change Update(const std::optional<Gun>& a_gun, bool a_inCombat, float a_seconds)
	{
		sinceReload += a_seconds;
		const bool sameWeapon = a_gun && last && a_gun->weapon == last->weapon;
		const bool sameAmmo = sameWeapon && a_gun->ammo == last->ammo;
		const bool fired = Fired(a_gun);

		auto change = Change::kNone;
		if (a_inCombat || fired) {
			quiet = 0.0f;
			if (!std::exchange(state.tracking, true)) {
				change = Change::kStarted;
			}
		} else if (state.tracking) {
			quiet += a_seconds;
			if (quiet >= peaceSeconds) {
				state.tracking = false;
				state.pouches.clear();
				std::erase_if(state.loaded, [](const auto& entry) { return !entry.second.overfull; });
				most.clear();
				change = Change::kEnded;
			}
		}

		if (a_gun) {
			// The choice is made once it is in the gun, and off once there is none of it.
			if (const auto it = next.find(a_gun->weapon); it != next.end() && (it->second == a_gun->ammo || Loose(*a_gun, it->second) == 0)) {
				next.erase(it);
			}
		}

		if (!a_gun) {
			settled = 0;
		} else if (state.tracking) {
			if (sameWeapon && !sameAmmo && last->spares > 0 && last->loaded > 0) {
				// Switched to another round: the magazine that was in the gun is a spare now.
				PouchOf(*last).push_back({ last->ammo, std::min(last->capacity, last->loaded) });
			}
			if (a_gun->spares > 0) {
				auto& pouch = PouchOf(*a_gun);
				Fit(pouch, *a_gun);
				auto& count = most[a_gun->weapon];
				count = std::max(count, pouch.size());
			}
			// A gun that was just drawn reads as empty until the game has filled it.
			if (fired || a_gun->loaded > 0 || settled == a_gun->weapon) {
				settled = a_gun->weapon;
				Remember(*a_gun);
			}
		} else if (a_gun->loaded > 0 || fired) {
			Remember(*a_gun);
		}
		last = a_gun;
		return change;
	}

	// In peace remember only a real plus-one, so an ordinary draw still uses the game's fill.
	void Remember(const Gun& g)
	{
		const bool extra = Chamber(g) && g.loaded > g.capacity;
		if (state.tracking || extra) {
			state.loaded[g.weapon] = { g.ammo, g.loaded, extra };
		} else {
			state.loaded.erase(g.weapon);
		}
	}

	// The spare magazines of this gun. Outside a fight, what they would be.
	Pouch Spares(const Gun& a_gun) const
	{
		if (state.tracking) {
			if (const auto it = state.pouches.find(a_gun.weapon); it != state.pouches.end()) {
				auto pouch = it->second;
				Fit(pouch, a_gun);
				return pouch;
			}
		}
		return Fill(a_gun);
	}

	// How many magazines to show: those with rounds in them, and during a fight also the ones it has used up.
	std::size_t Slots(const Gun& a_gun) const
	{
		auto slots = Spares(a_gun).size();
		if (state.tracking) {
			if (const auto it = most.find(a_gun.weapon); it != most.end()) {
				slots = std::max(slots, it->second);
			}
		}
		return std::min(slots, a_gun.spares);
	}

	// Which ammo the player wants in the gun next: 0 or what is loaded takes the choice back.
	void Choose(ID a_weapon, ID a_ammo) { next[a_weapon] = a_ammo; }

	// The ammo of the magazine that goes in next, or of the loose rounds. What is loaded, unless something else was chosen
	// or no magazine with it is left.
	ID Next(const Gun& a_gun) const
	{
		const auto it = next.find(a_gun.weapon);
		const auto wanted = it != next.end() && it->second != 0 && Loose(a_gun, it->second) > 0 ? it->second : a_gun.ammo;
		if (!state.tracking || a_gun.spares == 0) {
			return wanted;
		}
		const auto spares = Spares(a_gun);
		if (spares.empty()) {
			if (Loose(a_gun, wanted) > 0) {
				return wanted;
			}
			for (const auto& [ammo, carried] : a_gun.others) {
				if (Loose(a_gun, ammo) > 0) {
					return ammo;
				}
			}
			return a_gun.ammo;
		}
		for (const auto ammo : { wanted, a_gun.ammo }) {
			if (Fullest(spares, ammo)) {
				return ammo;
			}
		}
		return std::ranges::max_element(spares, {}, &Magazine::rounds)->ammo;
	}

	Step Decide(const Gun& a_gun) const
	{
		using Kind = Step::Kind;
		const auto ammo = Next(a_gun);
		if (!state.tracking || a_gun.spares == 0) {
			return { ammo == a_gun.ammo ? Kind::kReload : Kind::kSwitch, ammo };
		}
		const auto spares = Spares(a_gun);
		if (ammo != a_gun.ammo) {
			// A full magazine makes way for another ammo only if the player chose that.
			const auto it = next.find(a_gun.weapon);
			if (a_gun.loaded >= a_gun.capacity && (it == next.end() || it->second != ammo)) {
				return { Kind::kRefuse, a_gun.ammo };
			}
			return { spares.empty() ? Kind::kLoose : Kind::kSwitch, ammo };
		}
		if (spares.empty()) {
			return { Kind::kLoose, ammo };
		}
		return { std::min(a_gun.capacity, Fullest(spares, ammo)->rounds) > InMagazine(a_gun) ? Kind::kReload : Kind::kRefuse, ammo };
	}

	// What the player can choose from, in the order of a_types: during a fight the types in the magazines, or loose rounds
	// once those are used up. Outside a fight every type that is carried, and what is loaded.
	std::vector<ID> Choices(const Gun& a_gun, const std::vector<ID>& a_types) const
	{
		const auto      spares = Spares(a_gun);
		const bool      magazines = state.tracking && a_gun.spares > 0 && !spares.empty();
		std::vector<ID> out;
		for (const auto ammo : a_types) {
			if (magazines ? Fullest(spares, ammo) != nullptr : ammo == a_gun.ammo || Loose(a_gun, ammo) > 0) {
				out.push_back(ammo);
			}
		}
		return out;
	}

	// The one after a_next, 0 if there is no other than what is loaded. A single type can be another one: the gun has a
	// magazine of its kind, and every spare holds something else.
	static ID After(const std::vector<ID>& a_choices, ID a_next, ID a_loaded)
	{
		if (a_choices.empty() || (a_choices.size() == 1 && a_choices.front() == a_loaded)) {
			return 0;
		}
		const auto it = std::ranges::find(a_choices, a_next);
		return it == a_choices.end() || std::next(it) == a_choices.end() ? a_choices.front() : *std::next(it);
	}

	// The rounds that the next reload puts in the gun, or the one under way until it has filled the gun: those of the magazine
	// that goes in, or as many loose ones as fit. Nothing for a gun that has no magazines. A reload under way brings the ammo
	// that is in the gun by then. If that comes from loose rounds, the magazine that just came out may be the only spare.
	std::optional<Rounds> NextRounds(const Gun& a_gun, bool a_reloading = false) const
	{
		if (a_gun.spares == 0) {
			return std::nullopt;
		}
		const auto ammo = a_reloading ? a_gun.ammo : Next(a_gun);
		if (state.tracking) {
			const auto spares = Spares(a_gun);
			if (const auto fullest = Fullest(spares, ammo)) {
				return std::min(a_gun.capacity, fullest->rounds);
			}
		}
		return std::min(a_gun.capacity, Loose(a_gun, ammo) + (ammo == a_gun.ammo ? InMagazine(a_gun) : 0));
	}

	// Target loaded total, including any retained round. No value leaves the fill to the game.
	std::optional<Rounds> Reload(const Gun& a_gun)
	{
		if (((state.tracking && a_gun.spares > 0) || a_gun.chamber) && sinceReload < REPEAT_SECONDS && reloaded.weapon == a_gun.weapon &&
		    reloaded.ammo == a_gun.ammo && reloaded.loaded == a_gun.loaded && a_gun.loaded > 0) {
			return Restore(a_gun, a_gun.loaded);
		}
		const auto chamber = Chamber(a_gun);
		auto rounds = std::min(a_gun.capacity + chamber, a_gun.carried);
		if (rounds == 0) {
			return std::nullopt;
		}
		if (state.tracking && a_gun.spares > 0) {
			auto& pouch = PouchOf(a_gun);
			Fit(pouch, a_gun);
			if (auto* fullest = const_cast<Magazine*>(Fullest(pouch, a_gun.ammo))) {
				rounds = std::min(a_gun.capacity, fullest->rounds) + chamber;
				if (rounds <= a_gun.loaded) {
					return chamber ? std::optional{ Restore(a_gun, a_gun.loaded) } : std::nullopt;
				}
				if (const auto returned = InMagazine(a_gun)) {
					fullest->rounds = returned;
				} else {
					pouch.erase(pouch.begin() + (fullest - pouch.data()));
				}
			} else if (!Eligible(a_gun)) {
				return std::nullopt;
			}
		} else if (!Eligible(a_gun)) {
			return std::nullopt;
		}
		reloaded = a_gun;
		reloaded.loaded = rounds;
		Remember(reloaded);
		sinceReload = 0.0f;
		return rounds;
	}

	// The rounds left in a gun that was put away during this fight.
	std::optional<Rounds> Draw(ID a_weapon, ID a_ammo) const
	{
		const auto it = state.loaded.find(a_weapon);
		if (it == state.loaded.end() || it->second.ammo != a_ammo) {
			return std::nullopt;
		}
		return it->second.rounds;
	}

	const State& GetState() const { return state; }

	void SetState(State a_state)
	{
		state = std::move(a_state);
		most.clear();
		next.clear();
		last.reset();
		reloaded = {};
		settled = 0;
		quiet = 0.0f;
	}

private:
	bool Fired(const std::optional<Gun>& a_gun) const
	{
		return a_gun && last && a_gun->weapon == last->weapon && a_gun->ammo == last->ammo && a_gun->loaded < last->loaded;
	}

	// How many rounds of this ammo are carried outside the gun.
	static Rounds Loose(const Gun& a_gun, ID a_ammo)
	{
		if (a_ammo == a_gun.ammo) {
			return a_gun.carried > a_gun.loaded ? a_gun.carried - a_gun.loaded : 0;
		}
		const auto it = a_gun.others.find(a_ammo);
		return it != a_gun.others.end() ? it->second : 0;
	}

	static const Magazine* Fullest(const Pouch& a_pouch, ID a_ammo)
	{
		const Magazine* fullest = nullptr;
		for (const auto& magazine : a_pouch) {
			if (magazine.ammo == a_ammo && (!fullest || magazine.rounds > fullest->rounds)) {
				fullest = &magazine;
			}
		}
		return fullest;
	}

	static Pouch Fill(const Gun& a_gun)
	{
		// Without a choice it is the gun's standard ammo, or what is loaded if there is none of that.
		const auto usual = a_gun.standard != 0 && Loose(a_gun, a_gun.standard) > 0 ? a_gun.standard : a_gun.ammo;

		Pouch                pouch;
		std::map<ID, Rounds> used;
		for (std::size_t i = 0; i < a_gun.spares && a_gun.capacity > 0; ++i) {
			const auto chosen = i < a_gun.plan.size() ? a_gun.plan[i] : 0;
			if (chosen == NOT_READY) {
				continue;
			}
			// A choice for another gun's ammo is none for this one.
			const auto ammo = chosen != 0 && (chosen == a_gun.ammo || a_gun.others.contains(chosen)) ? chosen : usual;
			const auto rounds = std::min(a_gun.capacity, Loose(a_gun, ammo) - used[ammo]);
			if (rounds > 0) {
				pouch.push_back({ ammo, rounds });
				used[ammo] += rounds;
			}
		}
		return pouch;
	}

	// Ammo can also go by being dropped, sold or fired from another gun. The emptiest magazines go first.
	static void Fit(Pouch& a_pouch, const Gun& a_gun)
	{
		std::map<ID, std::uint64_t> totals;
		for (const auto& magazine : a_pouch) {
			totals[magazine.ammo] += magazine.rounds;
		}
		for (auto& [ammo, total] : totals) {
			const auto loose = Loose(a_gun, ammo);
			while (total > loose) {
				auto emptiest = a_pouch.end();
				for (auto it = a_pouch.begin(); it != a_pouch.end(); ++it) {
					if (it->ammo == ammo && (emptiest == a_pouch.end() || it->rounds < emptiest->rounds)) {
						emptiest = it;
					}
				}
				const auto excess = total - loose;
				if (excess >= emptiest->rounds) {
					total -= emptiest->rounds;
					a_pouch.erase(emptiest);
				} else {
					emptiest->rounds -= static_cast<Rounds>(excess);
					total = loose;
				}
			}
		}
	}

	Pouch& PouchOf(const Gun& a_gun)
	{
		const auto [it, added] = state.pouches.try_emplace(a_gun.weapon);
		if (added) {
			it->second = Fill(a_gun);
		}
		return it->second;
	}

	State                                    state;
	std::map<ID, std::size_t>                most;  // the most spares each gun had in this fight, not saved
	std::map<ID, ID>                         next;  // by weapon, the ammo chosen to go in next, not saved
	std::optional<Gun>                       last;
	ID                                       settled{ 0 };  // the weapon in hand, once its loaded rounds can be trusted
	float                                    quiet{ 0.0f };
	Gun                                      reloaded;  // as it was after the last swap
	float                                    sinceReload{ REPEAT_SECONDS };
};
