#pragma once

#include <algorithm>
#include <charconv>
#include <cstdint>
#include <map>
#include <numeric>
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
	};

	struct Loaded
	{
		ID     ammo{ 0 };
		Rounds rounds{ 0 };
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

	// Spare magazines, without the empty ones.
	using Pouch = std::vector<Rounds>;

	struct State
	{
		bool                          tracking{ false };
		std::map<std::pair<ID, ID>, Pouch> pouches;  // by weapon and ammo
		std::map<ID, Loaded>          loaded;   // by weapon, so that drawing it again doesn't fill it
	};

	enum class Change
	{
		kNone,
		kStarted,
		kEnded
	};

	static constexpr float REPEAT_SECONDS{ 0.75f };

	float peaceSeconds{ 5.0f };

	// A later scan can't add magazines to a pouch once it has been filled.
	bool NeedsRig(const std::optional<Gun>& a_gun, bool a_inCombat) const
	{
		return a_gun && (state.tracking ? a_gun->spares > 0 : a_inCombat || Fired(a_gun)) &&
		       !state.pouches.contains({ a_gun->weapon, a_gun->ammo });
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
				state = {};
				most.clear();
				change = Change::kEnded;
			}
		}

		if (!a_gun) {
			settled = 0;
		} else if (state.tracking) {
			if (sameWeapon && !sameAmmo && last->spares > 0 && last->loaded > 0) {
				// Switched to another round: the magazine that was in the gun is a spare now.
				PouchOf(*last).push_back(last->loaded);
			}
			if (a_gun->spares > 0) {
				auto& pouch = PouchOf(*a_gun);
				Fit(pouch, Loose(*a_gun));
				auto& count = most[{ a_gun->weapon, a_gun->ammo }];
				count = std::max(count, pouch.size());
			}
			// A gun that was just drawn reads as empty until the game has filled it.
			if (fired || a_gun->loaded > 0 || settled == a_gun->weapon) {
				settled = a_gun->weapon;
				state.loaded[a_gun->weapon] = { a_gun->ammo, a_gun->loaded };
			}
		}
		last = a_gun;
		return change;
	}

	// The spare magazines of this gun. Outside a fight, what they would be.
	Pouch Spares(const Gun& a_gun) const
	{
		if (state.tracking) {
			if (const auto it = state.pouches.find({ a_gun.weapon, a_gun.ammo }); it != state.pouches.end()) {
				auto pouch = it->second;
				Fit(pouch, Loose(a_gun));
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
			if (const auto it = most.find({ a_gun.weapon, a_gun.ammo }); it != most.end()) {
				slots = std::max(slots, it->second);
			}
		}
		return std::min(slots, a_gun.spares);
	}

	// Not if every spare is emptier than the magazine in the gun. With no spares left, loose ammo is used.
	bool CanReload(const Gun& a_gun) const
	{
		if (!state.tracking || a_gun.spares == 0) {
			return true;
		}
		const auto spares = Spares(a_gun);
		return spares.empty() || std::ranges::max(spares) > a_gun.loaded;
	}

	// Whether a reload now would use loose ammo, because every spare magazine is used up.
	bool OutOfSpares(const Gun& a_gun) const
	{
		return state.tracking && a_gun.spares > 0 && Spares(a_gun).empty();
	}

	// Swaps in the fullest spare and returns its rounds. Nothing if the game should fill the gun itself.
	std::optional<Rounds> Reload(const Gun& a_gun)
	{
		if (!state.tracking || a_gun.spares == 0) {
			return std::nullopt;
		}
		// Some reload animations end twice, a fraction of a second apart. The second time nothing is swapped.
		if (sinceReload < REPEAT_SECONDS && reloaded.weapon == a_gun.weapon && reloaded.loaded == a_gun.loaded) {
			return a_gun.loaded;
		}
		auto& pouch = PouchOf(a_gun);
		Fit(pouch, Loose(a_gun));
		const auto fullest = std::ranges::max_element(pouch);
		if (fullest == pouch.end() || *fullest <= a_gun.loaded) {
			return std::nullopt;
		}
		const auto rounds = *fullest;
		if (a_gun.loaded > 0) {
			*fullest = a_gun.loaded;
		} else {
			pouch.erase(fullest);
		}
		reloaded = a_gun;
		reloaded.loaded = rounds;
		sinceReload = 0.0f;
		return rounds;
	}

	// The rounds left in a gun that was put away during this fight.
	std::optional<Rounds> Draw(ID a_weapon, ID a_ammo) const
	{
		const auto it = state.loaded.find(a_weapon);
		if (!state.tracking || it == state.loaded.end() || it->second.ammo != a_ammo) {
			return std::nullopt;
		}
		return it->second.rounds;
	}

	const State& GetState() const { return state; }

	void SetState(State a_state)
	{
		state = std::move(a_state);
		most.clear();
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

	static Rounds Loose(const Gun& a_gun) { return a_gun.carried > a_gun.loaded ? a_gun.carried - a_gun.loaded : 0; }

	static Pouch Fill(const Gun& a_gun)
	{
		Pouch pouch;
		for (auto loose = Loose(a_gun); loose > 0 && a_gun.capacity > 0 && pouch.size() < a_gun.spares;) {
			pouch.push_back(std::min(a_gun.capacity, loose));
			loose -= pouch.back();
		}
		return pouch;
	}

	// Ammo can also go by being dropped, sold or fired from another gun. The emptiest magazines go first.
	static void Fit(Pouch& a_pouch, Rounds a_loose)
	{
		auto total = std::accumulate(a_pouch.begin(), a_pouch.end(), std::uint64_t{ 0 });
		while (total > a_loose) {
			const auto emptiest = std::ranges::min_element(a_pouch);
			const auto excess = total - a_loose;
			if (excess >= *emptiest) {
				total -= *emptiest;
				a_pouch.erase(emptiest);
			} else {
				*emptiest -= static_cast<Rounds>(excess);
				total = a_loose;
			}
		}
	}

	Pouch& PouchOf(const Gun& a_gun)
	{
		const auto [it, added] = state.pouches.try_emplace({ a_gun.weapon, a_gun.ammo });
		if (added) {
			it->second = Fill(a_gun);
		}
		return it->second;
	}

	State                                    state;
	std::map<std::pair<ID, ID>, std::size_t> most;  // the most spares each gun had in this fight, not saved
	std::optional<Gun>                       last;
	ID                                       settled{ 0 };  // the weapon in hand, once its loaded rounds can be trusted
	float                                    quiet{ 0.0f };
	Gun                                      reloaded;  // as it was after the last swap
	float                                    sinceReload{ REPEAT_SECONDS };
};
