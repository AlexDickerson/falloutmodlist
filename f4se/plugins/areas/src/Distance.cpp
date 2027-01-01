#include "Distance.h"

#include <unordered_set>

namespace Distance
{
	namespace
	{
		// Only compared, never followed: the game may have deleted a shape since.
		std::unordered_set<const RE::NiAVObject*> hidden;
		std::size_t                               logged{ 0 };
		bool                                      described{ false };

		template <class F>
		void ForEachChild(RE::NiNode& a_node, F a_visit)
		{
			// size() counts the filled places, and the ones before the last may be empty.
			for (std::uint16_t i = 0; i < a_node.children.end_index(); ++i) {
				if (const auto child = a_node.children[i].get()) {
					a_visit(*child);
				}
			}
		}

		template <class F>
		void ForEachBlock(F a_visit)
		{
			const auto root = RE::BGSTerrainManager::GetObjectsNode();
			if (!root) {
				return;
			}
			// The root has a node for each level of detail (4, 8, 16 and 32 cells wide), and those hold the blocks.
			ForEachChild(*root, [&](RE::NiAVObject& a_level) {
				if (const auto level = a_level.IsNode()) {
					ForEachChild(*level, a_visit);
				}
			});
		}

		template <class F>
		void ForEachShape(RE::NiAVObject& a_object, F a_visit)
		{
			if (const auto shape = a_object.IsGeometry()) {
				a_visit(*shape);
			} else if (const auto node = a_object.IsNode()) {
				ForEachChild(*node, [&](RE::NiAVObject& a_child) { ForEachShape(a_child, a_visit); });
			}
		}

		std::string_view Texture(const RE::BSGeometry& a_shape)
		{
			const auto shader = a_shape.properties[1].get();
			const auto rtti = shader ? shader->GetRTTI() : nullptr;
			if (!rtti || std::string_view{ rtti->GetName() } != "BSLightingShaderProperty") {
				return {};
			}
			const auto material = static_cast<const RE::BSLightingShaderMaterialBase*>(static_cast<const RE::BSShaderProperty*>(shader)->material);
			const auto diffuse = material ? material->diffuseTexture.get() : nullptr;
			return diffuse && diffuse->name.c_str() ? std::string_view{ diffuse->name.c_str() } : std::string_view{};
		}

		// Trees and buildings share one texture, but leaves need transparency and walls don't. Fences and masts are taken for trees.
		// Trunks can have a texture of their own.
		bool IsTree(const RE::BSGeometry& a_shape)
		{
			if (a_shape.GetAlphaProperty()) {
				return true;
			}
			constexpr std::string_view TREES{ "trees" };
			return !std::ranges::search(Texture(a_shape), TREES, {}, [](char a_c) { return a_c >= 'A' && a_c <= 'Z' ? static_cast<char>(a_c + 32) : a_c; }).empty();
		}

		// Once a game, because how the game arranges its blocks is only known from outside.
		void Describe()
		{
			std::uint32_t count = 0;
			ForEachBlock([&](RE::NiAVObject&) { ++count; });
			if (described || count == 0) {
				return;
			}
			described = true;
			count = 0;
			ForEachBlock([&](RE::NiAVObject& a_block) {
				if (++count <= 80) {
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

	void Hide(const Outline::Area& a_area, bool a_keepTrees)
	{
		Describe();
		std::unordered_set<const RE::NiAVObject*> now;
		std::size_t                               all = 0;
		ForEachBlock([&](RE::NiAVObject& a_block) {
			const auto& bound = a_block.worldBound;
			const bool  far = bound.fRadius > 0.0f && a_area.DistanceOutside({ bound.center.x, bound.center.y }) > a_area.hide;
			ForEachShape(a_block, [&](RE::BSGeometry& a_shape) {
				++all;
				const bool hide = far && !(a_keepTrees && IsTree(a_shape));
				const bool mine = hidden.contains(&a_shape);
				if (hide && (mine || !a_shape.GetAppCulled())) {
					a_shape.SetAppCulled(true);
					now.insert(&a_shape);
				} else if (!hide && mine) {
					a_shape.SetAppCulled(false);
				}
			});
		});
		hidden = std::move(now);
		if (hidden.size() != logged) {
			logged = hidden.size();
			REX::INFO("{} of {} distant shapes are hidden", logged, all);
		}
	}

	void ShowAll()
	{
		if (hidden.empty()) {
			return;
		}
		ForEachBlock([](RE::NiAVObject& a_block) {
			ForEachShape(a_block, [](RE::BSGeometry& a_shape) {
				if (hidden.contains(&a_shape)) {
					a_shape.SetAppCulled(false);
				}
			});
		});
		hidden.clear();
		logged = 0;
		REX::INFO("distant objects are back");
	}
}
