#pragma once

#include <string_view>

namespace PRISMA_UI_API
{
	class IVPrismaUI11;
}

// Our own page for the workbenches and crafting stations. The game's menu keeps running underneath, hidden, and keeps every rule: which
// parts fit, what they need, taking the materials and changing the item. The page only shows its lists and passes the
// choices on. Main thread only.
namespace Bench
{
	void Start(PRISMA_UI_API::IVPrismaUI11& a_prisma);

	// Loads the page, so that it is ready at the first bench.
	void Load();

	// Every frame, from the player's update.
	void Update();

	// A menu of the game opened or closed. Others than those of the stations are ignored.
	void MenuChanged(std::string_view a_menu, bool a_opening);
}
