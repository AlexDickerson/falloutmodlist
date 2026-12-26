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

	// What was found, as JSON without the braces around it. What the player carries counts too, however it got there.
	std::string Progress(RE::PlayerCharacter& a_player);

	// The numbers and models of guns, armor and rounds, by their keys split by ";", as JSON. They are the ones the records
	// have now, a gun's with its standard parts, so a change to the balance needs no new page data.
	std::string Facts(std::string_view a_keys);

	// The models of what someone wears, as JSON. a_keys has armor and races, split by ";". The first one that covers
	// a part of the body wins there, so the skin comes last, and then the race, for the head.
	std::string Look(std::string_view a_keys);
}
