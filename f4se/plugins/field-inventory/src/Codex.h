#pragma once

#include <cstdint>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

// The game's side of the encyclopedia page (codex.js): what the player has killed and picked up, which follows the save
// game, and the models of things they don't carry. Which record belongs to which page is in codexdata.js. A record is
// known there by its key, its plugin in lower case and its ID in that plugin, such as "fallout4.esm|01F278".
namespace Codex
{
	inline constexpr std::uint32_t RECORD{ 'CODX' };
	inline constexpr std::uint32_t VERSION{ 1 };

	// Listens for kills and items.
	void Start();

	void Save(const F4SE::SerializationInterface* a_save);
	void Load(const F4SE::SerializationInterface* a_save);
	void Clear();

	// What was found, as JSON. What the player carries counts too, however it got there.
	std::string Progress(RE::PlayerCharacter& a_player);

	// Null if the plugin isn't in the load order.
	RE::TESForm* Find(std::string_view a_key);

	struct Model
	{
		std::vector<std::string>   files;
		std::vector<RE::TESFormID> swaps;  // material swap records, a later one wins
	};

	// The parts a gun has when the game makes one without choosing any.
	std::vector<const RE::BGSMod::Attachment::Mod*> StandardParts(const RE::TESObjectWEAP& a_weapon);
	Model                                           GunModel(RE::TESObjectWEAP& a_weapon);
	Model                                           ItemModel(RE::TESAmmo& a_ammo);

	// How armor looks when it is worn. a_keys has armor and paths of models, split by ";". The first one that covers a part
	// of the body wins there, so the skin comes last.
	Model WornModel(std::string_view a_keys);

	// How much of the target's armor this round ignores. AmmoModifiers.esp has it.
	float Pierce(const RE::TESAmmo& a_ammo);

	// A gun's numbers with its standard parts, without what the round adds.
	struct GunNumbers
	{
		float        damage;
		float        speed;
		float        weight;
		std::int32_t magazine;
		std::int32_t pellets;
	};
	GunNumbers Numbers(const RE::TESObjectWEAP& a_weapon);
}
