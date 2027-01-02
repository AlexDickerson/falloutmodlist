#pragma once

#include <string>
#include <vector>

namespace PRISMA_UI_API
{
	class IVPrismaUI11;
}

// The Rig tab's character drawn by the game instead of PrismaUI, which draws over the page and leaves rough edges.
// The game's picture lies behind the page, so gameitems.js cuts a hole where it shows, and names and fades lie on top.
// It joins the item pictures' renderer, so it needs those to be the game's (iItemPictures=2).
// [Trial] iRigFigure=0 in FieldInventory.ini leaves the character to PrismaUI.
namespace GameRig
{
	// The inventory page is ready. a_view is of the type PrismaView.
	void Bind(PRISMA_UI_API::IVPrismaUI11& a_prisma, std::uint64_t a_view);

	void Close();
}
