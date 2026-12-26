#include <Startup.h>
#include <SuitParts.h>

#include <algorithm>
#include <array>
#include <cstring>

// Addresses from a disassembly of 1.10.163:
//   724793 puts all models of one armor on a body: those with index 0, and those with the item's own index or the highest one
//          below it. It has four callers. They cover equipping, loading an actor and the body without clothes.
//   323600 puts one of them there: it picks the file by sex and camera and gives the model its slots by priority.
//   976291 tells whether a model fits a race.
// The meshes load later, from BIPOBJECT::part, and take their paint from it. So a painted copy of the model there is enough.
namespace
{
	SuitParts::Table table;

	using Fits = bool(const RE::TESObjectARMA*, const RE::TESRace*);
	using AttachOne = void(RE::TESObjectARMA*, RE::BGSObjectInstance*, RE::BipedAnim**, std::uint32_t);
	using AttachAll = void(RE::BGSObjectInstance*, RE::TESRace*, RE::BipedAnim**, std::uint32_t, std::uint16_t);

	AttachAll* attachAll{ nullptr };

	void Attach(RE::BGSObjectInstance* a_item, RE::TESRace* a_race, RE::BipedAnim** a_biped, std::uint32_t a_sex, std::uint16_t a_index)
	{
		static const REL::Relocation<Fits*>      fits{ REL::ID(976291) };
		static const REL::Relocation<AttachOne*> attachOne{ REL::ID(323600) };

		attachAll(a_item, a_race, a_biped, a_sex, a_index);

		if (!a_item || !a_item->object || !a_item->object->Is(RE::ENUM_FORM_ID::kARMO) || !a_biped || !*a_biped) {
			return;
		}
		const auto& armor = *static_cast<const RE::TESObjectARMO*>(a_item->object);
		const auto  choice = table.Read(armor, a_item->instanceData.get());
		if (choice.parts.empty()) {
			return;
		}

		std::size_t shown = 0;
		std::size_t painted = 0;
		for (const auto& [index, addon] : armor.modelArray) {
			if (!addon || std::ranges::find(choice.parts, index) == choice.parts.end() || !fits(addon, a_race)) {
				continue;
			}
			attachOne(addon, a_item, a_biped, a_sex);
			++shown;

			auto* const paint = choice.paints[SuitParts::ZoneOf(index)];
			if (!paint) {
				continue;
			}
			for (std::size_t slot = 0; slot < 32; ++slot) {
				auto& entry = (*a_biped)->object[slot];
				if (entry.parent.object == a_item->object && entry.armorAddon == addon && entry.part) {
					if (auto* const model = entry.part->GetAsModelMaterialSwap()) {
						entry.part = table.Painted(*model, *paint);
						++painted;
					}
				}
			}
		}
		REX::INFO("{:08X}: {} of {} parts shown, {} painted", armor.formID, shown, choice.parts.size(), painted);
	}

	bool Install()
	{
		const auto       target = REL::ID(724793).address();
		const std::array calls{ REL::ID(1011067).address() + 0x171, REL::ID(655338).address() + 0x128, REL::ID(1248798).address() + 0x120, REL::ID(1374346).address() + 0x201 };
		const bool       expected = std::ranges::all_of(calls, [&](std::uintptr_t a_call) {
            std::int32_t distance = 0;
            std::memcpy(&distance, reinterpret_cast<const void*>(a_call + 1), sizeof(distance));
            return *reinterpret_cast<const std::uint8_t*>(a_call) == 0xE8 && a_call + 5 + distance == target;
        });
		if (!expected) {
			REX::ERROR("the code that dresses actors is not as expected; another plugin may have changed it");
			return false;
		}
		attachAll = reinterpret_cast<AttachAll*>(target);
		for (const auto call : calls) {
			REL::GetTrampoline().write_call<5>(call, Attach);
		}
		return true;
	}

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		if (a_message->type != F4SE::MessagingInterface::kGameDataReady || !a_message->data) {
			return;
		}
		static bool done = false;
		auto* const data = RE::TESDataHandler::GetSingleton();
		if (done || !data) {
			return;
		}
		done = true;
		if (table.Load(*data)) {
			REX::INFO("{} is loaded, with {} paints", SuitParts::PLUGIN, table.PaintCount());
		} else {
			REX::INFO("{} is not loaded, so nothing changes", SuitParts::PLUGIN);
		}
	}
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "SuitParts";
	a_info->version = 1;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se, { .trampoline = true, .trampolineSize = 64 });
	if (Install()) {
		REX::INFO("ready");
	}
	// Returning false would unload the DLL while the game still calls its hooks.
	return F4SE::GetMessagingInterface()->RegisterListener(OnMessage);
}
