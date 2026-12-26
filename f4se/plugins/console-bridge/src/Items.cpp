#include "Items.h"

#include "Console.h"
#include "Draw.h"
#include "Mailbox.h"

#include <chrono>
#include <cmath>
#include <format>
#include <map>
#include <mutex>
#include <set>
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
		};

		// Everything the game has loaded for a model, let go on the main thread.
		struct Model
		{
			std::vector<RE::NiPointer<RE::NiNode>> sources;
			RE::NiPointer<RE::NiAVObject>          assembled;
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
				R"("sound_level":{},"stagger":{},"equip_slot":"{:08X}","aim":"{:08X}","zoom":"{:08X}","damage_types":{},"keywords":{})",
				a_data.attackDamage, Number(ammo ? ammo->data.damage : 0.0f), Number(explosion ? explosion->data.damage : 0.0f), Number(a_data.secondaryDamage),
				ranged ? static_cast<int>(ranged->numProjectiles) : 0, a_data.ammoCapacity, FormJson(ammo), projectile ? projectile->GetFormID() : 0,
				a_data.flags.all(RE::WEAPON_FLAGS::kAutomatic), a_data.flags.all(RE::WEAPON_FLAGS::kBoltAction), a_data.flags.all(RE::WEAPON_FLAGS::kHasScope),
				Number(a_data.speed), Number(a_data.attackSeconds), Number(a_data.attackDelaySec), Number(ranged ? ranged->fireSeconds : 0.0f), Number(a_data.reloadSpeed),
				Number(ranged ? ranged->reloadSeconds : 0.0f), Number(a_data.reach), Number(a_data.minRange), Number(a_data.maxRange), Number(a_data.outOfRangeDamageMult),
				Number(a_data.weight), a_data.value, Number(a_data.attackActionPointCost), Number(a_data.criticalChargeBonus), Number(a_data.criticalDamageMult),
				std::to_underlying(a_data.soundLevel.get()), std::to_underlying(a_data.staggerValue.get()), a_data.equipSlot ? a_data.equipSlot->GetFormID() : 0,
				a_data.aimModel ? a_data.aimModel->GetFormID() : 0, a_data.zoomData ? a_data.zoomData->GetFormID() : 0, DamageTypesJson(a_data.damageTypes),
				KeywordsJson(a_data.keywords));
		}

		std::string ArmorJson(const RE::TESObjectARMO::InstanceData& a_data)
		{
			return std::format(R"("rating":{},"health":{},"weight":{},"value":{},"index":{},"damage_types":{},"keywords":{})", a_data.rating, a_data.health, Number(a_data.weight),
				a_data.value, a_data.index, DamageTypesJson(a_data.damageTypes), KeywordsJson(a_data.keywords));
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
				out += "," + ArmorJson(instance ? *static_cast<const RE::TESObjectARMO::InstanceData*>(instance) : armor->armorData);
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
		// The game does the same for each thread of its own. It stays, because the thread that serves requests never ends.
		void PreparePhysics()
		{
			static std::once_flag once;
			std::call_once(once, []() {
				using Construct = void*(void*, const RE::BSFixedString*, std::int32_t, bool, std::int32_t);
				static const REL::Relocation<Construct*> construct{ REL::ID(414776) };
				alignas(16) static std::byte             memory[0x260]{};
				const RE::BSFixedString                  name("ConsoleBridge");
				construct(memory, &name, 0x5000, false, 3);
			});
		}

		// Reads a file, or waits for the game to finish reading it.
		RE::BSResource::ErrorCode Load(const std::string& a_path, Model& a_model)
		{
			PreparePhysics();
			RE::NiPointer<RE::NiNode> source;
			const auto                error = RE::BSModelDB::Demand(a_path.c_str(), std::addressof(source), LoadSettings());
			if (source) {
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

			a_model.assembled.reset(static_cast<RE::NiAVObject*>(a_model.sources.front()->Clone()));
			auto* const root = a_model.assembled ? a_model.assembled->IsNode() : nullptr;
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
				R"("picture":{},"width":{},"height":{},"scale":{},"parts_with_model":{},"views":{},"shapes":{},"not_drawn":{},"missing_textures":{},"main_thread_ms":{:.1f},"longest_step_ms":{:.1f})",
				Mailbox::JsonString(std::string(file.begin(), file.end())), a_picture.width, a_picture.height, Number(a_picture.scale), a_attached,
				List(a_picture.tiles, [](const Draw::Tile& a_tile) {
					return std::format(R"({{"view":"{}","x":{},"y":{},"width":{},"height":{},"units_across":{},"units_tall":{}}})", a_tile.view, a_tile.x, a_tile.y, a_tile.width,
						a_tile.height, Number(a_tile.across), Number(a_tile.tall));
				}),
				List(shapes(true), [](const Draw::Shape* a_shape) { return std::format(R"({{"name":{},"triangles":{}}})", Mailbox::JsonString(a_shape->name), a_shape->triangles); }),
				List(shapes(false), [](const Draw::Shape* a_shape) { return std::format(R"({{"name":{},"why":{}}})", Mailbox::JsonString(a_shape->name), Mailbox::JsonString(a_shape->left)); }),
				List(a_picture.missing, [](const std::string& a_texture) { return Mailbox::JsonString(a_texture); }), a_picture.mainThread, a_picture.longest);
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
		RE::BGSModelMaterialSwap* swap{ nullptr };
		if (a_request.item.plugin.empty()) {
			path = a_request.model;
		} else if (auto error = Console::OnMainThread([&]() {
					   why = Make(a_request, item);
					   if (!why.empty()) {
						   return;
					   }
					   about = ItemJson(item) + ",";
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
		if (path.empty()) {
			return { "", "it has no model" };
		}

		// Files are read here, so that the game goes on meanwhile.
		if (const auto error = Load(path, model); error != RE::BSResource::ErrorCode::kNone) {
			return { "", std::format("{} can't be loaded (error {})", path, std::to_underlying(error)) };
		}
		std::vector<std::string> missing;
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
		auto          error = Console::OnMainThread([&]() {
            const auto start = Clock::now();
            why = Assemble(model, item, swap, attached);
            took = std::chrono::duration<double, std::milli>(Clock::now() - start).count();
        });

		std::string out;
		if (error.empty() && why.empty()) {
			auto request = a_request;
			if (request.views.empty()) {
				request.views.push_back(Order::VIEWS[0]);
			}
			std::error_code ignored;
			std::filesystem::create_directories(a_folder, ignored);
			const auto file = a_folder / ((request.name.empty() ? "render" : request.name) + ".png");
			std::filesystem::remove(file, ignored);
			auto picture = Draw::Model(*model.assembled, request, file, Console::OnMainThread);
			picture.mainThread += took;
			picture.longest = std::max(picture.longest, took);
			error = picture.error;
			out = "{" + about + std::format(R"("model":{},"missing_models":{},)", Mailbox::JsonString(path), List(missing, [](const std::string& a_file) { return Mailbox::JsonString(a_file); })) +
			      PictureJson(picture, file, attached) + "}";
		}

		// The game may be using what the model shares with others.
		const auto kept = std::make_shared<Model>(std::move(model));
		const auto freed = Console::OnMainThread([kept]() {
			kept->assembled.reset();
			kept->sources.clear();
		});
		if (!freed.empty()) {
			new std::shared_ptr<Model>(kept);  // better never than on the wrong thread
		}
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
}
