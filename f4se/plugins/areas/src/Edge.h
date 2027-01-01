#pragma once

#include "Outline.h"

// A low band of haze along the outline. It fades in as the player comes near and is gone from further away.
//
// The cards are our own model, copied once and moved along the edge. They hang in the scene directly, so there is no plugin file
// (ESP) and nothing in the save.
namespace Edge
{
	// Every frame while the player is in an area of the Commonwealth.
	void Show(const Outline::Area& a_area, const RE::NiPoint3& a_player, float a_delta);

	void Hide();
}
