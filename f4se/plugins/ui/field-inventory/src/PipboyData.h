#pragma once

// The data the game's Pip-Boy shows. The game keeps it as a tree of named values, once made for the phone app, and
// sends its own Pip-Boy from the same tree. Here it goes to the page as JSON with the game's names.

#include "Json.h"

#include <cmath>

namespace PipboyData
{
	template <class T>
	const T& Value(const RE::PipboyValue& a_value)
	{
		return static_cast<const RE::PipboyPrimitiveValue<T>&>(a_value).m_value;
	}

	// The game has several kinds of text and gives them all the same type. Reading one as another can crash.
	inline const char* Text(const RE::PipboyValue& a_value)
	{
		static const REL::Relocation<std::uintptr_t> plain{ RE::VTABLE::PipboyPrimitiveValue_BSStringT_char_1_DynamicMemoryManagementPol__[0] };
		static const REL::Relocation<std::uintptr_t> shared{ RE::VTABLE::PipboyPrimitiveValue_BSFixedString_[0] };
		static const REL::Relocation<std::uintptr_t> sharedCase{ RE::VTABLE::PipboyPrimitiveValue_BSFixedStringCS_[0] };
		static const REL::Relocation<std::uintptr_t> translated{ RE::VTABLE::PipboyPrimitiveValue_BGSLocalizedString_[0] };

		const auto  kind = *reinterpret_cast<const std::uintptr_t*>(&a_value);
		const char* text = nullptr;
		if (kind == plain.address()) {
			// A BSStringT, which begins with the pointer to its text.
			text = *reinterpret_cast<const char* const*>(reinterpret_cast<std::uintptr_t>(&a_value) + sizeof(RE::PipboyValue));
		} else if (kind == shared.address() || kind == sharedCase.address() || kind == translated.address()) {
			text = Value<RE::BSFixedString>(a_value).c_str();
		}
		return text ? text : "";
	}

	inline void Append(std::string& a_json, RE::PipboyValue* a_value, int a_depth = 0)
	{
		using Type = RE::PipboyValue::SERIALIZATION_DATA_TYPE;
		if (!a_value || a_depth > 8) {
			a_json += "null";
			return;
		}
		switch (a_value->GetType()) {
		case Type::kBool:
			a_json += Value<bool>(*a_value) ? "true" : "false";
			break;
		case Type::kInt8:
			a_json += std::format("{}", static_cast<int>(Value<std::int8_t>(*a_value)));
			break;
		case Type::kUint8:
			a_json += std::format("{}", static_cast<unsigned>(Value<std::uint8_t>(*a_value)));
			break;
		case Type::kInt32:
			a_json += std::format("{}", Value<std::int32_t>(*a_value));
			break;
		case Type::kUint32:
			a_json += std::format("{}", Value<std::uint32_t>(*a_value));
			break;
		case Type::kFloat:
			{
				const auto number = Value<float>(*a_value);
				a_json += std::isfinite(number) ? std::format("{}", number) : "0";
				break;
			}
		case Type::kString:
			a_json += JsonText(Text(*a_value));
			break;
		case Type::kArray:
			{
				a_json += '[';
				bool first = true;
				for (const auto element : static_cast<RE::PipboyArray*>(a_value)->elements) {
					a_json += first ? "" : ",";
					first = false;
					Append(a_json, element, a_depth + 1);
				}
				a_json += ']';
				break;
			}
		case Type::kObject:
			{
				a_json += '{';
				bool first = true;
				for (const auto& member : static_cast<RE::PipboyObject*>(a_value)->memberMap) {
					a_json += first ? "" : ",";
					first = false;
					a_json += JsonText(member.first.c_str());
					a_json += ':';
					Append(a_json, member.second, a_depth + 1);
				}
				a_json += '}';
				break;
			}
		default:
			a_json += "null";
			break;
		}
	}

	// Keeps the game from changing a part of the data, and lets go even if reading it throws.
	class Lock
	{
	public:
		explicit Lock(RE::PipboyDataGroup& a_group) :
			group(a_group)
		{
			group.LockDataGroup();
		}
		~Lock() { group.UnlockDataGroup(); }
		Lock(const Lock&) = delete;
		Lock& operator=(const Lock&) = delete;

	private:
		RE::PipboyDataGroup& group;
	};

	// One part of the data, or "null" while the game has none.
	inline std::string Group(RE::PipboyDataGroup& a_group)
	{
		std::string json;
		const Lock  lock{ a_group };
		Append(json, a_group.rootValue);
		return json;
	}

	// The game's own number for the place with this marker. It isn't the marker's form ID, and only this number makes
	// the game's fast travel find the place.
	inline std::optional<std::uint32_t> Place(RE::PipboyMapData& a_map, std::uint32_t a_marker)
	{
		const auto member = [](RE::PipboyValue* a_value, const char* a_name) {
			return a_value && a_value->GetType() == RE::PipboyValue::kObject ? static_cast<RE::PipboyObject*>(a_value)->GetMember<RE::PipboyValue*>(a_name) : nullptr;
		};
		const Lock lock{ a_map };
		const auto places = member(member(a_map.rootValue, "World"), "Locations");
		if (!places || places->GetType() != RE::PipboyValue::kArray) {
			return std::nullopt;
		}
		for (const auto place : static_cast<RE::PipboyArray*>(places)->elements) {
			const auto marker = member(place, "LocationMarkerFormId");
			if (marker && (marker->GetType() == RE::PipboyValue::kUint32 || marker->GetType() == RE::PipboyValue::kInt32) && Value<std::uint32_t>(*marker) == a_marker) {
				return place->m_id;
			}
		}
		return std::nullopt;
	}

	// The radio station with this frequency.
	inline RE::PipboyValue* Station(RE::PipboyRadioData& a_radio, float a_frequency)
	{
		if (!a_radio.radioStations) {
			return nullptr;
		}
		for (const auto element : a_radio.radioStations->elements) {
			if (!element || element->GetType() != RE::PipboyValue::kObject) {
				continue;
			}
			const auto frequency = static_cast<RE::PipboyObject*>(element)->GetMember<RE::PipboyValue*>("frequency");
			if (frequency && frequency->GetType() == RE::PipboyValue::kFloat && std::abs(Value<float>(*frequency) - a_frequency) < 0.01f) {
				return element;
			}
		}
		return nullptr;
	}
}
