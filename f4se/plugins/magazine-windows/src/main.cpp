#include "Show.h"

#include <Startup.h>

// A magazine model prepared by tools/magazine-windows/patch.py has the triangles of its rounds in order from the top of the
// stack down. Drawing fewer of them takes rounds from the bottom, with no other shape or draw call. The follower's shape is
// moved up under the last one. Only the player's first person body is changed.
namespace
{
	constexpr const char* DATA_FILE{ "Data\\F4SE\\Plugins\\IronMan_MagazineWindows.txt" };
	// The gun's own magazine counts as out of sight this far from the "Weapon" node. In the M4A1's reloads it rests at it
	// and goes about 90 away.
	constexpr float AWAY{ 40.0f };

	std::vector<Show::Magazine> magazines;  // filled once, before any save loads
	bool                        noCull{ false };   // temporary, while the rounds don't draw
	bool                        noCount{ false };
	bool                        noNext{ false };   // temporary: don't call Magazines_NextRounds

	// One shape of a magazine in the player's first person body.
	struct Part
	{
		RE::NiAVObject* object;
		std::size_t     magazine;
		bool            follower;
		bool            spare;
	};

	std::string_view NameOf(const RE::NiAVObject& a_object)
	{
		const auto name = a_object.name.c_str();
		return name ? name : "";
	}

	void Find(RE::NiAVObject& a_object, bool a_spare, std::vector<Part>& a_parts, RE::NiAVObject*& a_weapon)
	{
		const auto name = NameOf(a_object);
		if (!a_weapon && name == "Weapon") {
			a_weapon = std::addressof(a_object);
		}
		for (std::size_t i = 0; i < magazines.size(); ++i) {
			const bool follower = name.starts_with(magazines[i].follower);
			if ((follower || name.starts_with(magazines[i].rounds)) && a_object.IsTriShape()) {
				a_parts.push_back({ std::addressof(a_object), i, follower, a_spare });
			}
		}
		if (const auto node = a_object.IsNode()) {
			for (std::uint16_t i = 0; i < node->children.end_index(); ++i) {
				if (const auto child = node->children[i].get()) {
					const bool spare = a_spare || std::ranges::any_of(magazines, [&](const Show::Magazine& a_magazine) { return NameOf(*child) == a_magazine.spare; });
					Find(*child, spare, a_parts, a_weapon);
				}
			}
		}
	}

	// UNVERIFIED: BSTriShape::numTriangles (0x160), from CommonLibF4. The renderer draws that many of the shape's triangles.
	void DrawRounds(RE::NiAVObject& a_object, const Show::Magazine& a_magazine, int a_shown)
	{
		const auto shape = a_object.IsTriShape();
		const auto all = static_cast<std::uint32_t>(a_magazine.triangles * a_magazine.positions);
		// A count that isn't a whole number of rounds up to all of them says this isn't the model or the layout we know.
		if (!shape || shape->numTriangles > all || shape->numTriangles % static_cast<std::uint32_t>(a_magazine.triangles) != 0) {
			static bool told = false;
			if (!std::exchange(told, true)) {
				REX::ERROR("{} has {} triangles, not rounds of {}: it's left alone", a_magazine.rounds, shape ? shape->numTriangles : 0, a_magazine.triangles);
			}
			return;
		}
		static std::vector<const void*> seen;
		if (std::ranges::find(seen, static_cast<const void*>(shape)) == seen.end() && seen.size() < 40) {
			seen.push_back(shape);
			REX::INFO("shape {}: {} triangles, {} vertices, flags {:X}, shown {}", a_magazine.rounds, shape->numTriangles, shape->numVertices,
				a_object.GetFlags(), a_shown);
		}
		// With none to draw, the shape is culled, which leaves it one round so that it is still recognised.
		if (!noCull) {
			a_object.SetAppCulled(a_shown == 0);
		}
		if (!noCount) {
			shape->numTriangles = static_cast<std::uint32_t>(a_magazine.triangles * std::max(a_shown, 1));
		}
	}

	void MoveFollower(RE::NiAVObject& a_object, const Show::Move& a_move)
	{
		const float angle = a_move.degrees * 0.01745329f;
		const float c = std::cos(angle);
		const float s = std::sin(angle);
		// A turn about x, which leans a follower that points down towards the back. The entries are columns.
		a_object.local.rotate.entry[0] = { 1.0f, 0.0f, 0.0f, 0.0f };
		a_object.local.rotate.entry[1] = { 0.0f, c, s, 0.0f };
		a_object.local.rotate.entry[2] = { 0.0f, -s, c, 0.0f };
		a_object.local.translate = { 0.0f, a_move.forward, a_move.up };
	}

	// Thrown weapons sit in another equip index.
	const RE::BGSEquipIndex& GunIndex()
	{
		static const REL::Relocation<const RE::BGSEquipIndex*> index{ REL::ID(1148511) };
		return *index;
	}

	struct Gun
	{
		RE::TESFormID form{ 0 };
		int           capacity{ 0 };
	};

	Gun EquippedGun(const RE::Actor& a_player)
	{
		const auto process = a_player.currentProcess;
		if (process && process->middleHigh) {
			const RE::BSAutoLock lock{ process->middleHigh->equippedItemsLock };
			for (const auto& equipped : process->middleHigh->equippedItems) {
				if (equipped.equipIndex.index == GunIndex().index && equipped.item.object && equipped.item.object->IsWeapon()) {
					const auto  instance = static_cast<const RE::TESObjectWEAP::InstanceData*>(equipped.item.instanceData.get());
					const auto& data = instance ? *instance : static_cast<const RE::TESObjectWEAP*>(equipped.item.object)->weaponData;
					return { equipped.item.object->GetFormID(), data.ammoCapacity };
				}
			}
		}
		return {};
	}

	// What the next reload of the gun in hand will put in it, from Magazines 0.8.0, or -1. Without it the new magazine shows
	// full until the game has filled the gun.
	int NextRounds()
	{
		using Next = std::int32_t (*)();
		static const auto next = [] {
			const auto dll = REX::W32::GetModuleHandleW(L"Magazines.dll");
			const auto found = dll ? reinterpret_cast<Next>(REX::W32::GetProcAddress(dll, "Magazines_NextRounds")) : nullptr;
			REX::INFO("Magazines {} what the next magazine holds", found ? "says" : "doesn't say");
			return found;
		}();
		return next && !noNext ? next() : -1;
	}

	// Each frame that the game isn't paused.
	struct PlayerUpdate
	{
		static void Hook(RE::PlayerCharacter* a_player, float a_delta)
		{
			original(a_player, a_delta);

			static Show::Reload           reload;
			static RE::TESFormID          last{ 0 };
			static std::vector<Part>      parts;
			static std::vector<int>       told;
			const auto                    body = a_player->firstPerson3D.get();
			RE::NiAVObject*               weapon{ nullptr };
			parts.clear();
			if (body) {
				Find(*body, false, parts, weapon);
			}
			if (parts.empty()) {
				reload.Reset();
				return;
			}
			const auto gun = EquippedGun(*a_player);
			if (std::exchange(last, gun.form) != gun.form) {
				reload.Reset();
			}
			const auto ammo = a_player->GetCurrentAmmo(GunIndex());
			if (!gun.form || !ammo) {
				return;
			}
			bool away = false;
			for (const auto& part : parts) {
				if (weapon && !part.spare && !part.follower) {
					const auto offset = part.object->world.translate - weapon->world.translate;
					away = away || offset.Length() > AWAY;
				}
			}
			const int  loaded = static_cast<int>(a_player->GetCurrentAmmoCount(GunIndex()));
			const int  carried = static_cast<int>(a_player->GetInventoryObjectCount(ammo));
			const bool reloading = a_player->gunState == RE::GUN_STATE::kReloading;
			const int  next = reloading && !reload.Running() ? NextRounds() : -1;
			const auto counts = reload.Update({ loaded, gun.capacity, carried, ammo->GetFormID(), reloading, away }, next, a_delta);
			if (next >= 0) {
				REX::INFO("the magazine that comes in holds {}", next);
			}

			for (const auto& part : parts) {
				const auto& magazine = magazines[part.magazine];
				const int   shown = Show::Shown(part.spare ? counts.spare : counts.main, gun.capacity, magazine.positions);
				if (part.follower) {
					MoveFollower(*part.object, magazine.moves[static_cast<std::size_t>(shown)]);
				} else {
					DrawRounds(*part.object, magazine, shown);
				}
			}

			// One line for each change, so a test can follow it.
			const std::vector<int> now{ static_cast<int>(gun.form), counts.main, counts.spare, static_cast<int>(parts.size()), away ? 1 : 0 };
			if (now != told) {
				told = now;
				REX::INFO("gun {:08X}: loaded {} of {}, gun's magazine shows {}, spare {}, {} shapes{}", gun.form, loaded, gun.capacity,
					counts.main, counts.spare, parts.size(), away ? ", magazine out of sight" : "");
			}
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	void Start()
	{
		std::ifstream file{ DATA_FILE };
		if (!file) {
			REX::WARN("{} is missing, so no magazine is changed", DATA_FILE);
			return;
		}
		std::vector<std::string> wrong;
		magazines = Show::Read(file, wrong);
		noCull = std::ranges::find(wrong, "debug|nocull") != wrong.end();
		noCount = std::ranges::find(wrong, "debug|nocount") != wrong.end();
		noNext = std::ranges::find(wrong, "debug|nonext") != wrong.end();
		for (const auto& line : wrong) {
			REX::WARN("left out: {}", line);
		}
		REX::INFO("{} magazines can empty", magazines.size());
		if (magazines.empty()) {
			return;
		}
		REL::Relocation<std::uintptr_t> player{ RE::PlayerCharacter::VTABLE[0] };
		PlayerUpdate::original = player.write_vfunc(0xCF, PlayerUpdate::Hook);
	}

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		if (static bool started = false;
			a_message->type == F4SE::MessagingInterface::kGameDataReady && a_message->data && !std::exchange(started, true)) {
			Start();
		}
	}
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "MagazineWindows";
	a_info->version = 1;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se, {});
	return F4SE::GetMessagingInterface()->RegisterListener(OnMessage);
}
