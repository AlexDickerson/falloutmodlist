#include "Distance.h"

#include <unordered_set>

namespace Distance
{
	namespace
	{
		// Only compared, never followed: the game may have deleted a block since.
		std::unordered_set<const RE::NiAVObject*> hidden;
		std::size_t                               logged{ 0 };
		bool                                      described{ false };

		template <class F>
		void ForEachBlock(F a_visit)
		{
			const auto root = RE::BGSTerrainManager::GetObjectsNode();
			if (!root) {
				return;
			}
			// size() counts the filled places, and the ones before the last may be empty.
			for (std::uint16_t i = 0; i < root->children.end_index(); ++i) {
				if (const auto block = root->children[i].get()) {
					a_visit(*block);
				}
			}
		}

		// Once a game, because how the game arranges its blocks is only known from outside.
		void Describe()
		{
			const auto root = RE::BGSTerrainManager::GetObjectsNode();
			if (described || !root || root->children.size() == 0) {
				return;
			}
			described = true;
			std::uint32_t count = 0;
			ForEachBlock([&](RE::NiAVObject& a_block) {
				if (++count <= 40) {
					const auto  node = a_block.IsNode();
					const auto& bound = a_block.worldBound;
					const auto& place = a_block.world.translate;
					REX::INFO("block {} \"{}\": at {:.0f} {:.0f}, bound {:.0f} {:.0f} {:.0f} radius {:.0f}, {} children, culled {}", count, a_block.name.c_str() ? a_block.name.c_str() : "",
						place.x, place.y, bound.center.x, bound.center.y, bound.center.z, bound.fRadius, node ? node->children.size() : 0, a_block.GetAppCulled());
				}
			});
			REX::INFO("{} blocks of distant objects", count);
		}
	}

	void Hide(const Outline::Area& a_area)
	{
		Describe();
		std::unordered_set<const RE::NiAVObject*> now;
		std::size_t                               all = 0;
		ForEachBlock([&](RE::NiAVObject& a_block) {
			++all;
			const auto& bound = a_block.worldBound;
			const bool  far = bound.fRadius > 0.0f && a_area.DistanceOutside({ bound.center.x, bound.center.y }) > a_area.hide;
			const bool  mine = hidden.contains(&a_block);
			if (far && (mine || !a_block.GetAppCulled())) {
				a_block.SetAppCulled(true);
				now.insert(&a_block);
			} else if (!far && mine) {
				a_block.SetAppCulled(false);
			}
		});
		hidden = std::move(now);
		if (hidden.size() != logged) {
			logged = hidden.size();
			REX::INFO("{} of {} blocks of distant objects are hidden", logged, all);
		}
	}

	void ShowAll()
	{
		if (hidden.empty()) {
			return;
		}
		ForEachBlock([](RE::NiAVObject& a_block) {
			if (hidden.contains(&a_block)) {
				a_block.SetAppCulled(false);
			}
		});
		hidden.clear();
		logged = 0;
		REX::INFO("distant objects are back");
	}
}
