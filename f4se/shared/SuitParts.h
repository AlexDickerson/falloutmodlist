#pragma once

// One suit item whose parts are attachments. The records are in IronManSuits.esp, made by tools/suits/make.py, which holds
// the same numbers. The game picks an armor's models by one number per item, so every mix of parts would need its own. Here
// each attachment adds keywords to the item instead:
//
//   part        model with index 1 + n is shown, for the keyword FIRST_PART + n. n is zone * 32 + option.
//   protection  FIRST_PROTECTION + zone * 8 + tier: how strong the armor on this part of the body is.
//   paint       any keyword. The form list FIRST_PAINTS + zone holds pairs: keyword, material swap for the parts of that zone.

#include <RE/Fallout.h>

#include <algorithm>
#include <array>
#include <cstdint>
#include <cstring>
#include <map>
#include <mutex>
#include <utility>
#include <vector>

namespace SuitParts
{
	inline constexpr const char* PLUGIN{ "IronManSuits.esp" };

	inline constexpr std::uint32_t FIRST_PART{ 0x800 };
	inline constexpr std::uint32_t FIRST_PROTECTION{ 0x900 };
	inline constexpr std::uint32_t FIRST_PAINTS{ 0x930 };

	// Torso, head, left arm, right arm, left leg, right leg, as in Damage Threshold. The last two are for extras such as belts.
	inline constexpr std::uint32_t ZONES{ 8 };
	inline constexpr std::uint32_t BODY_ZONES{ 6 };
	inline constexpr std::uint32_t OPTIONS{ 32 };

	// The position is part of the keyword's ID, so new ones go last.
	inline constexpr std::array TIERS{ 0.0f, 10.0f, 30.0f, 50.0f, 20.0f, 40.0f };

	using Protection = std::array<float, BODY_ZONES>;

	// Safe to call inside __try: no objects with destructors. a_first is the form ID of FIRST_PROTECTION in this load order, 0 if
	// the plugin is missing. Returns whether the armor has a rating for each part of the body, which is then in a_protection.
	inline bool ReadProtection(const RE::BGSKeywordForm* a_keywords, std::uint32_t a_first, Protection& a_protection)
	{
		bool any = false;
		if (!a_keywords || !a_keywords->keywords || a_first == 0) {
			return false;
		}
		for (std::uint32_t i = 0; i < a_keywords->numKeywords; ++i) {
			const auto* const keyword = a_keywords->keywords[i];
			const auto        n = keyword ? keyword->formID - a_first : 0xFFFFFFFF;
			if (n < BODY_ZONES * 8 && n % 8 < TIERS.size()) {
				a_protection[n / 8] = TIERS[n % 8];
				any = true;
			}
		}
		return any;
	}

	// The keywords of this very item, those of its attachments included.
	inline const RE::BGSKeywordForm* KeywordsOf(const RE::TESObjectARMO& a_armor, const RE::TBO_InstanceData* a_instance)
	{
		const auto* const data = static_cast<const RE::TESObjectARMO::InstanceData*>(a_instance);
		return data && data->keywords ? data->keywords : static_cast<const RE::BGSKeywordForm*>(std::addressof(a_armor));
	}

	// What the attachments of one item ask for.
	struct Choice
	{
		std::vector<std::uint16_t>                parts;  // model indexes
		std::array<RE::BGSMaterialSwap*, ZONES> paints{};
	};

	class Table
	{
	public:
		// After the game has loaded its data. Returns whether the plugin is there.
		bool Load(RE::TESDataHandler& a_data)
		{
			firstPart = a_data.LookupFormID(FIRST_PART, PLUGIN);
			if (firstPart == 0) {
				return false;
			}
			for (std::uint32_t zone = 0; zone < ZONES; ++zone) {
				const auto* const list = a_data.LookupForm<RE::BGSListForm>(FIRST_PAINTS + zone, PLUGIN);
				if (!list) {
					continue;
				}
				const auto& forms = list->arrayOfForms;
				for (std::uint32_t i = 0; i + 1 < forms.size(); i += 2) {
					if (forms[i] && forms[i + 1] && forms[i + 1]->Is(RE::ENUM_FORM_ID::kMSWP)) {
						paints.push_back({ forms[i]->formID, zone, static_cast<RE::BGSMaterialSwap*>(forms[i + 1]) });
					}
				}
			}
			return true;
		}

		[[nodiscard]] std::size_t PaintCount() const { return paints.size(); }

		[[nodiscard]] Choice Read(const RE::TESObjectARMO& a_armor, const RE::TBO_InstanceData* a_instance) const
		{
			Choice            choice;
			const auto* const keywords = firstPart != 0 ? KeywordsOf(a_armor, a_instance) : nullptr;
			if (!keywords || !keywords->keywords) {
				return choice;
			}
			for (std::uint32_t i = 0; i < keywords->numKeywords; ++i) {
				if (!keywords->keywords[i]) {
					continue;
				}
				const auto id = keywords->keywords[i]->formID;
				if (id - firstPart < ZONES * OPTIONS) {
					choice.parts.push_back(static_cast<std::uint16_t>(1 + id - firstPart));
					continue;
				}
				for (const auto& paint : paints) {
					if (paint.keyword == id) {
						choice.paints[paint.zone] = paint.swap;
					}
				}
			}
			return choice;
		}

		// The same model with this paint. It is made once and kept, because the game compares models by address.
		RE::BGSModelMaterialSwap* Painted(RE::BGSModelMaterialSwap& a_model, RE::BGSMaterialSwap& a_swap)
		{
			const std::scoped_lock lock(guard);
			auto&                  made = copies[{ std::addressof(a_model), std::addressof(a_swap) }];
			if (!made) {
				// A plain copy that is never destroyed. Its lists belong to the model record, which stays loaded as well, and
				// the extra BSFixedString keeps the path.
				auto* const copy = ::operator new(sizeof(RE::BGSModelMaterialSwap));
				std::memcpy(copy, static_cast<const void*>(std::addressof(a_model)), sizeof(RE::BGSModelMaterialSwap));
				new RE::BSFixedString(a_model.model);
				made = static_cast<RE::BGSModelMaterialSwap*>(copy);
				made->swapForm = std::addressof(a_swap);
			}
			return made;
		}

	private:
		struct Paint
		{
			std::uint32_t        keyword;
			std::uint32_t        zone;
			RE::BGSMaterialSwap* swap;
		};

		std::uint32_t      firstPart{ 0 };
		std::vector<Paint> paints;

		std::mutex                                                                               guard;
		std::map<std::pair<const void*, const void*>, RE::BGSModelMaterialSwap*> copies;
	};

	inline std::uint32_t ZoneOf(std::uint16_t a_index) { return (a_index - 1u) / OPTIONS; }
}
