#pragma once

// Containers, companions and vendors on the panel's page. The game's own menu stays open behind it, unseen, and does
// the work through its own functions, so theft, weight limits, quest items and prices follow the game's rules.
// On a gamepad, or before the page has loaded, the game's menu is shown as usual. Main thread only, except where noted.
namespace PRISMA_UI_API
{
	class IVPrismaUI11;
}

namespace Transfer
{
	// What this needs from the panel.
	struct Panel
	{
		PRISMA_UI_API::IVPrismaUI11* prisma;
		std::uint64_t (*view)();                          // 0 until the page is ready
		void (*close)();                                  // closes the panel's own pages
		std::string (*place)(const RE::PlayerCharacter&);  // the name of the place the player is at
		std::array<std::uint8_t, 3> (*color)();           // the HUD's
		const char* (*refuses)(const RE::BGSInventoryItem&, std::uint32_t a_stackID);  // why the player can't equip a stack, or null
	};

	// Once, after the game has loaded its data.
	void Start(const Panel& a_panel, bool a_containers, bool a_vendors);

	// Once for each new page.
	void Bind(std::uint64_t a_view);

	// Whether one of these screens is on the page now.
	bool Showing();
}
