#include "Notes.h"

#include "Json.h"

#include <algorithm>
#include <tuple>
#include <vector>

namespace Notes
{
	namespace
	{
		// The holotape that was stopped here. The game can only pause one, and still calls a paused one playing.
		std::uint32_t stopped = 0;

		bool Playing(RE::PlayerCharacter& a_player, RE::BGSNote& a_note)
		{
			return a_note.GetFormID() != stopped && a_player.IsHolotapePlaying(&a_note);
		}

		bool Audio(const RE::BGSNote& a_note)
		{
			return a_note.type == RE::BGSNote::kVoice || a_note.type == RE::BGSNote::kScene;
		}

		std::vector<RE::TESBoundObject*> Held(RE::PlayerCharacter& a_player)
		{
			std::vector<RE::TESBoundObject*> held;
			if (const auto list = a_player.inventoryList) {
				const RE::BSAutoReadLock lock{ list->rwLock };
				for (const auto& item : list->data) {
					if (item.object && item.stackData && item.object->Is(RE::ENUM_FORM_ID::kNOTE, RE::ENUM_FORM_ID::kBOOK) &&
						!std::ranges::contains(held, item.object)) {
						held.push_back(item.object);
					}
				}
			}
			return held;
		}
	}

	std::string List(RE::PlayerCharacter& a_player)
	{
		// Sorted by kind, then name.
		std::vector<std::tuple<bool, std::string, std::string>> rows;
		for (const auto object : Held(a_player)) {
			std::string name, rest;
			if (const auto note = object->As<RE::BGSNote>()) {
				name = note->GetFullName() ? note->GetFullName() : "";
				rest = Audio(*note) ? std::format("\"kind\":\"audio\",\"playing\":{}", Playing(a_player, *note)) : "\"kind\":\"screen\"";
			} else if (const auto book = object->As<RE::TESObjectBOOK>()) {
				name = book->GetFullName() ? book->GetFullName() : "";
				RE::BSString text;
				static_cast<RE::TESDescription*>(book)->GetDescription(text, book);
				if (text.empty()) {
					continue;  // nothing to read
				}
				rest = std::format("\"kind\":\"note\",\"text\":{}", JsonText(text.c_str()));
			}
			if (!name.empty()) {
				rows.emplace_back(object->Is(RE::ENUM_FORM_ID::kBOOK), name,
					std::format("{{\"id\":{},\"name\":{},{}}}", object->GetFormID(), JsonText(name), rest));
			}
		}
		std::ranges::sort(rows);
		std::string out;
		for (const auto& row : rows) {
			out += (out.empty() ? "" : ",") + std::get<2>(row);
		}
		return "[" + out + "]";
	}

	void Toggle(RE::PlayerCharacter& a_player, std::uint32_t a_id)
	{
		for (const auto object : Held(a_player)) {
			const auto note = object->GetFormID() == a_id ? object->As<RE::BGSNote>() : nullptr;
			if (note && Audio(*note)) {
				const bool playing = Playing(a_player, *note);
				playing ? a_player.PauseHolotape(note) : a_player.PlayHolotape(note);
				stopped = playing ? a_id : 0;
				REX::INFO("holotape {:08X} {}", a_id, playing ? "stopped" : "played");
				return;
			}
		}
		REX::WARN("no holotape {:08X} to play", a_id);
	}
}
