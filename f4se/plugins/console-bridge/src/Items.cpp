#include "Items.h"

#include "Console.h"
#include "Draw.h"
#include "Mailbox.h"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <format>
#include <functional>
#include <map>
#include <set>
#include <span>
#include <thread>
#include <vector>

namespace Items
{
	namespace
	{
		using Mod = RE::BGSMod::Attachment::Mod;
		using Clock = std::chrono::steady_clock;

		struct Item
		{
			RE::TESBoundObject*                    object{ nullptr };
			RE::BSTSmartPointer<RE::ExtraDataList> extra;
			std::vector<std::string>               refused;  // parts that aren't on it, as they were asked for
			std::vector<Item>                      also;     // other armor worn with it
		};

		// Everything the game has loaded for a model, let go on the main thread.
		struct Model
		{
			std::vector<RE::NiPointer<RE::NiNode>> sources;
			std::vector<RE::NiPointer<RE::NiAVObject>> assembled;
		};

		std::string Text(const char* a_text) { return Mailbox::JsonString(a_text ? a_text : ""); }

		// JSON has no word for these.
		std::string Number(float a_number) { return std::isfinite(a_number) ? std::format("{:g}", a_number) : "null"; }

		template <class T, class F>
		std::string List(const T& a_values, const F& a_write)
		{
			std::string out;
			for (const auto& value : a_values) {
				out += (out.empty() ? "" : ",") + a_write(value);
			}
			return "[" + out + "]";
		}

		std::string Written(const Order::Form& a_form) { return std::format("{} {:06X}", a_form.plugin, a_form.id); }

		RE::TESForm* Find(const Order::Form& a_form)
		{
			const auto data = RE::TESDataHandler::GetSingleton();
			return data ? data->LookupForm(a_form.id, a_form.plugin) : nullptr;
		}

		std::string FormJson(const RE::TESForm* a_form)
		{
			return a_form ? std::format(R"({{"id":"{:08X}","name":{}}})", a_form->GetFormID(), Text(RE::TESFullName::GetFullName(*a_form).data())) : "null";
		}

		RE::BGSAttachParentArray* AttachPoints(RE::TESBoundObject& a_object)
		{
			if (auto* const gun = a_object.As<RE::TESObjectWEAP>()) {
				return std::addressof(gun->attachParents);
			}
			if (auto* const armor = a_object.As<RE::TESObjectARMO>()) {
				return std::addressof(armor->attachParents);
			}
			return nullptr;
		}

		// Main thread. Returns why it can't be made, or nothing.
		std::string Make(const Order::Request& a_request, Item& a_out)
		{
			auto* const form = Find(a_request.item);
			a_out.object = form ? form->As<RE::TESBoundObject>() : nullptr;
			if (!a_out.object) {
				return Written(a_request.item) + " is no item in this game";
			}
			auto* const points = AttachPoints(*a_out.object);
			if (!points) {
				return a_request.parts.empty() ? "" : "only weapons and armor take parts";
			}

			// The default build, as for an item from the console. The list keeps what is added to it, a few hundred bytes for each question.
			a_out.extra.reset(new RE::ExtraDataList());
			RE::BGSMod::Template::Items::CreateInstanceDataForObjectAndExtra(*a_out.object, *a_out.extra, nullptr, true);
			auto* mods = a_out.extra->GetByType<RE::BGSObjectInstanceExtra>();
			if (mods && a_request.bare) {
				std::vector<RE::BGSMod::ObjectIndexData> on;
				std::ranges::copy(mods->GetIndexData(), std::back_inserter(on));
				for (const auto& part : on) {
					if (const auto* const mod = RE::TESForm::GetFormByID<Mod>(part.objectID)) {
						mods->RemoveMod(mod, part.index);
					}
				}
			}
			if (a_request.parts.empty() && !a_request.bare) {
				return {};
			}
			if (!mods) {
				mods = new RE::BGSObjectInstanceExtra(nullptr, a_out.object, nullptr);
				a_out.extra->AddExtra(mods);
			}

			std::vector<std::pair<const Order::Form*, const Mod*>> wanted;
			for (const auto& part : a_request.parts) {
				auto* const found = Find(part);
				if (a_request.worn && found && found->As<RE::TESObjectARMO>()) {
					if (auto why = Make({ .item = part }, a_out.also.emplace_back()); !why.empty()) {
						return why;
					}
					continue;
				}
				auto* const mod = found ? found->As<Mod>() : nullptr;
				if (!mod) {
					return Written(part) + " is no part in this game";
				}
				if (mod->targetFormType.get() != a_out.object->GetFormType()) {
					a_out.refused.push_back(Written(part));
					continue;
				}
				mods->AddMod(*mod, 0, 1, true);
				wanted.emplace_back(&part, mod);
			}
			// A part goes on only where the item or another part has a place for it. Checked at the end, so their order doesn't matter.
			mods->RemoveInvalidMods(points);
			for (const auto& [name, mod] : wanted) {
				if (!mods->HasMod(*mod)) {
					a_out.refused.push_back(Written(*name));
				}
			}
			// The game keeps the numbers and the name it already has, so both go first.
			(void)a_out.extra->RemoveExtra<RE::ExtraInstanceData>();
			(void)a_out.extra->RemoveExtra<RE::ExtraTextDisplayData>();
			a_out.extra->CreateInstanceData(a_out.object, true);
			return {};
		}

		std::string PartsJson(const Item& a_item)
		{
			const auto* const mods = a_item.extra ? a_item.extra->GetByType<RE::BGSObjectInstanceExtra>() : nullptr;
			std::string       out;
			for (const auto& part : mods ? mods->GetIndexData() : std::span<RE::BGSMod::ObjectIndexData>{}) {
				if (!part.disabled) {
					out += (out.empty() ? "" : ",") + FormJson(RE::TESForm::GetFormByID(part.objectID));
				}
			}
			return "[" + out + "]";
		}

		std::string KeywordsJson(const RE::BGSKeywordForm* a_keywords)
		{
			std::vector<const RE::BGSKeyword*> all;
			if (a_keywords && a_keywords->keywords) {
				for (std::uint32_t i = 0; i < a_keywords->numKeywords; ++i) {
					if (a_keywords->keywords[i]) {
						all.push_back(a_keywords->keywords[i]);
					}
				}
			}
			return List(all, [](const RE::BGSKeyword* a_keyword) { return std::format(R"({{"id":"{:08X}","name":{}}})", a_keyword->GetFormID(), Text(a_keyword->GetFormEditorID())); });
		}

		// Damage types hold whole numbers.
		std::string DamageTypesJson(const RE::BGSTypedFormValuePair::Array* a_types)
		{
			return a_types ? List(*a_types, [](const auto& a_type) {
				return std::format(R"({{"id":"{:08X}","value":{}}})", a_type.first ? a_type.first->GetFormID() : 0, a_type.second.i);
			}) :
			                 "[]";
		}

		// Parts change single values, and the game then makes a copy without a number of its own. So the values count.
		std::string AimJson(const RE::BGSAimModel* a_model)
		{
			if (!a_model) {
				return "null";
			}
			const auto& aim = a_model->aimModelData;
			return std::format(
				R"({{"id":"{:08X}","cone_min":{},"cone_max":{},"cone_per_shot":{},"cone_decrease_per_second":{},"cone_decrease_delay_ms":{},"cone_sneak":{},"cone_sights":{},)"
				R"("recoil_min":{},"recoil_max":{},"recoil_hip":{},"recoil_spring":{},"recoil_sights":{},"recoil_shots_for_runaway":{},"recoil_arc":{},"recoil_arc_rotate":{},"stability":{}}})",
				a_model->GetFormID(), Number(aim.aimModelMinConeDegrees), Number(aim.aimModelMaxConeDegrees), Number(aim.aimModelConeIncreasePerShot),
				Number(aim.aimModelConeDecreasePerSec), aim.aimModelConeDecreaseDelayMs, Number(aim.aimModelConeSneakMultiplier), Number(aim.aimModelConeIronSightsMultiplier),
				Number(aim.aimModelRecoilMinDegPerShot), Number(aim.aimModelRecoilMaxDegPerShot), Number(aim.aimModelRecoilHipMult), Number(aim.aimModelRecoilDiminishSpringForce),
				Number(aim.aimModelRecoilDiminishSightsMult), aim.aimModelRecoilShotsForRunaway, Number(aim.aimModelRecoilArcDeg), Number(aim.aimModelRecoilArcRotateDeg),
				Number(aim.aimModelBaseStability));
		}

		std::string ZoomJson(const RE::BGSZoomData* a_zoom)
		{
			if (!a_zoom) {
				return "null";
			}
			const auto& zoom = a_zoom->zoomData;
			return std::format(R"({{"id":"{:08X}","fov":{},"overlay":{},"camera":[{},{},{}]}})", a_zoom->GetFormID(), Number(zoom.fovMult), zoom.overlay, Number(zoom.cameraOffset.x),
				Number(zoom.cameraOffset.y), Number(zoom.cameraOffset.z));
		}

		std::string GunJson(const RE::TESObjectWEAP& a_gun, const RE::TESObjectWEAP::InstanceData& a_data)
		{
			const auto* const ammo = a_data.ammo;
			const auto* const ranged = a_data.rangedData;
			const auto* const projectile = RE::TESObjectWEAP::GetProjectile(&a_gun, ammo, &a_data);
			const auto        explodes = projectile && (projectile->data.flags & static_cast<std::uint32_t>(RE::BGSProjectile::BGSProjectileFlags::kExplosion)) != 0;
			const auto* const explosion = explodes ? projectile->data.explosionType : nullptr;
			return std::format(
				R"("damage":{},"ammo_damage":{},"explosion_damage":{},"secondary_damage":{},"projectiles":{},"capacity":{},"ammo":{},"projectile":"{:08X}",)"
				R"("automatic":{},"bolt_action":{},"scope":{},"speed":{},"attack_seconds":{},"attack_delay":{},"fire_seconds":{},"reload_speed":{},"reload_seconds":{},)"
				R"("reach":{},"min_range":{},"max_range":{},"out_of_range_damage":{},"weight":{},"value":{},"action_points":{},"crit_charge":{},"crit_damage":{},)"
				R"("sound_level":{},"stagger":{},"equip_slot":"{:08X}","aim":{},"zoom":{},"damage_types":{},"keywords":{})",
				a_data.attackDamage, Number(ammo ? ammo->data.damage : 0.0f), Number(explosion ? explosion->data.damage : 0.0f), Number(a_data.secondaryDamage),
				ranged ? static_cast<int>(ranged->numProjectiles) : 0, a_data.ammoCapacity, FormJson(ammo), projectile ? projectile->GetFormID() : 0,
				a_data.flags.all(RE::WEAPON_FLAGS::kAutomatic), a_data.flags.all(RE::WEAPON_FLAGS::kBoltAction), a_data.flags.all(RE::WEAPON_FLAGS::kHasScope),
				Number(a_data.speed), Number(a_data.attackSeconds), Number(a_data.attackDelaySec), Number(ranged ? ranged->fireSeconds : 0.0f), Number(a_data.reloadSpeed),
				Number(ranged ? ranged->reloadSeconds : 0.0f), Number(a_data.reach), Number(a_data.minRange), Number(a_data.maxRange), Number(a_data.outOfRangeDamageMult),
				Number(a_data.weight), a_data.value, Number(a_data.attackActionPointCost), Number(a_data.criticalChargeBonus), Number(a_data.criticalDamageMult),
				std::to_underlying(a_data.soundLevel.get()), std::to_underlying(a_data.staggerValue.get()), a_data.equipSlot ? a_data.equipSlot->GetFormID() : 0,
				AimJson(a_data.aimModel), ZoomJson(a_data.zoomData), DamageTypesJson(a_data.damageTypes),
				KeywordsJson(a_data.keywords ? a_data.keywords : &a_gun));  // without a change, only the item itself has them
		}

		std::string ArmorJson(const RE::TESObjectARMO& a_armor, const RE::TESObjectARMO::InstanceData& a_data)
		{
			return std::format(R"("rating":{},"health":{},"weight":{},"value":{},"index":{},"damage_types":{},"keywords":{})", a_data.rating, a_data.health, Number(a_data.weight),
				a_data.value, a_data.index, DamageTypesJson(a_data.damageTypes), KeywordsJson(a_data.keywords ? a_data.keywords : &a_armor));
		}

		std::string ItemJson(const Item& a_item)
		{
			auto* const instance = a_item.extra ? a_item.extra->GetInstanceData() : nullptr;
			auto* const named = a_item.extra ? a_item.extra->GetByType<RE::ExtraTextDisplayData>() : nullptr;
			const auto  base = RE::TESFullName::GetFullName(*a_item.object);
			std::string out = std::format(R"("id":"{:08X}","base_name":{},"name":{},"parts":{},"refused":{})", a_item.object->GetFormID(), Text(base.data()),
				Text(named ? named->GetDisplayName(a_item.object).c_str() : base.data()), PartsJson(a_item),
				List(a_item.refused, [](const std::string& a_part) { return Mailbox::JsonString(a_part); }));
			if (const auto* const gun = a_item.object->As<RE::TESObjectWEAP>()) {
				out += "," + GunJson(*gun, instance ? *static_cast<const RE::TESObjectWEAP::InstanceData*>(instance) : gun->weaponData);
			} else if (const auto* const armor = a_item.object->As<RE::TESObjectARMO>()) {
				out += "," + ArmorJson(*armor, instance ? *static_cast<const RE::TESObjectARMO::InstanceData*>(instance) : armor->armorData);
			}
			return out;
		}

		// The model that the inspect menu shows: the detailed one for a gun, and what lies on the ground for the rest.
		RE::BGSModelMaterialSwap* ModelOf(RE::TESBoundObject& a_object)
		{
			if (auto* const gun = a_object.As<RE::TESObjectWEAP>()) {
				const auto* const path = gun->firstPersonModel ? gun->firstPersonModel->GetModel() : nullptr;
				return path && *path ? gun->firstPersonModel : gun;
			}
			if (auto* const armor = a_object.As<RE::TESObjectARMO>()) {
				return std::addressof(armor->worldModel[0]);
			}
			return a_object.As<RE::BGSModelMaterialSwap>();
		}

		RE::BSModelDB::DBTraits::ArgsType LoadSettings()
		{
			RE::BSModelDB::DBTraits::ArgsType args{};
			args.prepareAfterLoad = 1;
			args.performProcess = 1;
			args.loadTextures = 1;
			return args;
		}

		// Models can hold physics data, and the game's physics engine crashes on a thread that it hasn't given memory.
		// The game does the same for each thread of its own. It stays, because the threads that serve requests never end.
		void PreparePhysics()
		{
			using Construct = void*(void*, const RE::BSFixedString*, std::int32_t, bool, std::int32_t);
			static const REL::Relocation<Construct*> construct{ REL::ID(414776) };
			static thread_local bool                 done{ false };
			alignas(16) static thread_local std::byte memory[0x260];
			if (!done) {
				done = true;
				std::ranges::fill(memory, std::byte{ 0 });
				const RE::BSFixedString name("ConsoleBridge");
				construct(memory, &name, 0x5000, false, 3);
			}
		}

		// Reads a file, or waits for the game to finish reading it.
		RE::BSResource::ErrorCode Load(const std::string& a_path, Model& a_model)
		{
			PreparePhysics();
			RE::NiPointer<RE::NiNode> source;
			const auto                error = RE::BSModelDB::Demand(a_path.c_str(), std::addressof(source), LoadSettings());
			if (source && error == RE::BSResource::ErrorCode::kNone) {
				a_model.sources.push_back(source);
			}
			return error == RE::BSResource::ErrorCode::kNone && !source ? RE::BSResource::ErrorCode::kInvalidType : error;
		}

		// The detailed versions of a part's model that the game may pick.
		std::vector<std::string> Versions(const std::string& a_path)
		{
			std::vector<std::string> out{ a_path };
			if (const auto dot = a_path.rfind('.'); dot != a_path.npos) {
				for (const auto* const ending : { "_1", "_1st" }) {
					out.push_back(a_path.substr(0, dot) + ending + a_path.substr(dot));
				}
			}
			return out;
		}

		// Main thread. Everything it needs has been read before, so it is quick.
		std::string Assemble(Model& a_model, const Item& a_item, RE::BGSModelMaterialSwap* a_swap, std::uint32_t& a_attached)
		{
			using Attach = std::uint32_t(RE::BGSObjectInstanceExtra*, RE::NiNode*, RE::BSModelDB::DBTraits::ArgsType*, RE::TESObjectREFR*, void*, bool, RE::TBO_InstanceData*, bool);
			using SwapMaterials = void(RE::NiAVObject*, RE::BGSModelMaterialSwap*, RE::BGSMaterialSwap*, RE::TBO_InstanceData*, void*);
			static const REL::Relocation<Attach*>        attach{ REL::ID(1578610) };
			static const REL::Relocation<SwapMaterials*> swapMaterials{ REL::ID(283363) };

			a_model.assembled.emplace_back(static_cast<RE::NiAVObject*>(a_model.sources.front()->Clone()));
			auto* const root = a_model.assembled.back() ? a_model.assembled.back()->IsNode() : nullptr;
			if (!root) {
				return "the model can't be copied";
			}
			auto* const mods = a_item.extra ? a_item.extra->GetByType<RE::BGSObjectInstanceExtra>() : nullptr;
			auto* const instance = a_item.extra ? a_item.extra->GetInstanceData() : nullptr;
			if (mods) {
				auto args = LoadSettings();
				a_attached = attach(mods, root, &args, nullptr, nullptr, true, instance, true);
			}
			if (a_swap) {
				swapMaterials(root, a_swap, nullptr, instance, nullptr);
			}
			root->local = RE::NiTransform::IDENTITY;
			RE::NiUpdateData update;
			root->Update(update);
			return {};
		}

		constexpr std::size_t SLOTS{ 32 };

		// One model on the body.
		struct Piece
		{
			const RE::TESForm*        armor{ nullptr };
			RE::BGSModelMaterialSwap* swap{ nullptr };
			RE::TBO_InstanceData*     instance{ nullptr };
			std::string               path;
		};

		bool Fills(const RE::BGSBipedObjectForm& a_form, std::size_t a_slot) { return (static_cast<std::uint32_t>(a_form.bipedModelData.bipedObjectSlots) >> a_slot) & 1; }

		bool FitsRace(const RE::TESObjectARMA& a_addon, const RE::TESRace* a_race)
		{
			for (auto* race = a_race; race; race = race->armorParentRace) {
				if (a_addon.formRace == race || std::ranges::find(a_addon.additionalRaces, race) != a_addon.additionalRaces.end()) {
					return true;
				}
			}
			return false;
		}

		// The game shows the body parts with index 0, and those with the item's own index or, if there are none, the
		// highest one below it.
		std::vector<RE::TESObjectARMA*> AddonsOf(const RE::TESObjectARMO& a_armor, const RE::TESObjectARMO::InstanceData* a_instance, const RE::TESRace* a_race)
		{
			const auto    wanted = (a_instance ? *a_instance : a_armor.armorData).index;
			std::uint16_t index = 0;
			for (const auto& [own, addon] : a_armor.modelArray) {
				if (addon && FitsRace(*addon, a_race) && own <= wanted) {
					index = std::max(index, own);
				}
			}
			std::vector<RE::TESObjectARMA*> out;
			for (const auto& [own, addon] : a_armor.modelArray) {
				if (addon && FitsRace(*addon, a_race) && (own == 0 || own == index)) {
					out.push_back(addon);
				}
			}
			return out;
		}

		// Main thread. What a human body wears, with bare skin where nothing covers it. Returns why it can't be, or nothing.
		std::string Dress(const Item& a_item, bool a_female, std::vector<Piece>& a_out)
		{
			auto* const data = RE::TESDataHandler::GetSingleton();
			auto* const race = data ? data->LookupForm<RE::TESRace>(0x013746, "Fallout4.esm") : nullptr;
			if (!race || !race->formSkin) {
				return "the human race is missing";
			}
			struct Slot
			{
				const Item*               item{ nullptr };
				const RE::TESObjectARMO*  armor{ nullptr };
				RE::TESObjectARMA*        addon{ nullptr };
			};
			std::array<Slot, SLOTS> slots{};
			const auto              sex = static_cast<std::size_t>(a_female ? 1 : 0);
			const auto              instanceOf = [](const Item* a_worn) {
                return a_worn && a_worn->extra ? static_cast<const RE::TESObjectARMO::InstanceData*>(a_worn->extra->GetInstanceData()) : nullptr;
			};
			// The way the game does it: a piece pushes out what shares a slot, then takes its slots by priority.
			const auto putOn = [&](const Item* a_worn, const RE::TESObjectARMO& a_armor) {
				for (std::size_t i = 0; i < SLOTS; ++i) {
					const auto* const addon = slots[i].addon;
					if (addon && Fills(a_armor, i)) {
						for (auto& slot : slots) {
							if (slot.addon == addon) {
								slot = {};
							}
						}
					}
				}
				const auto priority = [&](const RE::TESObjectARMA& a_addon) { return static_cast<std::uint8_t>(a_addon.data.priorities[sex]); };
				const auto addons = AddonsOf(a_armor, instanceOf(a_worn), race);
				for (auto* const addon : addons) {
					for (std::size_t i = 0; i < SLOTS; ++i) {
						if (Fills(*addon, i) && (!slots[i].addon || priority(*slots[i].addon) <= priority(*addon))) {
							slots[i] = { a_worn, &a_armor, addon };
						}
					}
				}
				return !addons.empty();
			};

			putOn(nullptr, *race->formSkin);
			std::vector<const Item*> worn{ &a_item };
			for (const auto& item : a_item.also) {
				worn.push_back(&item);
			}
			for (const auto* const item : worn) {
				const auto* const armor = item->object->As<RE::TESObjectARMO>();
				if (!armor || !putOn(item, *armor)) {
					return std::format("{:08X} has no model for a human body", item->object->GetFormID());
				}
			}

			const auto add = [&](const Slot& a_slot, RE::BGSModelMaterialSwap* a_model) {
				const auto* const path = a_model->GetModel();
				if (path && *path) {
					a_out.push_back({ a_slot.armor, a_model, a_slot.item && a_slot.item->extra ? a_slot.item->extra->GetInstanceData() : nullptr, path });
				}
			};
			std::set<const void*> done;
			for (const auto& slot : slots) {
				if (!slot.addon || !done.insert(slot.addon).second) {
					continue;
				}
				auto&             own = slot.addon->bipedModel[sex];
				const auto* const path = own.GetModel();
				add(slot, path && *path ? &own : &slot.addon->bipedModel[0]);
				const auto* const mods = slot.item && slot.item->extra && done.insert(slot.item).second ? slot.item->extra->GetByType<RE::BGSObjectInstanceExtra>() : nullptr;
				for (const auto& part : mods ? mods->GetIndexData() : std::span<RE::BGSMod::ObjectIndexData>{}) {
					if (auto* const mod = part.disabled ? nullptr : RE::TESForm::GetFormByID<Mod>(part.objectID)) {
						add(slot, mod);
					}
				}
			}
			return a_out.empty() ? "nothing of it has a model" : "";
		}

		// So that the game's memory can be searched for damage between the steps.
		void Pause(std::uint32_t a_milliseconds, std::string_view a_after)
		{
			if (a_milliseconds) {
				REX::INFO("pause {} ms after: {}", a_milliseconds, a_after);
				std::this_thread::sleep_for(std::chrono::milliseconds(a_milliseconds));
			}
		}

		// Each file of worn gear has the bones it hangs on, in the pose it was made for. That is the same pose for all of
		// them, so the pieces fit together without a body to put them on.
		// The main thread does it at once, or in single steps with a pause after each.
		std::string AssembleWorn(Model& a_model, const std::vector<Piece>& a_pieces, std::uint32_t a_pause, double& a_took)
		{
			if (a_pieces.empty()) {
				return "none of its models can be loaded";
			}
			using SwapMaterials = void(RE::NiAVObject*, RE::BGSModelMaterialSwap*, RE::BGSMaterialSwap*, RE::TBO_InstanceData*, void*);
			static const REL::Relocation<SwapMaterials*> swapMaterials{ REL::ID(283363) };
			std::string                                                why;
			std::vector<std::pair<std::string, std::function<void()>>> steps;
			for (std::size_t i = 0; i < a_pieces.size(); ++i) {
				steps.emplace_back("copied " + a_pieces[i].path, [&, i]() {
					a_model.assembled.emplace_back(static_cast<RE::NiAVObject*>(a_model.sources[i]->Clone()));
					if (!a_model.assembled.back()) {
						why = a_pieces[i].path + " can't be copied";
					}
				});
				steps.emplace_back("swapped materials of " + a_pieces[i].path, [&, i]() {
					swapMaterials(a_model.assembled[i].get(), a_pieces[i].swap, nullptr, a_pieces[i].instance, nullptr);
				});
				steps.emplace_back("updated " + a_pieces[i].path, [&, i]() {
					RE::NiUpdateData update;
					a_model.assembled[i]->Update(update);
				});
			}
			const auto run = [&](std::span<const std::pair<std::string, std::function<void()>>> a_steps) {
				auto error = Console::OnMainThread([&]() {
					const auto start = Clock::now();
					for (const auto& [name, step] : a_steps) {
						if (why.empty()) {
							step();
						}
					}
					a_took += std::chrono::duration<double, std::milli>(Clock::now() - start).count();
				});
				if (why.empty()) {
					why = std::move(error);
				}
			};
			if (!a_pause) {
				run(steps);
			}
			for (std::size_t i = 0; a_pause && why.empty() && i < steps.size(); ++i) {
				run({ &steps[i], 1 });
				Pause(a_pause, steps[i].first);
			}
			return why;
		}

		std::string PictureJson(const Draw::Result& a_picture, const std::filesystem::path& a_file, std::uint32_t a_attached)
		{
			const auto shapes = [&](bool a_drawn) {
				std::vector<const Draw::Shape*> out;
				for (const auto& shape : a_picture.shapes) {
					if (shape.left.empty() == a_drawn) {
						out.push_back(&shape);
					}
				}
				return out;
			};
			const auto file = a_file.u8string();
			return std::format(
				R"("picture":{},"width":{},"height":{},"scale":{},"parts_with_model":{},"views":{},"shapes":{},"not_drawn":{},"missing_textures":{},"soft_textures":{},"main_thread_ms":{:.1f},"longest_step_ms":{:.1f})",
				Mailbox::JsonString(std::string(file.begin(), file.end())), a_picture.width, a_picture.height, Number(a_picture.scale), a_attached,
				List(a_picture.tiles, [](const Draw::Tile& a_tile) {
					return std::format(R"({{"view":"{}","x":{},"y":{},"width":{},"height":{},"units_across":{},"units_tall":{}}})", a_tile.view, a_tile.x, a_tile.y, a_tile.width,
						a_tile.height, Number(a_tile.across), Number(a_tile.tall));
				}),
				List(shapes(true), [](const Draw::Shape* a_shape) { return std::format(R"({{"name":{},"triangles":{}}})", Mailbox::JsonString(a_shape->name), a_shape->triangles); }),
				List(shapes(false), [](const Draw::Shape* a_shape) { return std::format(R"({{"name":{},"why":{}}})", Mailbox::JsonString(a_shape->name), Mailbox::JsonString(a_shape->left)); }),
				List(a_picture.missing, [](const std::string& a_texture) { return Mailbox::JsonString(a_texture); }),
				List(a_picture.soft, [](const auto& a_texture) { return std::format(R"({{"name":{},"halved":{}}})", Mailbox::JsonString(a_texture.first), a_texture.second); }), a_picture.mainThread, a_picture.longest);
		}
	}

	std::pair<std::string, std::string> Describe(const Order::Request& a_request)
	{
		if (a_request.item.plugin.empty()) {
			return { "", "!item needs an item" };
		}
		std::string out, why;
		auto        error = Console::OnMainThread([&]() {
            Item item;
            why = Make(a_request, item);
            if (why.empty()) {
                out = "{" + ItemJson(item) + "}";
            }
        });
		return { out, error.empty() ? why : error };
	}

	std::pair<std::string, std::string> Render(const Order::Request& a_request, const std::filesystem::path& a_folder)
	{
		Item                      item;
		Model                     model;
		std::string               why, about, path;
		std::vector<std::string>  partModels;
		std::vector<Piece>        pieces;
		RE::BGSModelMaterialSwap* swap{ nullptr };
		if (a_request.item.plugin.empty()) {
			path = a_request.model;
		} else if (auto error = Console::OnMainThread([&]() {
					   why = Make(a_request, item);
					   if (!why.empty()) {
						   return;
					   }
					   about = ItemJson(item) + ",";
					   if (a_request.worn) {
						   why = Dress(item, a_request.female, pieces);
						   return;
					   }
					   swap = ModelOf(*item.object);
					   path = swap && swap->GetModel() ? swap->GetModel() : "";
					   const auto* const mods = item.extra ? item.extra->GetByType<RE::BGSObjectInstanceExtra>() : nullptr;
					   for (const auto& part : mods ? mods->GetIndexData() : std::span<RE::BGSMod::ObjectIndexData>{}) {
						   const auto* const mod = RE::TESForm::GetFormByID<Mod>(part.objectID);
						   const auto* const file = mod && !part.disabled ? mod->GetModel() : nullptr;
						   if (file && *file) {
							   partModels.emplace_back(file);
						   }
					   }
				   });
				   !error.empty() || !why.empty()) {
			return { "", error.empty() ? why : error };
		}
		if (path.empty() && pieces.empty()) {
			return { "", "it has no model" };
		}

		Pause(a_request.pause, "item made");

		// Files are read here, so that the game goes on meanwhile.
		std::vector<std::string> missing;
		if (pieces.empty()) {
			if (const auto error = Load(path, model); error != RE::BSResource::ErrorCode::kNone) {
				return { "", std::format("{} can't be loaded (error {})", path, std::to_underlying(error)) };
			}
			Pause(a_request.pause, "read " + path);
		}
		std::erase_if(pieces, [&](const Piece& a_piece) {
			const auto bad = Load(a_piece.path, model) != RE::BSResource::ErrorCode::kNone;
			if (bad) {
				missing.push_back(a_piece.path);
			}
			Pause(a_request.pause, "read " + a_piece.path);
			return bad;
		});
		for (const auto& part : partModels) {
			bool any = false;
			for (const auto& version : Versions(part)) {
				any = Load(version, model) == RE::BSResource::ErrorCode::kNone || any;
			}
			if (!any) {
				missing.push_back(part);
			}
		}

		std::uint32_t attached{ 0 };
		double        took{ 0.0 };
		std::string   error;
		if (a_request.worn) {
			why = AssembleWorn(model, pieces, a_request.pause, took);
		} else {
			error = Console::OnMainThread([&]() {
				const auto start = Clock::now();
				why = Assemble(model, item, swap, attached);
				took = std::chrono::duration<double, std::milli>(Clock::now() - start).count();
			});
			Pause(a_request.pause, "assembled");
		}

		std::string out;
		if (error.empty() && why.empty()) {
			auto request = a_request;
			if (request.views.empty()) {
				request.views.push_back(Order::VIEWS[0]);
				if (request.worn) {
					request.views = { Order::VIEWS[2], Order::VIEWS[0], Order::VIEWS[3] };
				}
			}
			std::error_code ignored;
			std::filesystem::create_directories(a_folder, ignored);
			const auto file = a_folder / ((request.name.empty() ? "render" : request.name) + ".png");
			std::filesystem::remove(file, ignored);
			auto picture = Draw::Models(model.assembled, request, file, Console::OnMainThread);
			Pause(a_request.pause, "drawn");
			picture.mainThread += took;
			picture.longest = std::max(picture.longest, took);
			error = picture.error;
			out = "{" + about + std::format(R"("model":{},"worn":{},"missing_models":{},)", Mailbox::JsonString(path), List(pieces, [](const Piece& a_piece) {
				return std::format(R"({{"armor":"{:08X}","model":{}}})", a_piece.armor->GetFormID(), Mailbox::JsonString(a_piece.path));
			}), List(missing, [](const std::string& a_file) { return Mailbox::JsonString(a_file); })) +
			      PictureJson(picture, file, attached) + "}";
		}

		// The game may be using what the model shares with others.
		const auto kept = std::make_shared<std::pair<Model, Item>>(std::move(model), std::move(item));
		const auto freed = Console::OnMainThread([kept]() { *kept = {}; });
		if (!freed.empty()) {
			new std::shared_ptr<std::pair<Model, Item>>(kept);  // better never than on the wrong thread
		}
		Pause(a_request.pause, "let go");
		return { out, error.empty() ? why : error };
	}

	std::pair<std::string, std::string> Roll(const Order::Request& a_request)
	{
		if (a_request.item.plugin.empty()) {
			return { "", "!roll needs a leveled list" };
		}
		struct Tally
		{
			std::uint32_t rolls{ 0 };  // that gave at least one
			std::uint64_t total{ 0 };
		};
		std::map<const RE::TESForm*, Tally> found;
		std::uint32_t                       done = 0, empty = 0;
		std::string                         out, why;
		while (done < a_request.count && why.empty()) {
			// A few at a time, so that no frame gets long.
			auto error = Console::OnMainThread([&]() {
				auto* const form = Find(a_request.item);
				auto* const list = form ? form->As<RE::TESLevItem>() : nullptr;
				if (!list) {
					why = Written(a_request.item) + " is no list of items in this game";
					return;
				}
				const auto end = Clock::now() + std::chrono::milliseconds(2);
				do {
					RE::BSScrapArray<RE::CALCED_OBJECT> result;
					list->CalculateCurrentFormList(static_cast<std::uint16_t>(a_request.level), 1, result);
					std::set<const RE::TESForm*> once;
					for (const auto& entry : result) {
						if (entry.object) {
							auto& tally = found[entry.object];
							tally.total += static_cast<std::uint64_t>(std::max(entry.count, 0));
							tally.rolls += once.insert(entry.object).second;
						}
					}
					empty += once.empty();
					++done;
				} while (done < a_request.count && Clock::now() < end);
			});
			if (!error.empty()) {
				why = std::move(error);
			}
		}
		if (why.empty()) {
			why = Console::OnMainThread([&]() {
				out = std::format(R"({{"rolls":{},"level":{},"empty":{},"items":{}}})", done, a_request.level, empty, List(found, [](const auto& a_entry) {
					return std::format(R"({{"id":"{:08X}","name":{},"rolls":{},"total":{}}})", a_entry.first->GetFormID(), Text(RE::TESFullName::GetFullName(*a_entry.first).data()),
						a_entry.second.rolls, a_entry.second.total);
				}));
			});
		}
		return { out, why };
	}

	std::pair<std::string, std::string> Give(const std::vector<Order::Gift>& a_gifts)
	{
		std::vector<std::string> added, failed;
		std::size_t              next = 0;
		std::uint32_t            made = 0;  // of the current gun or armor, which go one at a time
		std::string              why;
		while (next < a_gifts.size() && why.empty()) {
			// A few at a time, so that no frame gets long.
			auto error = Console::OnMainThread([&]() {
				const auto player = RE::PlayerCharacter::GetSingleton();
				if (!player || !player->GetParentCell()) {
					why = "there is no game loaded";
					return;
				}
				const auto end = Clock::now() + std::chrono::milliseconds(4);
				do {
					const auto& gift = a_gifts[next];
					auto* const form = Find(gift.form);
					auto*       object = form ? form->As<RE::TESBoundObject>() : nullptr;
					// A part is carried as its loose item.
					if (auto* const mod = form ? form->As<Mod>() : nullptr) {
						object = mod->GetLooseMod();
					}
					const auto type = object ? object->GetFormType() : RE::ENUM_FORM_ID::kNONE;
					const bool built = type == RE::ENUM_FORM_ID::kWEAP || type == RE::ENUM_FORM_ID::kARMO;
					if (!built && type != RE::ENUM_FORM_ID::kAMMO && type != RE::ENUM_FORM_ID::kMISC && type != RE::ENUM_FORM_ID::kALCH && type != RE::ENUM_FORM_ID::kBOOK &&
						type != RE::ENUM_FORM_ID::kKEYM && type != RE::ENUM_FORM_ID::kNOTE) {
						const auto reason = !form ? "not in this game" : form->As<Mod>() ? "a part with no loose item" : "not something to carry";
						failed.push_back(std::format(R"({{"item":{},"why":"{}"}})", Mailbox::JsonString(Written(gift.form)), reason));
						++next;
						continue;
					}
					RE::BSTSmartPointer<RE::ExtraDataList> extra;
					if (built) {  // with the parts it comes with, as from the console
						extra.reset(new RE::ExtraDataList());
						RE::BGSMod::Template::Items::CreateInstanceDataForObjectAndExtra(*object, *extra, nullptr, true);
					}
					player->AddObjectToContainer(object, extra, built ? 1 : static_cast<std::int32_t>(gift.count), nullptr, RE::ITEM_REMOVE_REASON::kNone);
					if (built && ++made < gift.count) {
						continue;
					}
					made = 0;
					added.push_back(std::format(R"({{"item":{},"name":{},"count":{}}})", Mailbox::JsonString(Written(gift.form)), Text(RE::TESFullName::GetFullName(*object).data()), gift.count));
					++next;
				} while (next < a_gifts.size() && Clock::now() < end);
			});
			if (!error.empty()) {
				why = std::move(error);
			}
		}
		const auto same = [](const std::string& a_json) { return a_json; };
		// What went in before a fault stays, so it is listed either way.
		return { std::format(R"({{"added":{},"failed":{}}})", List(added, same), List(failed, same)), why };
	}
}
