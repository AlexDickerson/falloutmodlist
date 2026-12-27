#pragma once

#include <set>

// Models as the game has them in memory, for the pictures that it draws for our pages.
namespace GameModel
{
	// The game shows its picture this much wider than it drew it, about the middle of the screen. Measured on
	// pictures of two guns at 3840x2160; the height is right.
	inline constexpr float STRETCH{ 1.048f };

	struct Box
	{
		RE::NiPoint3 low{ 1e30f, 1e30f, 1e30f };
		RE::NiPoint3 high{ -1e30f, -1e30f, -1e30f };

		void Add(const RE::NiPoint3& a_point)
		{
			low = { (std::min)(low.x, a_point.x), (std::min)(low.y, a_point.y), (std::min)(low.z, a_point.z) };
			high = { (std::max)(high.x, a_point.x), (std::max)(high.y, a_point.y), (std::max)(high.z, a_point.z) };
		}
		bool Empty() const { return low.x > high.x; }
	};

	// The points of a shape as its model file has them. Empty if they can't be read.
	std::vector<RE::NiPoint3> Points(RE::BSTriShape& a_shape);

	// Not laser beams and glows.
	bool Solid(const RE::BSTriShape& a_shape);

	// The shapes in and below a_object whose cut-out texture leaves nothing of them. Some guns hide parts this way that
	// don't belong to what is fitted. Not while holding a lock that the game's drawing waits for.
	void SeeThrough(std::set<const RE::BSTriShape*>& a_out, RE::NiAVObject& a_object);

	// What shows of a_object and below, as seen from a_root.
	void Measure(Box& a_box, const RE::NiTransform& a_root, RE::NiAVObject& a_object);

	// Turns the longest side across the picture and the thinnest away from it, as Parts::Framed does.
	RE::NiMatrix3 Flat(const Box& a_box, bool a_muzzleLeft);
}
