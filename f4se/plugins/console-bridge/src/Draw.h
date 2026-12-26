#pragma once

#include "Order.h"

#include <chrono>
#include <cstdint>
#include <filesystem>
#include <functional>
#include <span>
#include <string>
#include <utility>
#include <vector>

// Draws models that aren't in the world into a picture of its own. It uses the game's meshes and textures on the graphics
// card, but its own camera, light and shaders, so nothing of the running game is touched, and it also works while
// the game leaves out drawing the world.
namespace Draw
{
	struct Shape
	{
		std::string   name;
		std::uint32_t triangles{ 0 };
		std::string   left;  // why it isn't in the picture, or nothing
	};

	struct Tile
	{
		std::string_view view;
		std::uint32_t    x{ 0 }, y{ 0 }, width{ 0 }, height{ 0 };  // pixels in the picture
		float            across{ 0 }, tall{ 0 };                   // game units
	};

	struct Result
	{
		std::string              error;
		std::vector<Shape>       shapes;
		std::vector<std::string> missing;  // textures that aren't there
		std::vector<std::pair<std::string, int>> soft;  // textures less sharp than in their file, and how often they are halved
		std::vector<Tile>        tiles;
		std::uint32_t            width{ 0 }, height{ 0 };
		float                    scale{ 0 };       // pixels per game unit
		double                   mainThread{ 0 };  // milliseconds in all, and in the longest step
		double                   longest{ 0 };
	};

	// Runs work on the game's main thread and waits. Returns why it didn't run, or nothing.
	using OnMainThread = std::function<std::string(const std::function<void()>&)>;

	// Call from any thread but the main one, with models that nothing else uses. They are drawn in one place, each as it lies in its file.
	Result Models(std::span<const RE::NiPointer<RE::NiAVObject>> a_models, const Order::Request& a_request, const std::filesystem::path& a_file, const OnMainThread& a_main);
}
