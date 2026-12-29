#pragma once

#include "Cells.h"

// The distant ground is drawn under the loaded cells too. So that it doesn't show through, the game lowers it by 3.3 m,
// in one rectangle: the whole grid. In an area that also covers cells that aren't loaded, where the distant ground is all
// there is. So here each piece of it gets its own rectangle, from Cells::Lower.
namespace DistantGround
{
	bool Install(const std::atomic<const Cells::Area*>& a_active);

	std::string Status();
}
