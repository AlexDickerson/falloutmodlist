#pragma once

#include <algorithm>
#include <cctype>
#include <initializer_list>
#include <string>
#include <string_view>

// Which parts of a gun can be swapped without a workbench. No game code in here, so it is tested without the game.
//
// Gun mods bring over a thousand attachment points of their own, so there is no list of them. The names say what they
// are: "[Muzzle] Flash Hider" on the part, "ap_MK18_Muzzle" on the point. What neither name explains stays at the bench.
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

	// The label many mods put in front of a part's name, "[Muzzle] Flash Hider". False if it says nothing by itself.
	inline bool FromLabel(std::string_view a_partName, Kind& a_kind)
	{
		const auto end = a_partName.find(']');
		if (!a_partName.starts_with('[') || end == a_partName.npos) {
			return false;
		}
		const auto label = detail::Lower(a_partName.substr(1, end - 1));
		if (label == "underbarrel") {  // not a barrel
			a_kind = Kind::kRail;
		} else if (detail::HasAny(label, { "stock", "barrel", "receiver", "handguard", "forearm", "pistol grip", "rear grip", "reticle", "magnification", "trigger", "ammo", "perk", "paint", "skin", "material", "buffer", "bolt", "frame", "slide" })) {
			a_kind = Kind::kBench;
		} else if (detail::HasAny(label, { "muzzle", "suppressor", "brake" })) {
			a_kind = Kind::kMuzzle;
		} else if (label == "mag" || label == "magazine") {
			a_kind = Kind::kMagazine;
		} else if (detail::HasAny(label, { "sight", "optic", "magnifier" })) {
			a_kind = Kind::kSight;
		} else if (detail::HasAny(label, { "rail", "foregrip", "laser", "flashlight", "bipod" }) || label == "lam") {
			a_kind = Kind::kRail;
		} else {
			return false;
		}
		return true;
	}

	inline Kind FromPoint(std::string_view a_editorID)
	{
		using detail::HasAny;
		// Laser sights go on a rail, and a sight that sits on the handguard is still a sight.
		const auto id = detail::Lower(a_editorID);
		if (HasAny(id, { "reticle", "overlay", "color", "damage", "dmg", "ammo", "shell", "paint", "skin", "material", "perk", "legend", "texture", "sticker", "charm", "velcro", "camo", "blueprint", "receiver", "melee", "internal", "obsolete", "glow", "zoom", "magnification", "scopepower", "speed", "anim", "firemode", "magmode", "railguide", "magwell", "stock", "pistolgrip" })) {
			return Kind::kBench;
		}
		if (HasAny(id, { "lasersight", "tacticalrail" })) {
			return Kind::kRail;
		}
		if (HasAny(id, { "scope", "sight", "optic", "magnifier", "dovetail", "-rmr", "deltapoint" })) {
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
			return HasAny(name, { "flashlight", "flash light", "laser", "bipod", "foregrip", "no accessory" }) ? Kind::kRail : Kind::kBench;
		}
		// The label of the part is the better witness: some mods hang other things on a point named after a rail.
		auto kind = FromPoint(a_editorID);
		if (!FromLabel(a_partName, kind) && kind == Kind::kBench && HasAny(name, { "flashlight", "laser pointer", "rail attachment", "barrel attachment" })) {
			kind = Kind::kRail;
		}
		if (kind == Kind::kRail && (name.ends_with(" stock") || name.ends_with(" barrel"))) {
			kind = Kind::kBench;
		}
		return kind;
	}

	inline const char* Label(Kind a_kind)
	{
		switch (a_kind) {
		case Kind::kSight:
			return "Sight";
		case Kind::kMuzzle:
			return "Muzzle";
		case Kind::kMagazine:
			return "Magazine";
		case Kind::kRail:
			return "Rail";
		default:
			return "";
		}
	}
}
