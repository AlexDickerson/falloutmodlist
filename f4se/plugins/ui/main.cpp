#include <Group.h>

namespace Features
{
	void BlockedShotIcon(Feature& a_feature);
	void FieldHUD(Feature& a_feature);
	void FieldInventory(Feature& a_feature);
	void Interactions(Feature& a_feature);
	void ItemCardInfo(Feature& a_feature);
	void MagazineWindows(Feature& a_feature);
	void WornPreview(Feature& a_feature);
}

namespace
{
	// In the order that the separate DLLs loaded in. Several hook the same places, so the order matters.
	Group::Entry features[]{
		{ "BlockedShotIcon", "blocked-shot-icon", Features::BlockedShotIcon },
		{ "FieldHUD", "hud", Features::FieldHUD },
		{ "FieldInventory", "field-inventory", Features::FieldInventory },
		{ "Interactions", "interactions", Features::Interactions },
		{ "ItemCardInfo", "item-card-info", Features::ItemCardInfo },
		{ "MagazineWindows", "magazine-windows", Features::MagazineWindows },
		{ "WornPreview", "worn-preview", Features::WornPreview }
	};
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	return Group::Query(a_f4se, a_info, "IronManUI");
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	// Room for hooked calls: field-inventory 256, item-card-info 384, worn-preview 64.
	return Group::Start(a_f4se, features, 704, 'IMUI');
}
