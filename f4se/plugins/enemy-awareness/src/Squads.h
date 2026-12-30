#pragma once

#include "Awareness.h"

// Two behind every doorway: when the player holes up in a room, the enemies who fight them together cover the ways in,
// wait, and go in through all of them at once. Floor.h finds the rooms, Squad.h makes the plan, Orders.h sends the
// enemies. Flank.h is the plan against a player who shoots from the open and slips away,
// and Sweep.h the one for looking for a player who got away. This connects them to the
// game. Main thread only.
namespace Squads
{
	struct Settings
	{
		bool  enabled{ true };
		float share{ 1.0f };  // how many of the chances to do this they take
		bool  flank{ true };  // the same for going around a player who shot and slipped away
		float flankShare{ 1.0f };
		bool  sweep{ true };  // the same for checking the rooms in pairs once the player is gone
		float sweepShare{ 1.0f };
		bool  fallBack{ true };  // the same for leaving a room that the player rushes into
		float fallBackShare{ 1.0f };
		bool  retreat{ true };  // the same for the last two going back to friends
		float retreatShare{ 1.0f };
		bool  trial{ false };  // settings file only

		bool AnyPlan() const { return enabled || flank || sweep || retreat; }
	};

	void Set(const Settings& a_settings);

	struct Suspicion
	{
		Awareness::Key enemy{ 0 };
		Point          place;
	};

	// Each frame, with everyone who fights the player. Returns who now suspects the player in another place than before.
	std::vector<Suspicion> Update(RE::PlayerCharacter& a_player, const std::vector<Awareness::Member>& a_members, float a_now);

	// An enemy raised the alarm over a body here. Those who come looking check the rooms around it.
	void Alarm(const Point& a_place, float a_now);

	// Somebody died quietly here. Whoever heard it goes to that spot and looks, as long as nobody knows about the player.
	void Fell(const Point& a_place, float a_now);

	// Whether the last ones of any squad are on their way back to friends.
	bool IsRetreating();

	// Which squads are going through the rooms right now.
	std::vector<Awareness::Key> Checking();

	void Clear();
}
