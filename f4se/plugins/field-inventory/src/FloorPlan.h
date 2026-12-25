#pragma once

// The floor plan of the interior the player is in, for the map page. It comes from the navmesh, the net of triangles
// that tells people where they can walk, so it shows where there is floor, not how the rooms look. An edge of a
// triangle with nothing on its other side is a wall, or the end of the floor.

#include "Json.h"

#include <cmath>
#include <numbers>

namespace FloorPlan
{
	inline std::string Numbers(const RE::NiPoint3& a_spot)
	{
		return std::format("{},{},{}", std::lround(a_spot.x), std::lround(a_spot.y), std::lround(a_spot.z));
	}

	inline const char* CellName(const RE::TESObjectCELL& a_cell)
	{
		const auto name = a_cell.GetFullName();
		return name ? name : "";
	}

	// Where a door leads. Empty if it stays in this cell, or if the game hasn't loaded what is behind it.
	inline std::string Behind(const RE::DoorTeleportData& a_door)
	{
		const auto other = a_door.linkedDoor.get();
		const auto cell = other ? other->GetParentCell() : nullptr;
		if (cell && cell->IsInterior()) {
			return CellName(*cell);
		}
		const auto world = other ? other->GetWorldSpace() : nullptr;
		const auto name = world ? world->GetFullName() : nullptr;
		return name ? name : "";
	}

	// "points" has x, y and z of each corner. "faces" has the three corners of each triangle, and which of its edges
	// are walls: 1 for the one from its first corner to its second, 2 for the next and 4 for the last.
	// "null" outside, or without a navmesh.
	inline std::string Read(RE::PlayerCharacter& a_player)
	{
		const auto cell = a_player.GetParentCell();
		if (!cell || !cell->IsInterior() || !cell->navMeshes) {
			return "null";
		}

		std::string   points;
		std::string   faces;
		std::uint32_t start = 0;
		for (const auto& mesh : cell->navMeshes->navMeshes) {
			if (!mesh) {
				continue;
			}
			const auto count = mesh->vertices.size();
			for (const auto& corner : mesh->vertices) {
				points += (points.empty() ? "" : ",") + Numbers(corner.location);
			}
			for (const auto& face : mesh->triangles) {
				if (face.IsDeleted() || std::ranges::any_of(face.vertices, [&](std::uint16_t a_corner) { return a_corner >= count; })) {
					continue;
				}
				unsigned walls = 0;
				for (unsigned edge = 0; edge < 3; ++edge) {
					if (!face.HasEdgeLink(edge) && face.triangles[edge] == 0xFFFF) {
						walls |= 1u << edge;
					}
				}
				faces += std::format("{}{},{},{},{}", faces.empty() ? "" : ",", start + face.vertices[0], start + face.vertices[1], start + face.vertices[2], walls);
			}
			start += static_cast<std::uint32_t>(count);
		}
		if (faces.empty()) {
			return "null";
		}

		std::string exits;
		cell->ForEachReference([&](RE::TESObjectREFR* a_door) {
			const auto teleport = a_door->extraList ? a_door->extraList->GetByType<RE::ExtraTeleport>() : nullptr;
			if (teleport && teleport->teleportData && !a_door->IsDisabled() && !a_door->IsDeleted()) {
				const auto name = a_door->GetDisplayFullName();
				exits += std::format("{}{{\"name\":{},\"to\":{},\"at\":[{}]}}", exits.empty() ? "" : ",",
					JsonText(name && *name ? name : "Door"), JsonText(Behind(*teleport->teleportData).c_str()), Numbers(a_door->GetPosition()));
			}
			return RE::BSContainer::ForEachResult::kContinue;
		});

		return std::format("{{\"name\":{},\"me\":[{},{}],\"points\":[{}],\"faces\":[{}],\"exits\":[{}]}}", JsonText(CellName(*cell)),
			Numbers(a_player.GetPosition()), std::lround(a_player.data.angle.z * 180 / std::numbers::pi_v<float>), points, faces, exits);
	}
}
