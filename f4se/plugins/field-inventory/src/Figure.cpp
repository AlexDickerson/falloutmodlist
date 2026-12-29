#include "Figure.h"

#include "Json.h"

#include <SuitParts.h>

#include <set>
#include <vector>

namespace Figure
{
	namespace
	{
		constexpr std::uint32_t HAIR{ 1u << 0 | 1u << 1 };
		constexpr std::uint32_t WHOLE_HEAD{ 1u << 2 };
		constexpr std::uint32_t BODY{ 1u << 3 };
		constexpr std::uint32_t PIPBOY{ 1u << 30 };

		class Files
		{
		public:
			void Add(const RE::BGSModelMaterialSwap& a_model)
			{
				// CommonLib's getter isn't const.
				const auto path = const_cast<RE::BGSModelMaterialSwap&>(a_model).GetModel();
				if (!path || !*path || !seen.insert(path).second) {
					return;
				}
				paths.emplace_back(path);
				AddSwap(a_model.swapForm);
			}

			void AddPath(const char* a_path)
			{
				if (a_path && *a_path && seen.insert(a_path).second) {
					paths.emplace_back(a_path);
				}
			}

			void AddSwap(const RE::BGSMaterialSwap* a_swap)
			{
				if (a_swap) {
					swaps += std::format("{}{:08X}", swaps.empty() ? "" : ",", a_swap->GetFormID());
				}
			}

			// The hair's row in its palette, and the color of the skin. Models.cpp reads them.
			void AddLooks(const RE::TESNPC& a_person)
			{
				const auto add = [this](const std::string& a_text) { swaps += (swaps.empty() ? "" : ",") + a_text; };
				const auto hair = a_person.headRelatedData ? a_person.headRelatedData->hairColor : nullptr;
				if (hair && (hair->flags & std::to_underlying(RE::BGSColorForm::Flags::kRemappingIndex)) != 0) {
					add(std::format("h{:.4f}", hair->remappingIndex));
				}
				const auto part = [](std::int8_t a_value) { return static_cast<std::uint8_t>(a_value); };
				if (const std::array skin{ part(a_person.bodyTintColorR), part(a_person.bodyTintColorG), part(a_person.bodyTintColorB) }; skin != std::array<std::uint8_t, 3>{}) {
					add(std::format("s{:02X}{:02X}{:02X}", skin[0], skin[1], skin[2]));
				}
			}

			// One piece of power armor or part of a suit, whose swaps are for its own models only. See Models.cpp.
			void AddPiece(const Files& a_one)
			{
				for (const auto& path : a_one.paths) {
					if (seen.insert(path).second) {
						paths.push_back(path + "^" + a_one.swaps);
					}
				}
			}

			std::string Json() const
			{
				std::string models;
				for (const auto& path : paths) {
					models += (models.empty() ? "" : ",") + JsonText(path);
				}
				return std::format("\"models\":[{}],\"swaps\":\"{}\"", models, swaps);
			}

		private:
			std::set<std::string>    seen;
			std::vector<std::string> paths;
			std::string              swaps;
		};

		bool Fits(const RE::TESObjectARMA& a_addon, const RE::TESRace* a_race)
		{
			return !a_race || a_addon.GetFormRace() == a_race || std::ranges::find(a_addon.additionalRaces, a_race) != a_addon.additionalRaces.end();
		}

		SuitParts::Table suits;

		// What the game hangs on the body for this armor: its parts with number 0, those with the item's own number or, if
		// there are none, the highest below it, and for a suit those that its attachments choose, each with its paint.
		// No race means any. Parts for places in a_covered stay off.
		void Wear(Files& a_files, const Piece& a_piece, const RE::TESRace* a_race, std::size_t a_sex, std::uint32_t a_covered)
		{
			const auto&   data = a_piece.instance ? *static_cast<const RE::TESObjectARMO::InstanceData*>(a_piece.instance) : a_piece.armor->armorData;
			const auto&   addons = a_piece.armor->modelArray;
			std::uint16_t number = 0;
			for (const auto& [index, addon] : addons) {
				if (addon && index <= data.index && Fits(*addon, a_race)) {
					number = (std::max)(number, index);
				}
			}
			const auto choice = suits.Read(*a_piece.armor, a_piece.instance);
			for (const auto& [index, addon] : addons) {
				const bool chosen = index != 0 && index != number && std::ranges::contains(choice.parts, index);
				if (!addon || (index != 0 && index != number && !chosen) || !Fits(*addon, a_race) || (addon->bipedModelData.bipedObjectSlots & a_covered) != 0) {
					continue;
				}
				auto&       own = const_cast<RE::BGSModelMaterialSwap&>(addon->bipedModel[a_sex]);
				auto&       model = own.GetModel() && *own.GetModel() ? own : const_cast<RE::BGSModelMaterialSwap&>(addon->bipedModel[0]);
				const auto* paint = chosen ? choice.paints[SuitParts::ZoneOf(index)] : nullptr;
				if (paint) {
					Files one;
					one.AddPath(model.GetModel());
					one.AddSwap(paint);
					a_files.AddPiece(one);
				} else {
					a_files.Add(model);
				}
			}
			if (data.materialSwaps) {
				for (const auto swap : *data.materialSwaps) {
					a_files.AddSwap(swap);
				}
			}
		}

		// The models that mods bring with them. False if there are none.
		bool AddMods(Files& a_files, const RE::BGSObjectInstanceExtra& a_parts)
		{
			bool any = false;
			for (const auto& part : a_parts.GetIndexData()) {
				const auto form = part.disabled ? nullptr : RE::TESForm::GetFormByID(part.objectID);
				if (form && form->Is(RE::ENUM_FORM_ID::kOMOD)) {
					const auto mod = static_cast<RE::BGSMod::Attachment::Mod*>(form);
					any = any || (mod->GetModel() && *mod->GetModel());
					a_files.Add(*mod);
				}
			}
			return any;
		}
	}

	void Load(RE::TESDataHandler& a_data)
	{
		suits.Load(a_data);
	}

	std::string Person(RE::PlayerCharacter& a_player, const Piece& a_piece)
	{
		Files      files;
		const auto race = a_player.GetRace();
		const auto sex = a_player.GetSex() == RE::SEX::kFemale ? std::size_t{ 1 } : std::size_t{ 0 };
		auto       covered = a_piece.armor->bipedModelData.bipedObjectSlots;

		if ((covered & BODY) == 0 && a_player.inventoryList) {
			for (const auto& item : a_player.inventoryList->data) {
				const auto outfit = item.object ? item.object->As<RE::TESObjectARMO>() : nullptr;
				if (!outfit || outfit == a_piece.armor || (outfit->bipedModelData.bipedObjectSlots & BODY) == 0) {
					continue;
				}
				std::uint32_t id = 0;
				for (auto stack = item.stackData.get(); stack; stack = stack->nextStack.get(), ++id) {
					if (stack->IsEquipped()) {
						Wear(files, { outfit, item.GetInstanceData(id) }, race, sex, 0);
						covered |= outfit->bipedModelData.bipedObjectSlots;
						break;
					}
				}
				if ((covered & BODY) != 0) {
					break;
				}
			}
		}
		if (a_player.inventoryList) {
			for (const auto& item : a_player.inventoryList->data) {
				const auto wrist = item.object ? item.object->As<RE::TESObjectARMO>() : nullptr;
				if (wrist && wrist != a_piece.armor && (wrist->bipedModelData.bipedObjectSlots & PIPBOY) != 0 && item.stackData && item.stackData->IsEquipped()) {
					Wear(files, { wrist, item.GetInstanceData(0) }, race, sex, 0);
				}
			}
		}
		if (race && race->formSkin) {
			Wear(files, { race->formSkin, nullptr }, race, sex, covered);
		}
		if (const auto base = a_player.GetNPC()) {
			files.AddLooks(*base);
		}
		if (const auto base = a_player.GetNPC(); base && (covered & WHOLE_HEAD) == 0) {
			using Type = RE::BGSHeadPart::HeadPartType;
			for (const auto part : base->GetHeadParts()) {
				// The shadow inside the mouth needs the game's own shader. Without it, it is a white shape at the feet.
				const auto model = part ? part->GetModel() : nullptr;
				if (model && std::string_view{ model }.contains("MouthShadow")) {
					continue;
				}
				if (part && !(part->type == Type::kHair && (covered & HAIR) != 0) && part->type != Type::kMeatcaps) {
					files.Add(*part);
				}
			}
		}
		Wear(files, a_piece, race, sex, 0);
		return files.Json();
	}

	std::string PowerArmor(std::span<const Piece> a_pieces)
	{
		Files files;
		// The frame is the skin of the race that the player turns into inside. The pieces name the human race.
		if (const auto race = RE::TESForm::GetFormByID<RE::TESRace>(0x0001D31E); race && race->formSkin) {  // PowerArmorRace, Fallout4.esm
			Wear(files, { race->formSkin, nullptr }, race, 0, 0);
		}
		for (const auto& piece : a_pieces) {
			// What a piece looks like comes from its mods. The armor itself only has an empty model to hang them on.
			const auto mods = piece.extra ? piece.extra->GetByType<RE::BGSObjectInstanceExtra>() : nullptr;
			Files      one;
			if (!mods || !AddMods(one, *mods)) {
				Wear(one, piece, nullptr, 0, 0);
			} else if (const auto swaps = piece.instance ? static_cast<const RE::TESObjectARMO::InstanceData*>(piece.instance)->materialSwaps : nullptr) {
				for (const auto swap : *swaps) {
					one.AddSwap(swap);
				}
			}
			files.AddPiece(one);
		}
		return files.Json();
	}

	std::string Robot(RE::TESRace& a_race, const RE::BGSObjectInstanceExtra& a_parts)
	{
		Files files;
		files.AddPath(a_race.skeletonModel[0].GetModel());
		AddMods(files, a_parts);
		return files.Json();
	}
}
