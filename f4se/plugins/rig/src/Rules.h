#pragma once

#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <map>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

// What a rig holds, and what is left of it during a fight. No game code in here, so it is tested without the game.
namespace Rules
{
	using ID = std::uint32_t;

	inline constexpr std::uint32_t LARGE_MAGAZINE{ 40 };     // more rounds than this take two pouches, as in Magazines
	inline constexpr std::uint32_t SIDEARM_PER_POUCH{ 2 };
	inline constexpr std::uint32_t STIMPAKS_PER_POUCH{ 2 };
	inline constexpr std::uint32_t AID_PER_POUCH{ 2 };
	inline constexpr std::uint32_t POCKET_MAGAZINES{ 1 };    // what a gun without a pouch still gets
	inline constexpr std::uint32_t POCKET_STIMPAKS{ 1 };     // without a rig
	inline constexpr std::uint32_t POCKET_GRENADES{ 1 };     // without a rig
	inline constexpr std::size_t   GUN_SLOTS{ 3 };           // primary 1, primary 2, sidearm: the inventory panel's first three
	inline constexpr std::size_t   SIDEARM{ 2 };

	inline bool LimitEnabled(bool a_setting, std::size_t a_layouts)
	{
		return a_setting && a_layouts != 0;
	}

	inline bool CarriedGun(std::uint32_t a_count, bool a_gun, bool a_thrown)
	{
		return a_count > 0 && a_gun && !a_thrown;
	}

	// Which gun a magazine pouch is for: 0 is nobody, the others are the gun slot plus one.
	using Use = std::uint8_t;

	// What kind of rig it is. Every copy of a rig shares one setup.
	struct Layout
	{
		std::uint32_t magazines{ 0 };  // pouches
		std::uint32_t stimpaks{ 0 };   // Stimpaks, not pouches
		std::uint32_t aid{ 0 };        // pouches
		std::uint32_t extra{ 0 };      // how many pouches can be added
		std::uint32_t grenades{ 0 };   // grenades or mines of any kind, one in each pouch
	};

	enum class Pouch : std::uint8_t
	{
		kMagazine,
		kStimpak,
		kAid,
		kGrenade
	};

	struct MagazinePouch
	{
		Use   use{ 0 };
		ID    ammo{ 0 };          // chosen for its magazines, 0 for the gun's standard ammo
		float packing{ 0.0f };    // seconds until its magazines are filled after a change of ammo, not saved

		constexpr MagazinePouch(int a_use = 0, ID a_ammo = 0) :
			use(static_cast<Use>(a_use)), ammo(a_ammo) {}

		bool operator==(const MagazinePouch&) const = default;
	};

	inline constexpr ID NOT_READY{ 0xFFFFFFFF };  // as in RigAPI.h

	struct Setup
	{
		std::vector<MagazinePouch> magazines;  // the rig's own pouches first, then the added ones
		std::vector<ID>  aid;                 // the item in each, 0 if none
		std::uint32_t    stimpakPouches{ 0 };  // added ones
		std::uint32_t    grenadePouches{ 0 };  // added ones

		bool operator==(const Setup&) const = default;
	};

	// Half for the first primary, so that the rig works before anyone opens the screen.
	inline Setup DefaultSetup(const Layout& a_layout)
	{
		Setup setup;
		setup.aid.resize(a_layout.aid);
		const auto first = (a_layout.magazines + 1) / 2;
		const auto sidearm = (a_layout.magazines - first + 1) / 2;
		for (std::uint32_t i = 0; i < a_layout.magazines; ++i) {
			setup.magazines.push_back(i < first ? Use{ 1 } : i < a_layout.magazines - sidearm ? Use{ 2 } : Use{ 3 });
		}
		return setup;
	}

	inline std::uint32_t Added(const Layout& a_layout, const Setup& a_setup)
	{
		const auto over = [](std::size_t a_has, std::uint32_t a_own) { return a_has > a_own ? static_cast<std::uint32_t>(a_has) - a_own : 0; };
		return over(a_setup.magazines.size(), a_layout.magazines) + over(a_setup.aid.size(), a_layout.aid) + a_setup.stimpakPouches + a_setup.grenadePouches;
	}

	// Versions 1 and 2 omitted the built-in counts. Use the original shipped
	// layout when known. A shorter list may have come from a custom layout.
	inline Layout LegacyBase(const Layout& a_current, const Setup& a_setup, ID a_original)
	{
		Layout base = a_current;
		if (a_original >= 0x800 && a_original <= 0x802) {
			base.magazines = 4 + 2 * (a_original - 0x800);
			base.aid = 1 + a_original - 0x800;
		}
		if (Added(base, a_setup) > 20) {
			base = a_current;
		}
		base.magazines = std::min(base.magazines, static_cast<ID>(a_setup.magazines.size()));
		base.aid = std::min(base.aid, static_cast<ID>(a_setup.aid.size()));
		return base;
	}

	// Resize the built-in prefix only. Return paid pouches that no longer fit.
	inline ID Fit(const Layout& a_layout, Setup& a_setup, const Layout& a_base)
	{
		ID free = a_layout.extra;
		const auto keep = [&](ID a_paid) {
			const auto kept = std::min(free, a_paid);
			free -= kept;
			return kept;
		};
		const auto resize = [&](auto& a_list, ID a_old, ID a_new) {
			a_list.resize(a_old + keep(static_cast<ID>(a_list.size()) - a_old));
			if (a_old > a_new) {
				a_list.erase(a_list.begin() + a_new, a_list.begin() + a_old);
			} else {
				a_list.insert(a_list.begin() + a_old, a_new - a_old, {});
			}
		};
		const auto paid = Added(a_base, a_setup);
		a_setup.stimpakPouches = keep(a_setup.stimpakPouches);
		a_setup.grenadePouches = keep(a_setup.grenadePouches);
		resize(a_setup.magazines, a_base.magazines, a_layout.magazines);
		resize(a_setup.aid, a_base.aid, a_layout.aid);
		for (auto& pouch : a_setup.magazines) {
			pouch = pouch.use <= GUN_SLOTS ? pouch : MagazinePouch{};
		}
		return paid - Added(a_layout, a_setup);
	}

	inline bool Add(const Layout& a_layout, Setup& a_setup, Pouch a_kind)
	{
		if (Added(a_layout, a_setup) >= a_layout.extra) {
			return false;
		}
		switch (a_kind) {
		case Pouch::kMagazine:
			a_setup.magazines.push_back(1);
			return true;
		case Pouch::kStimpak:
			++a_setup.stimpakPouches;
			return true;
		case Pouch::kAid:
			a_setup.aid.push_back(0);
			return true;
		case Pouch::kGrenade:
			++a_setup.grenadePouches;
			return true;
		}
		return false;
	}

	// Only added pouches come off.
	inline bool Remove(const Layout& a_layout, Setup& a_setup, Pouch a_kind, std::size_t a_index)
	{
		const auto take = [a_index](auto& a_list, std::uint32_t a_own) {
			if (a_index < a_own || a_index >= a_list.size()) {
				return false;
			}
			a_list.erase(a_list.begin() + static_cast<std::ptrdiff_t>(a_index));
			return true;
		};
		switch (a_kind) {
		case Pouch::kMagazine:
			return take(a_setup.magazines, a_layout.magazines);
		case Pouch::kStimpak:
			return a_setup.stimpakPouches > 0 && (--a_setup.stimpakPouches, true);
		case Pouch::kAid:
			return take(a_setup.aid, a_layout.aid);
		case Pouch::kGrenade:
			return a_setup.grenadePouches > 0 && (--a_setup.grenadePouches, true);
		}
		return false;
	}

	// The ammo chosen for each spare magazine this gun gets. Two slots with the same gun add up, because it shares its magazines.
	// Never none: Magazines lets a gun without any load from loose ammo freely, which would beat having a few.
	inline std::vector<ID> Loads(const Setup* a_setup, const std::array<ID, GUN_SLOTS>& a_guns, ID a_gun, std::uint32_t a_capacity)
	{
		std::vector<ID> loads;
		for (std::size_t slot = 0; a_setup && slot < GUN_SLOTS; ++slot) {
			if (a_gun == 0 || a_guns[slot] != a_gun) {
				continue;
			}
			for (const auto& pouch : a_setup->magazines) {
				if (pouch.use == slot + 1) {
					const auto each = slot == SIDEARM && a_capacity <= LARGE_MAGAZINE ? SIDEARM_PER_POUCH : 1;
					loads.insert(loads.end(), each, pouch.packing > 0.0f ? NOT_READY : pouch.ammo);
				}
			}
		}
		if (a_capacity > LARGE_MAGAZINE) {
			// Two pouches with the same choice make one magazine. Of two different ones, the one that isn't the standard counts.
			std::vector<ID> pairs, single;
			for (const auto load : loads) {
				if (const auto it = std::ranges::find(single, load); it != single.end()) {
					single.erase(it);
					pairs.push_back(load);
				} else {
					single.push_back(load);
				}
			}
			for (std::size_t i = 0; i + 1 < single.size(); i += 2) {
				pairs.push_back(std::max(single[i], single[i + 1]));
			}
			loads = std::move(pairs);
		}
		if (loads.size() < POCKET_MAGAZINES) {
			loads.resize(POCKET_MAGAZINES);
		}
		return loads;
	}

	inline std::uint32_t Magazines(const Setup* a_setup, const std::array<ID, GUN_SLOTS>& a_guns, ID a_gun, std::uint32_t a_capacity)
	{
		return static_cast<std::uint32_t>(Loads(a_setup, a_guns, a_gun, a_capacity).size());
	}

	// Gives a pouch to a gun slot, with this ammo in its magazines. Other ammo takes a_seconds for each magazine.
	inline bool Assign(Setup& a_setup, std::size_t a_pouch, ID a_use, ID a_ammo, float a_seconds)
	{
		if (a_pouch >= a_setup.magazines.size() || a_use > GUN_SLOTS) {
			return false;
		}
		auto&      pouch = a_setup.magazines[a_pouch];
		const auto old = pouch;
		pouch = { static_cast<int>(a_use), a_use != 0 ? a_ammo : 0 };
		pouch.packing = pouch.use == old.use && pouch.ammo == old.ammo ? old.packing :
		                pouch.ammo != old.ammo && a_use != 0           ? a_seconds * (a_use == SIDEARM + 1 ? SIDEARM_PER_POUCH : 1) :
		                                                                 0.0f;
		return true;
	}

	// Fills magazines after a change of ammo, one pouch after the other. True when the last one is done.
	inline bool Pack(Setup& a_setup, float a_seconds)
	{
		for (auto& pouch : a_setup.magazines) {
			if (pouch.packing > 0.0f) {
				pouch.packing = std::max(0.0f, pouch.packing - a_seconds);
				return pouch.packing == 0.0f && std::ranges::none_of(a_setup.magazines, [](const auto& a_pouch) { return a_pouch.packing > 0.0f; });
			}
		}
		return false;
	}

	// How many of each aid item are within reach. Everything else stays in the backpack.
	inline std::map<ID, std::uint32_t> Reach(const Layout* a_layout, const Setup* a_setup, ID a_stimpak)
	{
		std::map<ID, std::uint32_t> out;
		if (!a_layout || !a_setup) {
			out[a_stimpak] = POCKET_STIMPAKS;
			return out;
		}
		out[a_stimpak] = a_layout->stimpaks + a_setup->stimpakPouches * STIMPAKS_PER_POUCH;
		for (const auto item : a_setup->aid) {
			if (item != 0 && item != a_stimpak) {
				out[item] += AID_PER_POUCH;
			}
		}
		return out;
	}

	// How many grenades and mines can be thrown in a fight, of whatever kind is equipped.
	inline std::uint32_t Grenades(const Layout* a_layout, const Setup* a_setup)
	{
		return a_layout && a_setup ? a_layout->grenades + a_setup->grenadePouches : POCKET_GRENADES;
	}

	// Counts what is left on the rig during a fight. The items themselves never move.
	class Fight
	{
	public:
		struct Item
		{
			std::uint32_t left{ 0 };
			std::uint32_t carried{ 0 };  // when last looked at
			bool          started{ false };  // the game was told to go ahead with a use, not yet seen in the inventory
			float         waited{ 0.0f };
		};

		float peaceSeconds{ 5.0f };

		bool                      On() const { return on; }
		const std::map<ID, Item>& Items() const { return items; }
		std::uint32_t             GrenadesLeft() const { return grenades; }
		const std::map<ID, std::uint32_t>& Thrown() const { return thrown; }

		void Restore(bool a_on, std::map<ID, Item> a_items, std::uint32_t a_grenades)
		{
			on = a_on;
			items = std::move(a_items);
			grenades = a_grenades;
			thrown.clear();
			quiet = 0.0f;
		}

		// True if a fight started or ended. a_reach and a_grenades count only at the start, a_count is what the player carries of an item.
		template <class Reach, class Count>
		bool Update(bool a_inCombat, float a_seconds, Reach a_reach, std::uint32_t a_grenades, Count a_count)
		{
			const bool before = on;
			if (a_inCombat) {
				quiet = 0.0f;
				if (!on) {
					on = true;
					grenades = a_grenades;
					for (const auto& [id, most] : a_reach()) {
						const std::uint32_t carried = a_count(id);
						items[id] = { std::min(most, carried), carried };
					}
				}
			} else if (on && (quiet += a_seconds) >= peaceSeconds) {
				on = false;
				items.clear();
				thrown.clear();
			}
			for (auto& [id, item] : items) {
				Look(item, a_count(id));
				// The game can still call a use off, and then nothing goes missing.
				if (item.started && (item.waited += a_seconds) > 1.0f) {
					item.started = false;
				}
			}
			for (auto& [id, carried] : thrown) {
				const std::uint32_t now = a_count(id);
				grenades -= std::min(grenades, carried - std::min(carried, now));
				carried = now;
			}
			return on != before;
		}

		std::uint32_t Left(ID a_id) const
		{
			const auto it = items.find(a_id);
			return it == items.end() || it->second.left == 0 ? 0 : it->second.left - (it->second.started ? 1 : 0);
		}

		enum class Answer
		{
			kYes,
			kNotOnRig,
			kNoneLeft,
			kBusy  // the last use hasn't happened yet: while a menu pauses the game, it takes only one of several
		};

		// The player is about to use one.
		Answer Use(ID a_id, std::uint32_t a_carried)
		{
			if (!on) {
				return Answer::kYes;
			}
			const auto it = items.find(a_id);
			if (it == items.end()) {
				return Answer::kNotOnRig;
			}
			auto& item = it->second;
			Look(item, a_carried);
			if (Left(a_id) == 0) {
				return Answer::kNoneLeft;
			}
			if (item.started) {
				return Answer::kBusy;
			}
			item.started = true;
			item.waited = 0.0f;
			return Answer::kYes;
		}

		// The player is about to throw one. It is counted once it leaves the inventory, because a throw can be called off.
		bool Throw(ID a_id, std::uint32_t a_carried)
		{
			if (!on) {
				return true;
			}
			if (grenades == 0) {
				return false;
			}
			thrown.try_emplace(a_id, a_carried);
			return true;
		}

	private:
		// What goes missing came off the rig. What is picked up goes to the backpack.
		static void Look(Item& a_item, std::uint32_t a_carried)
		{
			if (a_carried < a_item.carried) {
				const auto gone = a_item.carried - a_carried;
				a_item.left -= std::min(a_item.left, gone);
				a_item.started = false;
			}
			a_item.carried = a_carried;
		}

		bool               on{ false };
		float              quiet{ 0.0f };
		std::map<ID, Item> items;
		std::uint32_t      grenades{ 0 };
		std::map<ID, std::uint32_t> thrown;  // the kinds thrown in this fight, and how many are carried
	};

	struct Saved
	{
		bool given{ false };
		ID returns{ 0 };
		ID worn{ 0 };
		std::map<ID, Setup> setups;
		Fight fight;
	};

	inline constexpr std::uint32_t RECORD_LIMIT{ 1000 };

	template <class Read, class Resolve, class Lookup>
	std::optional<Saved> ReadRecord(std::uint32_t a_version, std::uint32_t a_length, Read a_read, Resolve a_resolve, Lookup a_layout)
	{
		Saved saved;
		bool failed = false;
		const auto read = [&]() {
			ID value = 0;
			if (failed || a_length < sizeof(value) || !a_read(value)) {
				failed = true;
				return 0u;
			}
			a_length -= sizeof(value);
			return value;
		};
		const auto count = [&](unsigned a_words) {
			const auto value = read();
			failed |= value > (a_words == 1 ? 40u : RECORD_LIMIT) || value > a_length / (sizeof(ID) * a_words);
			return failed ? 0u : value;
		};
		const auto form = [&]() {
			const auto id = read();
			return id ? a_resolve(id) : 0u;
		};

		saved.given = read() != 0;
		for (auto left = count(a_version >= 3 ? 7 : a_version >= 2 ? 5 : 4); left && !failed; --left) {
			const auto id = form();
			Setup setup;
			setup.stimpakPouches = read();
			setup.grenadePouches = a_version >= 2 ? read() : 0;
			if (setup.stimpakPouches > 20 || setup.grenadePouches > 20) {
				return std::nullopt;
			}
			setup.magazines.resize(count(1));
			for (auto& pouch : setup.magazines) {
				pouch.use = static_cast<Use>(read());
			}
			if (a_version >= 4) {
				for (auto& pouch : setup.magazines) {
					pouch.ammo = form();
				}
			}
			setup.aid.resize(count(1));
			for (auto& item : setup.aid) {
				item = form();
			}
			const auto rig = a_layout(id);
			Layout base;
			if (a_version >= 3) {
				base.magazines = read();
				base.aid = read();
			} else {
				base = LegacyBase(rig ? rig->layout : Layout{ 20, 0, 20 }, setup, rig ? rig->original : 0);
			}
			if (failed || base.magazines > 20 || base.aid > 20 ||
				base.magazines > setup.magazines.size() || base.aid > setup.aid.size() ||
				Added(base, setup) > 20) {
				return std::nullopt;
			}
			if (rig) {
				saved.returns += Fit(rig->layout, setup, base);
				saved.setups[id] = std::move(setup);
			} else {
				saved.returns += Added(base, setup);
			}
		}
		const bool on = read() != 0;
		std::map<ID, Fight::Item> items;
		for (auto left = count(3); left && !failed; --left) {
			const auto id = form();
			const auto have = read();
			const auto carried = read();
			if (id) {
				items[id] = { have, carried };
			}
		}
		const auto grenades = a_version >= 2 ? read() : POCKET_GRENADES;
		if (a_version >= 3) {
			const auto pending = read();
			if (pending > 20 * RECORD_LIMIT - saved.returns) {
				return std::nullopt;
			}
			saved.returns += pending;
			const auto worn = form();
			if (worn && a_layout(worn)) {
				saved.worn = worn;
			}
		}
		if (failed || a_length || grenades > 40) {
			return std::nullopt;
		}
		saved.fight.Restore(on, std::move(items), grenades);
		return saved;
	}

	struct LayoutLine
	{
		std::string plugin;
		ID          form{ 0 };
		Layout      layout;
	};

	// "plugin.esp|000800|4|2|1|1|2": magazine pouches, Stimpaks, consumable pouches, pouches that can be added, grenades.
	inline std::optional<LayoutLine> ParseLine(std::string_view a_line)
	{
		if (a_line.ends_with('\r')) {
			a_line.remove_suffix(1);
		}
		std::vector<std::string_view> parts;
		for (std::size_t start = 0; !a_line.starts_with('#');) {
			const auto end = a_line.find('|', start);
			parts.push_back(a_line.substr(start, end == std::string_view::npos ? end : end - start));
			if (end == std::string_view::npos) {
				break;
			}
			start = end + 1;
		}
		if (parts.size() != 7 || parts[0].empty()) {
			return std::nullopt;
		}
		std::array<std::uint32_t, 6> numbers{};
		for (std::size_t i = 0; i < numbers.size(); ++i) {
			const std::uint32_t base = i == 0 ? 16 : 10;
			if (parts[i + 1].empty() || parts[i + 1].size() > 6) {
				return std::nullopt;
			}
			for (const char c : parts[i + 1]) {
				const std::uint32_t digit = c >= '0' && c <= '9' ? c - '0' : c >= 'A' && c <= 'F' ? c - 'A' + 10 : c >= 'a' && c <= 'f' ? c - 'a' + 10 : 99;
				if (digit >= base) {
					return std::nullopt;
				}
				numbers[i] = numbers[i] * base + digit;
			}
			if (i > 0 && numbers[i] > 20) {  // more doesn't fit on the screen
				return std::nullopt;
			}
		}
		return LayoutLine{ std::string{ parts[0] }, numbers[0], { numbers[1], numbers[2], numbers[3], numbers[4], numbers[5] } };
	}
}
