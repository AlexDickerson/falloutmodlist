#pragma once

// Which fly-by sound to play: the loaded round's own, when both it and the fired projectile have one of the two pass-by
// sounds, the supersonic crack or the plain one. Anything else, such as a rocket or a silent projectile, keeps its own.
template <class T>
constexpr T* PassBySound(T* a_fired, T* a_round, const T* a_crack, const T* a_plain)
{
	const auto isPassBy = [&](const T* a_sound) { return a_sound && (a_sound == a_crack || a_sound == a_plain); };
	return isPassBy(a_fired) && isPassBy(a_round) ? a_round : a_fired;
}
