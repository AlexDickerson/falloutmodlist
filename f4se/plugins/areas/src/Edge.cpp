#include "Edge.h"

#include <GameThread.h>

#include <array>
#include <optional>

namespace Edge
{
	namespace
	{
		constexpr const char* MODEL{ "Areas\\EdgeHaze.nif" };
		constexpr std::size_t POOL{ 48 };
		constexpr float       NEAR_BY{ 560.0f };   // full strength from here, 8 m
		constexpr float       FAR_OFF{ 1750.0f };  // nothing from here on, 25 m
		constexpr float       STRENGTH{ 0.6f };
		constexpr float       CELL{ 4096.0f };
		constexpr float       NONE{ -1.0e6f };

		struct Slot
		{
			RE::NiPointer<RE::NiAVObject> object;
			RE::BSEffectShaderMaterial*   material{ nullptr };  // this copy's own, held by its shader
			std::int32_t                  card{ -1 };           // place in cards, below 0 is free
			float                         height{ 0.0f };
			float                         slope{ 0.0f };
		};

		std::array<Slot, POOL>     slots;
		std::vector<Outline::Card> cards;
		const Outline::Area*       laid{ nullptr };
		bool                       loading{ false };
		bool                       ready{ false };
		bool                       failed{ false };
		float                      time{ 0.0f };
		float                      waited{ 1.0f };

		// Where the cell the player is in keeps things that move. TES::objRoot isn't it: that one holds the distant objects, and the game
		// draws nothing else that hangs there.
		RE::NiNode* Root()
		{
			const auto player = RE::PlayerCharacter::GetSingleton();
			const auto cell = player ? player->GetParentCell() : nullptr;
			return cell && cell->IsExterior() && cell->Get3D() ? cell->GetDynamicNode() : nullptr;
		}

		std::string_view Kind(const RE::NiObject& a_object)
		{
			const auto rtti = a_object.GetRTTI();
			return rtti ? std::string_view{ rtti->GetName() } : std::string_view{};
		}

		// The nearest node above a_object, or itself, that the game fades with distance.
		RE::BSFadeNode* FadeNodeOf(RE::NiAVObject* a_object)
		{
			for (; a_object; a_object = a_object->parent) {
				if (Kind(*a_object) == "BSFadeNode") {
					return static_cast<RE::BSFadeNode*>(a_object);
				}
			}
			return nullptr;
		}

		// CommonLibF4 doesn't say whether the heights are counted from the cell's base, so it is worked out once from the player,
		// who stands on or near the ground. Nothing while that is open.
		std::optional<bool> fromBase;

		// The land below a point in the loaded cells, or the water if that is higher. NONE if it isn't loaded.
		// The game keeps 17 x 17 heights for each quarter of a cell, the south-west one first.
		float Ground(float a_x, float a_y, float a_playerZ)
		{
			const auto tes = RE::TES::GetSingleton();
			const auto grid = tes ? tes->gridCells : nullptr;
			if (!grid) {
				return NONE;
			}
			const auto cellX = static_cast<std::int32_t>(std::floor(a_x / CELL));
			const auto cellY = static_cast<std::int32_t>(std::floor(a_y / CELL));
			for (std::uint32_t i = 0; i < grid->dimension * grid->dimension; ++i) {
				const auto entry = grid->Get(i % grid->dimension, i / grid->dimension);
				const auto cell = entry ? entry->cell : nullptr;
				const auto land = cell && cell->IsExterior() && cell->cellLand ? cell->cellLand->loadedData : nullptr;
				if (!land || land->cellX != cellX || land->cellY != cellY) {
					continue;
				}
				const float x = (a_x - static_cast<float>(cellX) * CELL) / 128.0f;
				const float y = (a_y - static_cast<float>(cellY) * CELL) / 128.0f;
				const int   right = x >= 16.0f;
				const int   top = y >= 16.0f;
				const float inX = x - static_cast<float>(right * 16);
				const float inY = y - static_cast<float>(top * 16);
				const int   column = std::clamp(static_cast<int>(inX), 0, 15);
				const int   row = std::clamp(static_cast<int>(inY), 0, 15);
				const auto* corner = land->heights + (top * 2 + right) * 289 + row * 17 + column;
				const float raw = std::lerp(std::lerp(corner[0], corner[1], inX - static_cast<float>(column)),
					std::lerp(corner[17], corner[18], inX - static_cast<float>(column)), inY - static_cast<float>(row));
				if (!fromBase) {
					fromBase = std::abs(raw + land->baseHeight - a_playerZ) < std::abs(raw - a_playerZ);
					REX::INFO("land at {:.0f} {:.0f}: height {:.0f}, base {:.0f}, water {:.0f}, player at {:.0f}, so heights are counted from {}",
						a_x, a_y, raw, land->baseHeight, cell->waterHeight, a_playerZ, *fromBase ? "the base" : "zero");
				}
				const float height = *fromBase ? raw + land->baseHeight : raw;
				const bool water = cell->cellFlags.any(RE::TESObjectCELL::Flag::kHasWater) && std::abs(cell->waterHeight) < 1.0e5f;
				return water ? std::max(height, cell->waterHeight) : height;
			}
			return NONE;
		}

		// What the player would walk on: rocks and bridges stand high above the land in places, and a card on the land would be inside
		// them. The ray starts a little above the land or the player, whichever is higher, so it isn't stopped by most roofs and branches.
		float Surface(float a_x, float a_y, const RE::NiPoint3& a_player)
		{
			constexpr float ABOVE{ 200.0f };
			const float     ground = Ground(a_x, a_y, a_player.z);
			const auto      player = RE::PlayerCharacter::GetSingleton();
			const auto      cell = player ? player->GetParentCell() : nullptr;
			if (ground == NONE || !cell) {
				return ground;
			}
			const RE::NiPoint3 top{ a_x, a_y, std::max(ground, a_player.z) + ABOVE };
			const RE::NiPoint3 bottom{ a_x, a_y, ground - 10.0f };
			RE::bhkPickData    ray;
			ray.SetStartEnd(top, bottom);
			ray.castQuery.m_filterData.m_collisionFilterInfo = std::to_underlying(RE::COL_LAYER::kLOS);
			cell->Pick(ray);
			const float share = ray.HasHit() ? ray.GetHitFraction() : 1.0f;
			return std::max(ground, std::lerp(top.z, bottom.z, std::clamp(share, 0.0f, 1.0f)));
		}

		RE::BSGeometry* FirstShape(RE::NiAVObject& a_object)
		{
			if (const auto shape = a_object.IsGeometry()) {
				return shape;
			}
			if (const auto node = a_object.IsNode()) {
				for (std::uint16_t i = 0; i < node->children.end_index(); ++i) {
					const auto child = node->children[i].get();
					if (const auto shape = child ? FirstShape(*child) : nullptr) {
						return shape;
					}
				}
			}
			return nullptr;
		}

		bool Load()
		{
			RE::BSModelDB::DBTraits::ArgsType args{};
			args.lodFadeMult = RE::ENUM_LOD_MULT::kObjects;
			args.loadLevel = 3;
			args.performProcess = 1;
			args.loadTextures = 1;
			RE::NiPointer<RE::NiNode> source;
			const auto                error = RE::BSModelDB::Demand(MODEL, std::addressof(source), args);
			if (error != RE::BSResource::ErrorCode::kNone || !source) {
				REX::WARN("could not load {} (error {}), so the edges have no haze", MODEL, std::to_underlying(error));
				return false;
			}
			for (auto& slot : slots) {
				slot.object.reset(static_cast<RE::NiAVObject*>(source->Clone()));
				const auto shape = slot.object ? FirstShape(*slot.object) : nullptr;
				if (!shape || !shape->properties[1] || Kind(*shape->properties[1]) != "BSEffectShaderProperty") {
					REX::WARN("{} isn't the model this needs, so the edges have no haze", MODEL);
					return false;
				}
				// The copies share shader and material, but each has to fade by itself.
				auto shader = static_cast<RE::BSShaderProperty*>(shape->properties[1].get());
				if (shader->refCount > 1) {
					const RE::NiPointer<RE::BSShaderProperty> copy(static_cast<RE::BSShaderProperty*>(shader->Clone()));
					if (!copy) {
						return false;
					}
					shape->properties[1] = copy;
					shader = copy.get();
				}
				// It still names the fade node of the model it was copied from. That one is never drawn, so it may count as faded out.
				shader->fadeNode = FadeNodeOf(shape);
				shader->SetMaterial(shader->material, true);
				slot.material = static_cast<RE::BSEffectShaderMaterial*>(shader->material);
				slot.object->SetAppCulled(true);
			}
			REX::INFO("the haze is a {} with a {}, {} fade node", Kind(*slots[0].object), Kind(*FirstShape(*slots[0].object)), FadeNodeOf(FirstShape(*slots[0].object)) ? "with a" : "without a");
			if (slots[0].material == slots[1].material) {
				REX::WARN("the copies of the haze share one material, so they fade together");
			}
			return true;
		}

		// In a task, not in the player's update. Loads once, and hangs the copies up again if the game has dropped them.
		void Prepare()
		{
			if (!std::exchange(loading, true)) {
				GameThread::AddTask("edge haze", []() {
					if (slots[0].object || Load()) {
						if (const auto root = Root()) {
							for (const auto& slot : slots) {
								root->AttachChild(slot.object.get(), true);
							}
							static bool said = false;
							if (!std::exchange(said, true)) {
								REX::INFO("{} cards of haze are in the scene", slots.size());
							}
							ready = true;
						}
					} else {
						failed = true;
					}
					loading = false;
				});
			}
		}

		// Which cards are near enough. A card keeps its copy while it is shown.
		void Choose(const RE::NiPoint3& a_player)
		{
			if (!fromBase && Ground(a_player.x, a_player.y, a_player.z) == NONE) {
				return;
			}
			std::vector<std::pair<float, std::int32_t>> near;
			for (std::size_t i = 0; i < cards.size(); ++i) {
				if (const float distance = std::hypot(cards[i].at.x - a_player.x, cards[i].at.y - a_player.y); distance < FAR_OFF) {
					near.emplace_back(distance, static_cast<std::int32_t>(i));
				}
			}
			std::ranges::sort(near);
			near.resize(std::min(near.size(), POOL));
			for (auto& slot : slots) {
				const auto it = std::ranges::find(near, slot.card, &std::pair<float, std::int32_t>::second);
				if (it != near.end()) {
					near.erase(it);
				} else if (slot.card >= 0) {
					slot.card = -1;
					slot.object->SetAppCulled(true);
				}
			}
			for (const auto& [distance, number] : near) {
				const auto  slot = std::ranges::find_if(slots, [](const Slot& a_slot) { return a_slot.card < 0; });
				const auto& card = cards[number];
				const float reach = Outline::Card::WIDTH / 4.0f;
				const float before = Surface(card.at.x - card.along.x * reach, card.at.y - card.along.y * reach, a_player);
				const float after = Surface(card.at.x + card.along.x * reach, card.at.y + card.along.y * reach, a_player);
				if (slot == slots.end() || before == NONE || after == NONE) {
					continue;  // tried again next time
				}
				slot->card = number;
				// Between a rock and the land beside it the card stands level on the land.
				const bool steep = std::abs(after - before) > 2.4f * reach;
				slot->height = steep ? std::min(before, after) : (before + after) / 2.0f;
				slot->slope = steep ? 0.0f : (after - before) / (2.0f * reach);
				slot->object->SetAppCulled(false);
			}
		}
	}

	namespace
	{
		// What the game has made of the nearest card. Only a picture shows whether it is drawn, but this narrows down why it isn't.
		void Describe(const RE::NiPoint3& a_player)
		{
			const Slot* nearest = nullptr;
			float       best = NEAR_BY;
			for (const auto& slot : slots) {
				if (slot.card >= 0) {
					const auto& at = cards[slot.card].at;
					if (const float distance = std::hypot(at.x - a_player.x, at.y - a_player.y); distance < best) {
						best = distance;
						nearest = &slot;
					}
				}
			}
			static std::int32_t told = -1;
			static int          left = 12;
			if (!nearest || nearest->card == told || left <= 0) {
				return;
			}
			told = nearest->card;
			--left;
			const auto& object = *nearest->object;
			const auto  fade = FadeNodeOf(FirstShape(*nearest->object));
			REX::INFO("haze: player at {:.0f} {:.0f} {:.0f}, card {} {:.0f} away at {:.0f} {:.0f} {:.0f}, land {:.0f}, bound {:.0f} {:.0f} {:.0f} radius {:.0f}, strength {:.2f}, fade {:.2f} {:.2f} up to {:.0f}, flags {:X}, hangs under {}",
				a_player.x, a_player.y, a_player.z, nearest->card, best, object.world.translate.x, object.world.translate.y, object.world.translate.z,
				Ground(object.world.translate.x, object.world.translate.y, a_player.z), object.worldBound.center.x, object.worldBound.center.y, object.worldBound.center.z,
				object.worldBound.fRadius, nearest->material->baseColor.a, object.fadeAmount, fade ? fade->currentFade : -1.0f, fade ? std::sqrt(fade->farDistSqr) : -1.0f,
				object.GetFlags(), object.parent && object.parent->name.c_str() ? object.parent->name.c_str() : "nothing");
		}
	}

	void Show(const Outline::Area& a_area, const RE::NiPoint3& a_player, float a_delta)
	{
		if (failed) {
			return;
		}
		if (laid != &a_area) {
			Hide();
			laid = &a_area;
			cards = a_area.Cards();
		}
		const Outline::Point player{ a_player.x, a_player.y };
		time += a_delta;
		waited += a_delta;
		if (waited >= 0.1f) {
			waited = 0.0f;
			const bool near = a_area.DistanceToEdge(player) < FAR_OFF;
			// The game drops the cards with a cell it unloads, so they move along with the player from cell to cell.
			if (ready && slots[0].object->parent != Root()) {
				ready = false;
			}
			if (near && !ready) {
				Prepare();
			}
			if (ready) {
				Describe(a_player);
				Choose(a_player);
			}
		}
		if (!ready) {
			return;
		}
		for (auto& slot : slots) {
			if (slot.card < 0) {
				continue;
			}
			const auto& card = cards[slot.card];
			const float phase = static_cast<float>(slot.card) * 2.4f;
			const float slide = 40.0f * std::sin(time * 0.3f + phase);
			const float tall = 1.0f + 0.3f * std::sin(phase * 1.7f);
			const float turn = std::sin(phase * 5.3f) < 0.0f ? -1.0f : 1.0f;  // some show their back, so that the picture repeats less
			// The card stays upright and leans along the edge with the ground.
			auto& local = slot.object->local;
			local.rotate = { { card.along.x * turn, card.along.y * turn, slot.slope * turn, 0.0f }, { -card.along.y * turn, card.along.x * turn, 0.0f, 0.0f }, { 0.0f, 0.0f, tall, 0.0f } };
			local.translate = { card.at.x + card.along.x * slide, card.at.y + card.along.y * slide, slot.height + slot.slope * slide };
			RE::NiUpdateData update;
			slot.object->Update(update);

			const float distance = std::hypot(card.at.x - player.x, card.at.y - player.y);
			const float fade = std::clamp((FAR_OFF - distance) / (FAR_OFF - NEAR_BY), 0.0f, 1.0f);
			slot.material->baseColor.a = STRENGTH * fade * (0.8f + 0.2f * std::sin(time * 0.7f + phase));
		}
	}

	void Hide()
	{
		for (auto& slot : slots) {
			if (slot.card >= 0) {
				slot.card = -1;
				slot.object->SetAppCulled(true);
			}
		}
		laid = nullptr;
		cards.clear();
		waited = 1.0f;
	}
}
