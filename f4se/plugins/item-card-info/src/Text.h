#pragma once

#include <format>
#include <string>

// How an ammo's flat armor pierce changes the target's armor, such as "-25". Empty if it does nothing.
// AmmoModifiers ignores a negative pierce, so that counts as nothing too.
inline std::string ArmorText(float a_pierce)
{
	return a_pierce > 0.0f ? std::format("-{:g}", a_pierce) : std::string{};
}
