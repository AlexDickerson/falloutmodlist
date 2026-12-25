#pragma once

#include "Awareness.h"

// What the parts of this plugin that talk to the game share.
namespace Game
{
	inline constexpr float UNITS_PER_METER{ 70.0f };

	template <class T>
	T& Field(void* a_object, std::ptrdiff_t a_offset)
	{
		return *reinterpret_cast<T*>(static_cast<std::byte*>(a_object) + a_offset);
	}

	inline Point ToPoint(const RE::NiPoint3& a_point) { return { a_point.x, a_point.y, a_point.z }; }

	inline RE::NiPoint3 ToGame(const Point& a_point) { return { a_point.x, a_point.y, a_point.z }; }

	inline Awareness::Key ToKey(const void* a_pointer) { return reinterpret_cast<Awareness::Key>(a_pointer); }
}
