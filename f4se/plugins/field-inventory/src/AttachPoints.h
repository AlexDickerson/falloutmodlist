#pragma once

#include <algorithm>
#include <cctype>
#include <initializer_list>
#include <string>
#include <string_view>

// Which parts of a gun can be swapped without a workbench. No game code in here, so it is tested without the game.
//
// Gun mods bring over a thousand attachment points of their own, so there is no list of them. Their editor IDs say what
// they are, such as "ap_MK18_Muzzle". What an ID doesn't explain stays at the bench. The names of the parts are for the
// player and get rewritten, so they only count on the few points that hold a bit of everything.
namespace AttachPoints
{
	enum class Kind
	{
		kBench,
		kSight,
		kMuzzle,
		kMagazine,
		kRail
	};

	namespace detail
	{
		inline std::string Lower(std::string_view a_text)
		{
			std::string out{ a_text };
			std::ranges::transform(out, out.begin(), [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
			return out;
		}

		inline bool HasAny(std::string_view a_text, std::initializer_list<std::string_view> a_words)
		{
			return std::ranges::any_of(a_words, [&](std::string_view a_word) { return a_text.find(a_word) != a_text.npos; });
		}
	}

	inline Kind FromPoint(std::string_view a_editorID)
	{
		using detail::HasAny;
		// Laser sights go on a rail, and a sight that sits on the handguard is still a sight.
		const auto id = detail::Lower(a_editorID);
		if (HasAny(id, { "reticle", "overlay", "color", "damage", "dmg", "ammo", "shell", "paint", "skin", "material", "perk", "legend", "texture", "sticker", "charm", "velcro", "camo", "blueprint", "receiver", "melee", "internal", "obsolete", "glow", "zoom", "magnification", "scopepower", "speed", "anim", "firemode", "magmode", "railguide", "magwell", "stock", "pistolgrip" }) || id.ends_with("rmrmount")) {
			return Kind::kBench;
		}
		if (HasAny(id, { "lasersight", "tacticalrail" })) {
			return Kind::kRail;
		}
		if (HasAny(id, { "scope", "sight", "optic", "magnifier", "dovetail", "rmr", "deltapoint", "micro", "mount_um3" }) || id.ends_with("_iron") || id.ends_with("ta51mount") || id.ends_with("qrp2mount")) {
			return Kind::kSight;
		}
		if (HasAny(id, { "handguard" })) {
			return Kind::kBench;
		}
		if (HasAny(id, { "muzzle", "suppressor", "gun_null-", "_brake" })) {
			return Kind::kMuzzle;
		}
		if (HasAny(id, { "rail", "foregrip", "laser", "flashlight", "bipod", "underbarrel", "tactical", "attachments", "tacattach" }) || id.ends_with("_lam")) {
			return Kind::kRail;
		}
		if (HasAny(id, { "_mag_", "magazine", "magtube" }) || id.ends_with("_mag")) {
			return Kind::kMagazine;
		}
		return Kind::kBench;
	}

	inline Kind Classify(std::string_view a_editorID, std::string_view a_partName)
	{
		using detail::HasAny;
		const auto id = detail::Lower(a_editorID);
		const auto name = detail::Lower(a_partName);
		if (HasAny(id, { "reticle", "overlay", "paint", "skin", "material", "ammo", "damage", "perk", "receiver", "melee" })) {
			return Kind::kBench;
		}
		// These points hold lights and lasers, but also charms and targeting computers.
		if (id.ends_with("accessory")) {
			return name == "none" || HasAny(name, { "flashlight", "flash light", "laser", "bipod", "foregrip", "no accessory" }) ? Kind::kRail : Kind::kBench;
		}
		const auto kind = FromPoint(a_editorID);
		if (kind == Kind::kBench && HasAny(name, { "flashlight", "laser pointer", "rail attachment", "barrel attachment" })) {
			return Kind::kRail;
		}
		// One gun's rail points also hold its stocks and barrels.
		if (kind == Kind::kRail && (name.ends_with("stock") || name.ends_with(" barrel"))) {
			return Kind::kBench;
		}
		return kind;
	}

	// What the page calls a point. A gun can have several rails and sights.
	inline std::string Label(Kind a_kind, std::string_view a_editorID)
	{
		using detail::HasAny;
		const auto id = detail::Lower(a_editorID);
		switch (a_kind) {
		case Kind::kSight:
			return HasAny(id, { "magnifier" })              ? "Magnifier" :
			       HasAny(id, { "rearsight", "sight_rear" }) ? "Rear sight" :
			       HasAny(id, { "frontsight", "sight_front", "scope_front", "frontscope" }) ? "Front sight" :
			       HasAny(id, { "rmr", "deltapoint", "mountsight", "mountedsight", "microsight" }) ? "Second sight" :
			                                                   "Sight";
		case Kind::kMuzzle:
			return "Muzzle";
		case Kind::kMagazine:
			return "Magazine";
		case Kind::kRail:
			return HasAny(id, { "foregrip" })      ? "Foregrip" :
			       HasAny(id, { "laser", "_lam" }) ? "Laser" :
			       HasAny(id, { "flashlight" })    ? "Flashlight" :
			       HasAny(id, { "bipod" })         ? "Bipod" :
			       HasAny(id, { "underbarrel" })   ? "Underbarrel" :
			       HasAny(id, { "left", "raill" }) && !HasAny(id, { "raillower" }) ? "Left rail" :
			       HasAny(id, { "right", "railr" }) ? "Right rail" :
			       HasAny(id, { "upper", "top" })   ? "Top rail" :
			       HasAny(id, { "lower", "bottom", "under" }) ? "Lower rail" :
			                                          "Rail";
		default:
			return "";
		}
	}
}
