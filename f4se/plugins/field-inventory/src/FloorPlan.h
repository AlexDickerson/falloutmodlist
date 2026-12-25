#pragma once

// The floor plan of the interior the player is in, for the map page. It comes from the navmesh, the net of triangles
// that tells people where they can walk, so it shows where there is floor, not how the rooms look. An edge of a
// triangle with nothing on its other side is a wall, or the end of the floor.
// Only the parts that the player has been to are in it, see Explored.h.

#include "Explored.h"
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

	inline Explored::Point ToPoint(const RE::NiPoint3& a_spot)
	{
		return { a_spot.x, a_spot.y, a_spot.z };
	}

	struct Floor
	{
		std::vector<Explored::Face> faces;
		std::vector<unsigned>       walls;  // for each face, 1 for its first edge, 2 for the next and 4 for the last
	};

	// Call this only while the game is paused, because the game changes navmeshes from other threads.
	inline Floor ReadFloor(const RE::NavMeshArray& a_meshes)
	{
		constexpr auto          NOTHING = std::numeric_limits<std::uint16_t>::max();
		Floor                   floor;
		std::map<std::uint32_t, int> first;  // where the faces of each mesh start
		int                     total = 0;
		for (const auto& mesh : a_meshes.navMeshes) {
			if (mesh) {
				first[mesh->QNavmeshID()] = total;
				total += static_cast<int>(mesh->triangles.size());
			}
		}
		floor.faces.reserve(total);
		floor.walls.reserve(total);
		for (const auto& mesh : a_meshes.navMeshes) {
			if (!mesh) {
				continue;
			}
			const auto start = static_cast<int>(floor.faces.size());
			for (const auto& triangle : mesh->triangles) {
				auto& face = floor.faces.emplace_back();
				auto& walls = floor.walls.emplace_back(0);
				if (triangle.IsDeleted() || std::ranges::any_of(triangle.vertices, [&](std::uint16_t a_corner) { return a_corner >= mesh->vertices.size(); })) {
					// Keeps its place, because the others refer to each other by number, but nothing gets close to it.
					face.corners.fill({ 1e9F, 1e9F, 1e9F });
					continue;
				}
				for (unsigned i = 0; i < 3; ++i) {
					face.corners[i] = ToPoint(mesh->vertices[triangle.vertices[i]].location);
					const auto other = triangle.triangles[i];
					if (!triangle.HasEdgeLink(i)) {
						if (other == NOTHING) {
							walls |= 1u << i;
						} else if (other < mesh->triangles.size()) {
							face.next[i] = start + other;
						}
					} else if (other < mesh->extraEdgeInfo.size()) {
						// Goes on in another mesh. Ledges to jump down from don't count.
						const auto& link = mesh->extraEdgeInfo[other];
						const auto  found = first.find(link.portal.otherMeshID);
						if (link.type == RE::EDGE_EXTRA_INFO_TYPE::kPortal && found != first.end()) {
							face.next[i] = found->second + link.portal.triangle;
						}
					}
				}
			}
		}
		return floor;
	}

	// Marks the faces under closed doors.
	inline void CloseDoors(RE::TESObjectCELL& a_cell, Floor& a_floor)
	{
		std::vector<Explored::Point> doors;
		a_cell.ForEachReference([&](RE::TESObjectREFR* a_door) {
			const auto base = a_door->GetObjectReference();
			if (base && base->Is(RE::ENUM_FORM_ID::kDOOR) && !a_door->IsDisabled() && !a_door->IsDeleted()) {
				const auto state = RE::BGSOpenCloseForm::GetOpenState(a_door);
				if (state == RE::BGSOpenCloseForm::OPEN_STATE::kClosed || state == RE::BGSOpenCloseForm::OPEN_STATE::kClosing) {
					doors.push_back(ToPoint(a_door->GetPosition()));
				}
			}
			return RE::BSContainer::ForEachResult::kContinue;
		});

		std::size_t start = 0;
		for (const auto& mesh : a_cell.navMeshes->navMeshes) {
			if (!mesh) {
				continue;
			}
			for (const auto& portal : mesh->doorPortals) {
				if (portal.owningTriangleIndex < mesh->triangles.size()) {
					auto& face = a_floor.faces[start + portal.owningTriangleIndex];
					// The mesh doesn't say which door it is in a way we can read, so take one that stands there.
					face.shut = std::ranges::any_of(doors, [&](const Explored::Point& a_door) { return Explored::Distance(face, a_door) < 100; });
				}
			}
			start += mesh->triangles.size();
		}
	}

	// "points" has x, y and z of each corner. "faces" has the three corners of each triangle and a number: 1 if the edge
	// from its first corner to its second is a wall, 2 for the next edge and 4 for the last, and 8, 16 and 32 if the
	// place goes on behind that edge but the player hasn't been there.
	// "null" outside, or without a navmesh.
	inline std::string Read(RE::PlayerCharacter& a_player, Explored::Trail a_trail)
	{
		const auto cell = a_player.GetParentCell();
		if (!cell || !cell->IsInterior() || !cell->navMeshes) {
			return "null";
		}
		auto floor = ReadFloor(*cell->navMeshes);
		CloseDoors(*cell, floor);
		a_trail.push_back(Explored::Pack(ToPoint(a_player.GetPosition())));
		const auto seen = Explored::Seen(floor.faces, a_trail);

		std::string                    points;
		std::string                    faces;
		std::map<Explored::Point, int> corners;
		int                            shown = 0;
		for (std::size_t i = 0; i < floor.faces.size(); ++i) {
			if (!seen[i]) {
				continue;
			}
			++shown;
			const auto& face = floor.faces[i];
			auto        edges = floor.walls[i];
			for (unsigned edge = 0; edge < 3; ++edge) {
				const auto& corner = face.corners[edge];
				const auto [at, isNew] = corners.try_emplace(corner, static_cast<int>(corners.size()));
				if (isNew) {
					points += (points.empty() ? "" : ",") + Numbers({ corner[0], corner[1], corner[2] });
				}
				faces += std::format("{}{},", faces.empty() || edge ? "" : ",", at->second);
				const auto next = face.next[edge];
				if (next >= 0 && static_cast<std::size_t>(next) < seen.size() && !seen[next]) {
					edges |= 8u << edge;
				}
			}
			faces += std::to_string(edges);
		}
		REX::INFO("floor plan: {} of {} triangles, trail of {}", shown, floor.faces.size(), a_trail.size());
		if (faces.empty()) {
			return "null";
		}

		std::string exits;
		cell->ForEachReference([&](RE::TESObjectREFR* a_door) {
			const auto teleport = a_door->extraList ? a_door->extraList->GetByType<RE::ExtraTeleport>() : nullptr;
			if (teleport && teleport->teleportData && !a_door->IsDisabled() && !a_door->IsDeleted()) {
				const auto below = Explored::Closest(floor.faces, ToPoint(a_door->GetPosition()), 1000);
				if (below < 0 || seen[below]) {
					const auto name = a_door->GetDisplayFullName();
					exits += std::format("{}{{\"name\":{},\"to\":{},\"at\":[{}]}}", exits.empty() ? "" : ",",
						JsonText(name && *name ? name : "Door"), JsonText(Behind(*teleport->teleportData).c_str()), Numbers(a_door->GetPosition()));
				}
			}
			return RE::BSContainer::ForEachResult::kContinue;
		});

		return std::format("{{\"name\":{},\"me\":[{},{}],\"points\":[{}],\"faces\":[{}],\"exits\":[{}]}}", JsonText(CellName(*cell)),
			Numbers(a_player.GetPosition()), std::lround(a_player.data.angle.z * 180 / std::numbers::pi_v<float>), points, faces, exits);
	}
}
