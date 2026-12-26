#pragma once

// The part of a projectile record that decides how fast it flies.
struct Flight
{
	bool  travels{ false };  // false for a beam, which hits at once and whose speed means nothing
	float speed{ 0.0f };     // units per second
};

// Units per second, about 185 m/s. Slower rounds are grenades, missiles and gyrojets, which an underbarrel launcher can leave as the
// loaded round while the rifle fires. The slowest real bullet in the list, .455, flies at 14,000.
constexpr float SLOWEST_BULLET{ 13000.0f };

// What to multiply the speed of a shared projectile by, so it flies like the loaded round's own projectile.
constexpr float SpeedFactor(Flight a_fired, Flight a_round)
{
	const bool known = a_fired.travels && a_round.travels && a_fired.speed > 0.0f && a_round.speed >= SLOWEST_BULLET;
	return known ? a_round.speed / a_fired.speed : 1.0f;
}
