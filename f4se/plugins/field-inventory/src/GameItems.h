#pragma once

namespace PRISMA_UI_API
{
	class IVPrismaUI11;
}

// The items on the inventory page drawn by the game instead of PrismaUI. No menu of the game stands behind that page,
// so this has a renderer of its own, and one of the game's item managers for each place on the page: they load an item
// with its attachments and light it as at the workbench. The models then hang together in one scene, each where its
// place is on the page, and gameitems.js cuts holes there. It runs in page events, and in the game's tasks if loading is stuck there.
namespace GameItems
{
	struct Item
	{
		RE::TESBoundObject*                      object;
		RE::BSTSmartPointer<RE::ExtraDataList>   extra;
		std::uint32_t                            count;
		std::string                              parts;  // tells two copies apart
	};
	using LookUp = std::optional<Item>(std::uint32_t a_list, std::uint32_t a_row);

	// The inventory page is ready. a_view is of the type PrismaView.
	void Bind(PRISMA_UI_API::IVPrismaUI11& a_prisma, std::uint64_t a_view, LookUp* a_lookUp);

	void Open();
	void Close();

	// Lets go of every item, as closing the page does, so that each is loaded anew when the page next asks for it.
	void Reset();
}
