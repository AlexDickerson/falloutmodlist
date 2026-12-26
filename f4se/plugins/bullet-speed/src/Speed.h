#pragma once

// The part of a projectile record that decides how fast it flies.
struct Flight
{
	bool  travels{ false };  // false for a beam, which hits at once and whose speed means nothing
	float speed{ 0.0f };     // units per second
};

// What to multiply the speed of a shared projectile by, so it flies like the loaded round's own projectile.
constexpr float SpeedFactor(Flight a_fired, Flight a_round)
{
	const bool known = a_fired.travels && a_round.travels && a_fired.speed > 0.0f && a_round.speed > 0.0f;
	return known ? a_round.speed / a_fired.speed : 1.0f;
}
