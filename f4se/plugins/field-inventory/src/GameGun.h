#pragma once

namespace PRISMA_UI_API
{
	class IVPrismaUI11;
}

// The gun or armor on the workbench page drawn by the game instead of PrismaUI. The workbench's menu draws the gun all
// the time, behind our page. This puts it flat from the side into the page's box, and trial.js cuts a hole there
// and learns which part shows where, so that the parts can be clicked. [Trial] iGunPicture=0 in the ini turns it off.
namespace GameGun
{
	// Once, when the game has loaded. a_view is of the type PrismaView.
	void Install();

	// The page of the workbench is ready.
	void Bind(PRISMA_UI_API::IVPrismaUI11& a_prisma, std::uint64_t a_view);

	// a_worn: the armor bench. Worn Preview gives the menu a copy of the player with the armor on, which stands upright
	// here. Without that plugin PrismaUI keeps drawing it.
	void Open(bool a_worn);
	void Hide();

	// The page asked for something, such as "mod 4". The time until the game has drawn it goes into the log.
	void Asked(std::string_view a_text);

	// Every frame, from the player's update.
	void Update();
}
