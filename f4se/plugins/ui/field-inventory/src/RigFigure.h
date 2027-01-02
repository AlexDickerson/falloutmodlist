#pragma once

// The character on the Rig tab: the same soldier every time, in default clothes, wearing the rig. Each part is a copy of
// an installed model with the unwanted shapes hidden and the whole model moved to its place, which is what PrismaUI can
// show (Parts.h). Places come from the approved picture, redesign/round-5: x is the viewer's right, z is up, and the
// points are those of the model files, so what is worn lies where it was made. The page turns it to face the camera. No
// game dependency.

#include "Parts.h"

#include <cctype>
#include <numbers>
#include <optional>
#include <regex>
#include <string>
#include <vector>

namespace RigFigure
{
	struct Item
	{
		const char*          file;  // under meshes
		const char*          only;  // the shapes to keep, matched against "name material". Null keeps all
		const char*          skip;  // the shapes to drop, or null
		std::array<float, 3> at;    // where the middle of what is kept goes
		std::array<float, 3> turn;  // degrees about x, y and z
		bool                 xFirst;    // turned about x, then y, then z. Otherwise z, then y, then x
		float                scale;
		bool                 centered;  // false: its points stay where the file has them, and "at" moves them
		const char*          paint{ nullptr };  // the material to show instead of the model's own, under materials
	};

	inline std::vector<Item> Items(bool a_female)
	{
		const auto VEST = a_female ? "AR500\\GalacTac\\F_Torso_Mid_NewMagsd.nif" : "AR500\\GalacTac\\M_Torso_Mid_NewMags.nif";
		const auto BODY = a_female ? "Clothes\\AmmunitionCarrier\\AmmunitionCarrierF.nif" : "Clothes\\AmmunitionCarrier\\AmmunitionCarrierM.nif";
		constexpr auto MAG = "WarfightersWorkshop\\MWI\\MWIMike4\\MagSTANAG.nif";
		constexpr auto MK18 = "Weapons\\MK18\\Attachments\\MK18_Mag_P-Mag30.nif";
		constexpr auto LOOSE = "MagSecond|Bullet|Ammo|Wrap";
		// How far the chest reaches forward at this distance from the middle.
		const auto surf = [](float a_x) { return 14.2f - (a_x / 12) * (a_x / 12) * 4.2f; };

		std::vector<Item> out{
			// The female body has numbers after its names, and another name for its skin.
			{ BODY, "^Pants(\\.001)? ", nullptr, {}, {}, false, 1, false },
			{ BODY, "^(Shirt|Skin|CBBE)(\\.001)? ", nullptr, { 0, -0.6f, 0 }, {}, false, 0.93f, false },
			{ a_female ? "Actors\\Character\\CharacterAssets\\BaseFemaleHead.nif" : "Actors\\Character\\CharacterAssets\\BaseMaleHead.nif", nullptr, nullptr, {}, {}, false, 1, false },
			{ a_female ? "Actors\\Character\\CharacterAssets\\FemaleHands.nif" : "Actors\\Character\\CharacterAssets\\MaleHands.nif", nullptr, nullptr, { 0, -0.6f, 0 }, {}, false, 0.93f, false },  // as the arms they end
			{ "Tital\\GD\\Gear\\TC_Helmet_1.nif", nullptr, nullptr, {}, {}, false, 1, false },
			{ VEST, "^JPC1", nullptr, { 0.45f, 0, 0 }, {}, false, 1, false },
			{ a_female ? "AR500\\Belt\\BeltF.nif" : "AR500\\Belt\\Belt.nif", "Tactical_Belt", nullptr, { 0, 0, -3.2f }, {}, false, 1, false },
		};
		// Three magazine pouches, each with its magazine.
		// x is turned around here, and the whole rig sits a little to the viewer's left.
		const auto side = [](float a_x) { return 0.45f - a_x; };
		const float pouch[3][4]{ { -8.4f, 0, -9, 0 }, { 0, 0, -9, -0.6f }, { 8.4f, 1, -10, -0.55f } };
		for (const auto& [x, stanag, tilt, shift] : pouch) {
			out.push_back({ VEST, "^hardholder ", nullptr, { side(x), surf(x) + 2.34f, -36.2f }, { 0, 0, -x * 1.6f }, true, 0.9f, true });
			const float at = x + shift;
			out.push_back({ stanag != 0 ? MAG : MK18, nullptr, LOOSE, { side(at), surf(at) + (at > 4 ? 1.5f : 2.4f), -29.4f }, { 0, 180 + tilt, 90 }, true, 1, true });
		}
		// Stimpaks in elastic loops and grenades in pouches on the chest.
		constexpr float S = -5.2f;
		out.push_back({ "AR500\\Bandolier\\RightTop_M_Grenades.nif", "holderlower", nullptr, { side(S), surf(5.3f) + 1.4f, -18.6f }, { 0, 57, 0 }, true, 1.15f, true });
		for (const auto& [x, y] : { std::pair{ -3.4f, -0.6f }, std::pair{ 0.0f, -0.18f }, std::pair{ 3.46f, -0.18f } }) {
			out.push_back({ "Props\\Stimpack01.nif", nullptr, nullptr, { side(S + x), surf(5.3f) + 1.4f + y, -17.4f }, { 90, 0, 40 }, false, 0.41f, true });
		}
		for (int k = 0; k < 3; ++k) {
			const float x = 2.0f + 3.35f * static_cast<float>(k);
			out.push_back({ "AR500\\Belt\\Belt.nif", "gr_pouch2", nullptr, { side(x), surf(x) + 1.6f, -18.9f }, { 0, 0, 120 - x * 1.6f }, true, 0.6f, true,
				"AR500\\Belt\\GPouch\\GPouchTan.BGSM" });
			if (k < 2) {
				out.push_back({ "Weapons\\Grenade\\GrenadeFrag.nif", nullptr, nullptr, { side(x), surf(x) + 1.3f, -16.9f }, { 90, 0, 0 }, true, 0.45f, true });
			}
		}
		return out;
	}

	// The small pictures beside the character: one pouch each, around the origin.
	inline std::vector<std::pair<const char*, std::vector<Item>>> Sets(bool a_female)
	{
		constexpr auto VEST = "AR500\\GalacTac\\M_Torso_Mid_NewMags.nif";
		constexpr auto BELT = "AR500\\Belt\\Belt.nif";
		constexpr auto MAG = "WarfightersWorkshop\\MWI\\MWIMike4\\MagSTANAG.nif";
		constexpr auto MEDX = "Props\\MedX.nif";
		const Item empty{ VEST, "^hardholder ", nullptr, {}, {}, false, 1, true };
		return {
			{ "figure", Items(a_female) },
			{ "empty", { empty } },
			{ "mag", { empty, { MAG, nullptr, "MagSecond|Bullet|Ammo|Wrap", { -0.1f, -0.9f, 8 }, { 0, 170, 90 }, false, 1, true } } },
			{ "pistol", { { BELT, "Mag_Pouch_02|magpistol2|^Magazine|^mag2", nullptr, {}, {}, false, 1, true } } },
			{ "ifak", { { a_female ? "AR500\\SoftHeavyVest\\GTHeavy\\F_H_Medic.nif" : "AR500\\SoftHeavyVest\\GTHeavy\\M_H_Medic.nif", "IFAK", nullptr, {}, {}, false, 1, true },
						  { MEDX, nullptr, nullptr, { -1.9f, 0, 6.2f }, { 90, 0, 0 }, false, 0.4f, true },
						  { MEDX, nullptr, nullptr, { 1.9f, 0, 6.2f }, { 90, 0, 0 }, false, 0.4f, true } } },
		};
	}

	inline Parts::Transform About(std::size_t a_axis, float a_degrees)
	{
		const float      angle = a_degrees * std::numbers::pi_v<float> / 180;
		const float      c = std::cos(angle), s = std::sin(angle);
		const std::size_t a = (a_axis + 1) % 3, b = (a_axis + 2) % 3;
		Parts::Transform out;
		out.turn[a][a] = c;
		out.turn[a][b] = -s;
		out.turn[b][a] = s;
		out.turn[b][b] = c;
		return out;
	}

	// The copy to show for one item. Nothing if the file can't be read or has no shape that the item keeps.
	inline std::optional<std::vector<std::uint8_t>> Make(std::vector<std::uint8_t> a_file, const Item& a_item)
	{
		const auto model = Parts::ReadModel(a_file);
		if (!model || !model->ownAt) {
			return std::nullopt;
		}
		const auto matches = [](const char* a_pattern, const std::string& a_text) {
			return std::regex_search(a_text, std::regex{ a_pattern, std::regex::icase });
		};
		Parts::Box box;
		bool       kept = false;
		std::vector<std::string> painted;  // the materials of the shapes that are kept
		for (const auto& piece : model->pieces) {
			const auto shape = std::ranges::find(model->shapes, piece.flags, &Parts::Shape::flags);
			const auto text = piece.name + " " + (shape == model->shapes.end() ? std::string{} : shape->material);
			const bool keep = (!a_item.only || matches(a_item.only, text)) && (!a_item.skip || !matches(a_item.skip, text));
			if (!keep) {
				a_file[piece.flags] |= 1;
				continue;
			}
			kept = true;
			a_file[piece.flags] &= 0xFE;
			if (shape != model->shapes.end()) {
				if (a_item.paint && !shape->material.empty() && !std::ranges::contains(painted, shape->material)) {
					painted.push_back(shape->material);
				}
				const auto place = Parts::Join(model->own, shape->place);
				for (const auto& point : shape->points) {
					std::array<float, 3> moved = place.move;
					for (std::size_t i = 0; i < 3; ++i) {
						for (std::size_t j = 0; j < 3; ++j) {
							moved[i] += place.scale * place.turn[i][j] * point[j];
						}
					}
					box.Add(moved);
				}
			}
		}
		if (!kept) {
			return std::nullopt;
		}

		Parts::Transform place;
		place.move = a_item.at;
		const auto x = About(0, a_item.turn[0]), y = About(1, a_item.turn[1]), z = About(2, a_item.turn[2]);
		const auto turn = a_item.xFirst ? Parts::Join(x, Parts::Join(y, z)) : Parts::Join(z, Parts::Join(y, x));
		place.turn = turn.turn;
		place.scale = a_item.scale;
		if (a_item.centered && !box.Empty()) {
			Parts::Transform center;
			for (std::size_t i = 0; i < 3; ++i) {
				center.move[i] = -(box.low[i] + box.high[i]) / 2;
			}
			place = Parts::Join(place, center);
		}
		Parts::Put(a_file, model->ownAt, Parts::Join(place, model->own));
		// Nothing plugs into anything else: every place is set here.
		for (const auto at : model->needsAt) {
			if (at < a_file.size()) {
				a_file[at] = 'x';
			}
		}
		// Renaming moves what follows, so it goes last. Written with the folder in front if the old name had it.
		for (const auto& material : painted) {
			const bool prefixed = std::regex_search(material, std::regex{ "^materials", std::regex::icase });
			Parts::Rename(a_file, material, (prefixed ? "Materials\\" : "") + std::string{ a_item.paint });
		}
		return a_file;
	}
}
