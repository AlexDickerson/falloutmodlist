#pragma once

#include "Awareness.h"

// Two behind every doorway: when the player holes up in a room, the enemies who fight them together cover the ways in,
// wait, and go in through all of them at once. Floor.h finds the rooms, Squad.h makes the plan, Orders.h sends the
// enemies. This connects them to the game. Main thread only.
namespace Squads
{
	struct Settings
	{
		bool  enabled{ true };
		float share{ 1.0f };  // how many of the chances to do this they take
	};

	void Set(const Settings& a_settings);

	struct Suspicion
	{
		Awareness::Key enemy{ 0 };
		Point          place;
	};

	// Each frame, with everyone who fights the player. Returns who now suspects the player in another place than before.
	std::vector<Suspicion> Update(RE::PlayerCharacter& a_player, const std::vector<Awareness::Member>& a_members, float a_now);

	void Clear();
}
