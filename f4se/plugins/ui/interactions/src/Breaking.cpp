#include "Breaking.h"

#include "Rules.h"
#include "Settings.h"

#include <GunNoiseAPI.h>

namespace Breaking
{
	namespace
	{
		using Rules::Breaks;

		constexpr std::string_view GAME_FILE{ "Fallout4.esm" };

		std::unordered_map<const RE::TESForm*, Breaks> things;  // filled once, then only read
		RE::BGSKeyword*                                laser{ nullptr };
		RE::TESBoundObject*                            glassScrap{ nullptr };
		RE::BGSSoundDescriptorForm*                    glassSound{ nullptr };
		RE::BGSSoundDescriptorForm*                    ceramicSound{ nullptr };
		RE::BGSSoundDescriptorForm*                    radioSound{ nullptr };
		GunNoise::Function                             shotNoise{ nullptr };

		std::atomic<bool> glassOn{ true };
		std::atomic<bool> fuelOn{ true };
		std::atomic<bool> radioOn{ true };

		struct Hit
		{
			RE::ObjectRefHandle target;
			Breaks              kind;
			RE::TESFormID       weapon;
			bool                byPlayer;
		};
		std::mutex       lock;
		std::vector<Hit> hits;

		// The game's two explosions of a child's lunchbox, which is a party and no weapon.
		bool IsParty(RE::TESFormID a_source) { return a_source == 0x1F2D2E || a_source == 0x1CFB0F; }

		class HitSink : public RE::BSTEventSink<RE::TESHitEvent>
		{
			RE::BSEventNotifyControl ProcessEvent(const RE::TESHitEvent& a_event, RE::BSTEventSource<RE::TESHitEvent>*) override
			{
				const auto base = a_event.target ? a_event.target->GetObjectReference() : nullptr;
				const auto found = base ? things.find(base) : things.end();
				if (found == things.end()) {
					return RE::BSEventNotifyControl::kContinue;
				}
				const auto kind = found->second;
				const bool byPlayer = a_event.cause && a_event.cause.get() == RE::PlayerCharacter::GetSingleton();
				if (kind == Breaks::kRadio) {
					const auto form = RE::TESForm::GetFormByID(a_event.sourceFormID);
					const auto weapon = form ? form->As<RE::TESObjectWEAP>() : nullptr;
					if (!byPlayer || !radioOn || !weapon || !laser || !weapon->HasKeyword(laser)) {
						return RE::BSEventNotifyControl::kContinue;
					}
				} else if (IsParty(a_event.sourceFormID) || !(kind == Breaks::kOil || kind == Breaks::kCryo ? fuelOn : glassOn)) {
					return RE::BSEventNotifyControl::kContinue;
				}
				const std::scoped_lock guard{ lock };
				hits.push_back({ a_event.target->GetHandle(), kind, a_event.sourceFormID, byPlayer });
				return RE::BSEventNotifyControl::kContinue;
			}
		};

		// How loud the weapon is that the player broke it with. Below 0 without a gun.
		int NoiseOf(const RE::PlayerCharacter& a_player, RE::TESFormID a_weapon)
		{
			const auto process = a_player.currentProcess;
			if (!shotNoise || !process || !process->middleHigh) {
				return -1;
			}
			const RE::BSAutoLock guard{ process->middleHigh->equippedItemsLock };
			for (const auto& equipped : process->middleHigh->equippedItems) {
				if (equipped.item.object && equipped.item.object->GetFormID() == a_weapon) {
					return shotNoise(equipped.item.object, equipped.item.instanceData.get());
				}
			}
			return -1;
		}

		// To the game this is a noise the player made at that place, so whoever hears it looks there.
		void MakeNoise(RE::PlayerCharacter& a_player, const RE::NiPoint3& a_place, const Hit& a_hit)
		{
			constexpr int CRASH{ 100 };
			const auto    shot = NoiseOf(a_player, a_hit.weapon);
			const bool    heard = a_hit.byPlayer && a_player.currentProcess && Rules::IsHeard(CRASH, shot);
			if (heard) {
				a_player.currentProcess->SetActorsDetectionEvent(&a_player, a_place, CRASH, &a_player);
			}
			REX::INFO("  noise {} against {} of the shot: {}", CRASH, shot, heard ? "enemies look there" : "no decoy");
		}

		void Drop(const RE::TESObjectREFR& a_where, RE::TESBoundObject* a_object)
		{
			const auto data = RE::TESDataHandler::GetSingleton();
			const auto cell = a_where.GetParentCell();
			if (!a_object || !data || !cell) {
				return;
			}
			RE::NEW_REFR_DATA request;
			request.location = a_where.data.location;
			request.direction = a_where.data.angle;
			request.object = a_object;
			request.interior = cell->IsInterior() ? cell : nullptr;
			request.world = cell->IsInterior() ? nullptr : a_where.GetWorldSpace();
			data->CreateReferenceAtLocation(request);
		}

		void Handle(RE::PlayerCharacter& a_player, const Hit& a_hit)
		{
			const auto thing = a_hit.target.get();
			if (!thing || thing->IsDeleted() || thing->IsDisabled() || !thing->Get3D()) {
				return;
			}
			// Quests keep track of their own things.
			if (a_hit.kind != Breaks::kRadio && thing->extraList && thing->extraList->HasType(RE::EXTRA_DATA_TYPE::kAliasInstanceArray)) {
				return;
			}
			const auto place = thing->data.location;
			REX::INFO("{:08X} was hit with {:08X}{}, kind {}", thing->GetFormID(), a_hit.weapon, a_hit.byPlayer ? " by the player" : "", std::to_underlying(a_hit.kind));

			const auto play = [&](RE::BGSSoundDescriptorForm* a_sound) {
				if (a_sound) {
					RE::BGSAudio::PlaySoundDescriptor(a_sound, 0, &place, nullptr);
				}
			};
			// The game's own explosions: a burning car, and the cryolator's ice.
			const auto explode = [&](RE::TESFormID a_explosion) {
				RE::Console::ExecuteCommand(std::format("{:08X}.placeatme {:08X} 1", thing->GetFormID(), a_explosion).c_str());
			};

			switch (a_hit.kind) {
			case Breaks::kRadio:
				thing->ActivateRef(&a_player, nullptr, 1, false, false, false);
				play(radioSound);
				MakeNoise(a_player, place, a_hit);
				return;
			case Breaks::kGlass:
				play(glassSound);
				Drop(*thing, glassScrap);
				break;
			case Breaks::kCeramic:
				play(ceramicSound);
				break;
			case Breaks::kOil:
				explode(0x022496);
				break;
			case Breaks::kCryo:
				explode(0x230F89);
				break;
			default:
				return;
			}
			MakeNoise(a_player, place, a_hit);
			thing->Disable();
			thing->SetDelete(true);
		}

		void FindThings(RE::TESDataHandler& a_data)
		{
			constexpr RE::TESFormID GLASS{ 0x069085 };    // the scrap each component comes as
			constexpr RE::TESFormID CERAMIC{ 0x0AEC5E };
			constexpr std::array<RE::TESFormID, 5> OIL{ 0x059B33, 0x061FA7, 0x0B91FF, 0x1AB5ED, 0x1AB5EE };
			constexpr RE::TESFormID NITROGEN{ 0x060EA2 };

			std::array<std::size_t, 6> count{};
			const auto                 add = [&](const RE::TESForm* a_form, Breaks a_kind) {
                if (a_form && a_kind != Breaks::kNot && things.emplace(a_form, a_kind).second) {
                    ++count[std::to_underlying(a_kind)];
                }
			};
			for (const auto id : OIL) {
				add(a_data.LookupForm(id, GAME_FILE), Breaks::kOil);
			}
			add(a_data.LookupForm(NITROGEN, GAME_FILE), Breaks::kCryo);

			for (const auto junk : a_data.GetFormArray<RE::TESObjectMISC>()) {
				if (!junk || !junk->componentData || junk->GetFormID() == GLASS || junk->GetFormID() == CERAMIC) {
					continue;
				}
				bool glass = false, ceramic = false, other = false;
				for (const auto& [form, amount] : *junk->componentData) {
					const auto component = form ? form->As<RE::BGSComponent>() : nullptr;
					const auto scrap = component && component->scrapItem ? component->scrapItem->GetFormID() : 0;
					glass |= scrap == GLASS;
					ceramic |= scrap == CERAMIC;
					other |= scrap != GLASS && scrap != CERAMIC;
				}
				add(junk, Rules::Junk(glass, ceramic, other));
			}
			for (const auto drink : a_data.GetFormArray<RE::AlchemyItem>()) {
				const auto model = drink ? drink->GetModel() : nullptr;
				if (model && Rules::IsBottle(model)) {
					add(drink, Breaks::kGlass);
				}
			}
			for (const auto activator : a_data.GetFormArray<RE::TESObjectACTI>()) {
				if (activator && (activator->flags & std::to_underlying(RE::TESObjectACTI::ActiFlags::kIsRadio)) != 0) {
					add(activator, Breaks::kRadio);
				}
			}
			REX::INFO("things that react to hits: {} of glass, {} ceramic, {} with fuel, {} with nitrogen, {} radios", count[1], count[2], count[3], count[4], count[5]);
		}
	}

	void ReadSettings()
	{
		glassOn = Settings::Read("Breaking", "bGlass");
		fuelOn = Settings::Read("Breaking", "bFuel");
		radioOn = Settings::Read("Breaking", "bRadio");
	}

	bool Install()
	{
		const auto data = RE::TESDataHandler::GetSingleton();
		laser = data->LookupForm<RE::BGSKeyword>(0x092A84, GAME_FILE);
		glassScrap = data->LookupForm<RE::TESObjectMISC>(0x069085, GAME_FILE);
		glassSound = data->LookupForm<RE::BGSSoundDescriptorForm>(0x03285A, GAME_FILE);
		ceramicSound = data->LookupForm<RE::BGSSoundDescriptorForm>(0x176E09, GAME_FILE);
		radioSound = data->LookupForm<RE::BGSSoundDescriptorForm>(0x021D91, GAME_FILE);
		shotNoise = GunNoise::Request();
		FindThings(*data);
		static HitSink sink;
		RE::TESHitEvent::GetEventSource()->RegisterSink(&sink);
		return true;
	}

	void Forget()
	{
		const std::scoped_lock guard{ lock };
		hits.clear();
	}

	void Update(RE::PlayerCharacter& a_player)
	{
		std::vector<Hit> now;
		{
			const std::scoped_lock guard{ lock };
			now.swap(hits);
		}
		for (const auto& hit : now) {
			Handle(a_player, hit);
		}
	}
}
