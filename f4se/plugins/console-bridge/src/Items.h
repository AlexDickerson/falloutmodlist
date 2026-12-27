#pragma once

#include "Order.h"

#include <filesystem>
#include <string>
#include <utility>
#include <vector>

// Answers questions about an item that nobody holds: it is put together in memory, and no reference, inventory or cell
// is involved. The game's own functions fit the parts, so the numbers are the ones a real item would have.
namespace Items
{
	// Each returns the answer as JSON, and why there is none. Call from any thread but the main one.
	std::pair<std::string, std::string> Describe(const Order::Request& a_request);
	std::pair<std::string, std::string> Render(const Order::Request& a_request, const std::filesystem::path& a_folder);
	std::pair<std::string, std::string> Roll(const Order::Request& a_request);

	// Puts things into the player's inventory. Unlike the others, this changes the game.
	std::pair<std::string, std::string> Give(const std::vector<Order::Gift>& a_gifts);
}
