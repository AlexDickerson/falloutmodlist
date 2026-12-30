#pragma once

// The radial menu, laid out after STALKER 2's: hold the favorites key, point with the mouse, let go. It takes the place of the game's
// favorites. Time runs slower while it is open. Its page has neither the keyboard nor the mouse, so the player can keep
// walking; the DLL reads the mouse and tells the page which slice is chosen.
namespace PRISMA_UI_API
{
	class IVPrismaUI11;
}

namespace Radial
{
	// What this needs from the rest of the plugin. All but the first two run in F4SE's tasks.
	struct Panel
	{
		PRISMA_UI_API::IVPrismaUI11* prisma;
		bool (*allowed)(const RE::ButtonEvent&);  // whether the game would let a favorite's key through now
		bool (*free)();                           // no page of the panel is open
		std::string (*weapons)();                 // the weapons in the slots and the slots' keys, as fields of a JSON object
		void (*take)(std::size_t a_slot);         // draws the weapon in a slot
		bool (*nextMode)(std::size_t a_slot);     // the next fire mode of the gun in a slot
		void (*use)(RE::TESFormID a_aid);         // uses one of an aid item
		std::array<std::uint8_t, 3> (*color)();   // the HUD's
	};

	// Once, after the game has loaded its data.
	void Start(const Panel& a_panel);

	// The settings in MCM. A task.
	void LoadSettings();

	// Whenever a game has loaded: makes the page, and puts our keys before those of the game and other plugins.
	void Load();

	// Each frame the game isn't paused.
	void Update();

	// Closes it without doing anything and lets time run again. The game writes the speed of time into saves, so this must
	// also be called right before one is made.
	void Cancel();

	// A menu has opened. If it pauses the game, the radial menu closes.
	void MenuOpened();
}
