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

	// A model that isn't an item, drawn by the same renderer: the rig's character (GameRig.h). A second renderer left
	// the item pictures blank until the panel was closed. None takes it away again.
	struct Guest
	{
		bool shows;  // the game's pictures are on
		bool lit;    // an item manager has put up lights
	};
	// The background is what shows around the model. It stays that color until the model is taken away.
	// With a_front, the item managers' lights are moved between the camera and that point while the model is there.
	Guest Show(RE::NiAVObject* a_model, const RE::NiColorA* a_background = nullptr, const RE::NiPoint3* a_front = nullptr);

	// The name under which the game knows that renderer.
	extern const char* const RENDERER_NAME;
}
