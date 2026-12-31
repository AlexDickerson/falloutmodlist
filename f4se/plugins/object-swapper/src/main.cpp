#include "Rules.h"

#include <Startup.h>

// Swaps placed objects as Data\*_SWAP.ini says, the moment the game sets them up. Derived from Base Object Swapper by
// powerofthree (https://github.com/powerof3/BaseObjectSwapperF4, MIT, see THIRD-PARTY-NOTICES.md): the hook, the order in
// which rules count and the file format are its work. README.md lists what differs.
//
// References are set up on the game's loading threads as well. The rules don't change after the files are read, and what is
// remembered about single references has a lock.

namespace
{
	using Condition = std::variant<RE::TESForm*, std::string>;  // a location, region, cell or keyword; or an editor ID

	struct Rule
	{
		std::vector<Condition>            only;
		std::vector<Condition>            notIn;
		std::vector<RE::TESBoundObject*>  to;
		Rules::Properties                 properties;
		Rules::Chance                     chance;

		bool Conditional() const { return !only.empty() || !notIn.empty(); }
	};

	using RuleMap = std::unordered_map<RE::TESFormID, std::vector<Rule>>;

	RuleMap              references;
	RuleMap              forms;
	RuleMap              properties;
	std::atomic_uint32_t swapped{ 0 };
	std::atomic_uint32_t adjusted{ 0 };

	// Swapped objects that came from a leveled list. The game would roll the list again and undo the swap.
	std::mutex                        keptLock;
	std::unordered_set<RE::TESFormID> kept;

	bool IsKept(const RE::TESObjectREFR* a_reference)
	{
		const std::scoped_lock locked{ keptLock };
		return kept.contains(a_reference->GetFormID());
	}

	void Keep(const RE::TESObjectREFR* a_reference, bool a_keep)
	{
		const std::scoped_lock locked{ keptLock };
		if (a_keep) {
			kept.insert(a_reference->GetFormID());
		} else {
			kept.erase(a_reference->GetFormID());
		}
	}

	RE::TESForm* Find(const Rules::Name& a_name)
	{
		if (!a_name.id) {
			return RE::TESForm::GetFormByEditorID(a_name.text);
		}
		if (a_name.plugin.empty()) {
			return RE::TESForm::GetFormByID(*a_name.id);
		}
		const auto data = RE::TESDataHandler::GetSingleton();
		const auto file = data ? data->LookupModByName(a_name.plugin) : nullptr;
		if (!file || file->compileIndex == 0xFF) {
			return nullptr;
		}
		return RE::TESForm::GetFormByID(Rules::FullID(*a_name.id, file->compileIndex, file->smallFileCompileIndex));
	}

	// Placed objects may not be loaded yet, so for them only the ID is needed.
	RE::TESFormID FindID(const Rules::Name& a_name)
	{
		if (a_name.id && a_name.plugin.empty()) {
			return *a_name.id;
		}
		if (a_name.id) {
			const auto data = RE::TESDataHandler::GetSingleton();
			const auto file = data ? data->LookupModByName(a_name.plugin) : nullptr;
			return file && file->compileIndex != 0xFF ? Rules::FullID(*a_name.id, file->compileIndex, file->smallFileCompileIndex) : 0;
		}
		const auto form = Find(a_name);
		return form ? form->GetFormID() : 0;
	}

	std::vector<Condition> FindConditions(const std::vector<std::string>& a_texts)
	{
		std::vector<Condition> result;
		for (const auto& text : a_texts) {
			const auto name = Rules::ReadName(text);
			const auto form = name ? Find(*name) : nullptr;
			if (form) {
				result.emplace_back(form);
			} else {
				REX::INFO("  condition \"{}\": no such form, so it is compared with the editor IDs of cells and keywords", text);
				result.emplace_back(text);
			}
		}
		return result;
	}

	struct Tally
	{
		int good{ 0 };
		int bad{ 0 };
	};

	void ReadSwapFile(const std::filesystem::path& a_path, Tally& a_total)
	{
		std::ifstream     file{ a_path, std::ios::binary };
		std::stringstream content;
		content << file.rdbuf();
		const auto fileName = a_path.filename().string();

		std::optional<Rules::Section> section;
		std::vector<Condition>        only, notIn;
		Tally                         tally;
		const auto                    fault = [&](const Rules::FileLine& a_line, std::string_view a_why) {
            REX::WARN("{} line {}: {}: {}", fileName, a_line.number, a_why, a_line.text);
            ++tally.bad;
		};
		for (const auto& line : Rules::ReadFile(content.view())) {
			if (line.section) {
				section = Rules::ReadSection(line.text);
				if (section) {
					only = FindConditions(section->only);
					notIn = FindConditions(section->notIn);
				} else {
					REX::WARN("{} line {}: unknown section [{}], left out", fileName, line.number, line.text);
				}
				continue;
			}
			if (!section) {
				continue;
			}
			const auto read = Rules::ReadLine(line.text, section->kind);
			if (!read) {
				fault(line, "not understood");
				continue;
			}
			const auto from = FindID(read->from);
			if (!from) {
				fault(line, read->from.id ? "the object to swap isn't there" : "no object to swap with this editor ID (the game keeps few of them)");
				continue;
			}
			Rule rule{ only, notIn, {}, read->properties, read->chance };
			for (const auto& name : read->to) {
				const auto form = Find(name);
				if (const auto object = form ? form->As<RE::TESBoundObject>() : nullptr) {
					rule.to.push_back(object);
				} else {
					REX::WARN("{} line {}: {}: {}", fileName, line.number, form ? "can't be placed" : name.id ? "isn't there" : "no such editor ID (the game keeps few of them)", name.text);
				}
			}
			if (section->kind != Rules::Kind::kProperties && rule.to.empty()) {
				fault(line, "nothing to swap to");
				continue;
			}
			auto& map = section->kind == Rules::Kind::kForms ? forms : section->kind == Rules::Kind::kReferences ? references : properties;
			map[from].push_back(std::move(rule));
			++tally.good;
		}
		REX::INFO("{}: {} rules, {} lines that don't work", fileName, tally.good, tally.bad);
		a_total.good += tally.good;
		a_total.bad += tally.bad;
	}

	// On the first object that the game sets up: by then the plugins' other records are there.
	void ReadFiles()
	{
		const auto                         start = std::chrono::steady_clock::now();
		std::vector<std::filesystem::path> paths;
		std::error_code                    error;
		for (const auto& entry : std::filesystem::directory_iterator("Data", error)) {
			const auto& path = entry.path();
			if (Rules::Same(path.extension().string(), ".ini") && path.stem().string().size() >= 5 && Rules::Same(path.stem().string().substr(path.stem().string().size() - 5), "_SWAP")) {
				paths.push_back(path);
			}
		}
		std::ranges::sort(paths);
		Tally total;
		for (const auto& path : paths) {
			ReadSwapFile(path, total);
		}
		REX::INFO("{} files, {} rules, {} lines that don't work, {} ms", paths.size(), total.good, total.bad,
			std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now() - start).count());
	}

	// Where an object is, looked up only if a rule has conditions
	class Place
	{
	public:
		Place(const RE::TESObjectREFR* a_reference, const RE::TESForm* a_base) :
			_reference(a_reference), _base(a_base), _cell(a_reference->GetSaveParentCell()), _location(a_reference->GetCurrentLocation())
		{}

		bool Fits(const Rule& a_rule) const
		{
			const auto fits = [this](const Condition& a_condition) { return Fits(a_condition); };
			return std::ranges::none_of(a_rule.notIn, fits) && (a_rule.only.empty() || std::ranges::any_of(a_rule.only, fits));
		}

	private:
		bool Fits(const Condition& a_condition) const
		{
			if (const auto text = std::get_if<std::string>(&a_condition)) {
				const auto cellName = _cell ? _cell->GetFormEditorID() : nullptr;
				const auto keywords = _base->As<RE::BGSKeywordForm>();
				return (cellName && Rules::Same(cellName, *text)) || (_location && _location->HasKeywordString(*text)) || (keywords && keywords->HasKeywordString(*text));
			}
			const auto form = std::get<RE::TESForm*>(a_condition);
			if (const auto location = form->As<RE::BGSLocation>()) {
				return _location && (_location == location || _location->IsParent(location));
			}
			if (const auto keyword = form->As<RE::BGSKeyword>()) {
				return (_location && _location->HasKeywordID(keyword->GetFormID())) || _reference->HasKeywordHelper(keyword, nullptr);
			}
			if (const auto region = form->As<RE::TESRegion>()) {
				const auto regions = _cell ? _cell->GetRegionList(false) : nullptr;
				if (regions) {
					for (const auto other : *regions) {
						if (other == region) {
							return true;
						}
					}
				}
				return false;
			}
			return _cell == form;
		}

		const RE::TESObjectREFR* _reference;
		const RE::TESForm*       _base;
		RE::TESObjectCELL*       _cell;
		RE::BGSLocation*         _location;
	};

	enum Use : std::uint32_t
	{
		kChance,
		kPick,
		kX,
		kY,
		kZ,
		kTurnX,
		kTurnY,
		kTurnZ,
		kScale
	};

	class Dice
	{
	public:
		Dice(Rules::Dice a_dice, const RE::TESObjectREFR* a_reference, const RE::TESForm* a_base) :
			_seed(a_reference->GetFormID())
		{
			if (a_dice == Rules::Dice::kRandom) {
				_seed = static_cast<std::uint64_t>(std::chrono::steady_clock::now().time_since_epoch().count()) ^ (_seed << 32);
			} else if (a_dice == Rules::Dice::kLocation) {
				const RE::TESForm* place = a_reference->GetCurrentLocation();
				if (!place) {
					place = a_reference->GetSaveParentCell();
				}
				if (place) {
					_seed = std::uint64_t{ place->GetFormID() } << 32 | a_base->GetFormID();
				}
			}
		}

		float operator()(Use a_use) const { return Rules::Roll(_seed, a_use); }

	private:
		std::uint64_t _seed;
	};

	bool Lucky(const Rule& a_rule, const RE::TESObjectREFR* a_reference, const RE::TESForm* a_base)
	{
		return a_rule.chance.percent >= 100.0f || Dice(a_rule.chance.dice, a_reference, a_base)(kChance) * 100.0f < a_rule.chance.percent;
	}

	// The last rule that fits counts. Those with conditions go before those without.
	const Rule* Choose(const RuleMap& a_map, RE::TESFormID a_id, const RE::TESObjectREFR* a_reference, const RE::TESForm* a_base)
	{
		const auto found = a_map.find(a_id);
		if (found == a_map.end()) {
			return nullptr;
		}
		std::optional<Place> place;
		for (const bool conditional : { true, false }) {
			for (const auto& rule : found->second | std::views::reverse) {
				if (rule.Conditional() != conditional) {
					continue;
				}
				if (conditional) {
					if (!place) {
						place.emplace(a_reference, a_base);
					}
					if (!place->Fits(rule)) {
						continue;
					}
				}
				if (Lucky(rule, a_reference, a_base)) {
					return &rule;
				}
			}
		}
		return nullptr;
	}

	void Adjust(RE::TESObjectREFR* a_reference, const Rules::Properties& a_properties, const Dice& a_dice)
	{
		const auto move = [&](RE::NiPoint3& a_point, const Rules::Point& a_by, Use a_x, Use a_y, Use a_z) {
			const RE::NiPoint3 by{ a_by.x.At(a_dice(a_x)), a_by.y.At(a_dice(a_y)), a_by.z.At(a_dice(a_z)) };
			a_point.x = (a_by.relative ? a_point.x : 0.0f) + by.x;
			a_point.y = (a_by.relative ? a_point.y : 0.0f) + by.y;
			a_point.z = (a_by.relative ? a_point.z : 0.0f) + by.z;
		};
		if (a_properties.position) {
			move(a_reference->data.location, *a_properties.position, kX, kY, kZ);
		}
		if (a_properties.rotation) {
			move(a_reference->data.angle, *a_properties.rotation, kTurnX, kTurnY, kTurnZ);
		}
		if (a_properties.scale) {
			const auto value = a_properties.scale->value.At(a_dice(kScale)) * (a_properties.scale->absolute ? 1.0f : static_cast<float>(a_reference->refScale));
			a_reference->refScale = static_cast<std::uint16_t>(std::clamp(value, 1.0f, 1000.0f));  // the game's own limit is 10 times
		}
		a_reference->formFlags = (a_reference->formFlags & ~a_properties.clearFlags) | a_properties.setFlags;
	}

	// One object from a leveled list. Nothing if the list gives nothing.
	RE::TESBoundObject* Roll(RE::TESBoundObject* a_object, RE::TESObjectREFR* a_reference)
	{
		const auto list = a_object->As<RE::TESLevItem>();
		if (!list || a_reference->GetEncounterZone()) {  // as in the original: with a zone the game rolls the list itself
			return a_object;
		}
		RE::BSScrapArray<RE::CALCED_OBJECT> rolled;
		list->CalculateCurrentFormListForRef(a_reference, rolled, false);
		return rolled.empty() ? nullptr : rolled.front().object;
	}

	void Swap(RE::TESObjectREFR* a_reference)
	{
		Keep(a_reference, false);  // a new object can have the ID of an old one
		const auto base = a_reference->GetObjectReference();
		if (!base) {
			return;
		}
		static std::once_flag read;
		std::call_once(read, ReadFiles);

		// Files can also name the material swap of an object's model.
		const auto model = base->As<RE::BGSModelMaterialSwap>();
		const auto material = model && model->swapForm ? model->swapForm->GetFormID() : 0;
		const auto byBase = [&](const RuleMap& a_map) {
			const auto rule = Choose(a_map, base->GetFormID(), a_reference, base);
			return rule || !material ? rule : Choose(a_map, material, a_reference, base);
		};
		const bool placed = !a_reference->IsCreated();

		auto rule = placed ? Choose(references, a_reference->GetFormID(), a_reference, base) : nullptr;
		if (!rule) {
			rule = byBase(forms);
		}
		const Rules::Properties* change = rule && rule->properties.Any() ? &rule->properties : nullptr;
		auto                     dice = rule ? rule->chance.dice : Rules::Dice::kReference;
		if (!change) {
			auto other = placed ? Choose(properties, a_reference->GetFormID(), a_reference, base) : nullptr;
			if (!other) {
				other = byBase(properties);
			}
			if (other) {
				change = &other->properties;
				dice = other->chance.dice;
			}
		}

		if (rule) {
			const auto pick = static_cast<std::size_t>(Dice(rule->chance.dice, a_reference, base)(kPick) * static_cast<float>(rule->to.size()));
			const auto to = Roll(rule->to[std::min(pick, rule->to.size() - 1)], a_reference);
			if (to && to != base) {
				a_reference->SetObjectReference(to);
				if (a_reference->extraList && a_reference->extraList->HasType(RE::EXTRA_DATA_TYPE::kLevelItem)) {
					Keep(a_reference, true);
				}
				if (const auto count = ++swapped; count <= 200) {
					REX::INFO("swap {}: {:08X} from {:08X} to {:08X}", count, a_reference->GetFormID(), base->GetFormID(), to->GetFormID());
				}
			}
		}
		if (change) {
			Adjust(a_reference, *change, Dice(dice, a_reference, base));
			if (const auto count = ++adjusted; count <= 200) {
				REX::INFO("moved, turned, resized or flagged {}: {:08X}", count, a_reference->GetFormID());
			}
		}
	}

	template <class T>
	void Replace(std::size_t a_slot, auto& a_original, auto a_hook)
	{
		REL::Relocation<std::uintptr_t> table{ T::VTABLE[0] };
		a_original = reinterpret_cast<const std::uintptr_t*>(table.address())[a_slot];
		table.write_vfunc(a_slot, a_hook);
	}

	template <class T>
	struct Hooks
	{
		static void InitItem(T* a_this)
		{
			Swap(a_this);
			originalInitItem(a_this);
		}

		static void SetObjectReference(T* a_this, RE::TESBoundObject* a_object)
		{
			if (!IsKept(a_this)) {
				originalSetObjectReference(a_this, a_object);
			}
		}

		static void Install()
		{
			Replace<T>(0x16, originalInitItem, InitItem);
			Replace<T>(0xAA, originalSetObjectReference, SetObjectReference);
		}

		static inline REL::Relocation<void(T*)>                      originalInitItem;
		static inline REL::Relocation<void(T*, RE::TESBoundObject*)> originalSetObjectReference;
	};

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		// The main loop doesn't run yet, and no object is set up.
		if (a_message->type == F4SE::MessagingInterface::kPostLoad) {
			if (REX::W32::GetModuleHandleW(L"po3_BaseObjectSwapperF4.dll")) {
				REX::WARN("off: Base Object Swapper itself is loaded, and both would swap the same objects");
				return;
			}
			Hooks<RE::TESObjectREFR>::Install();
			Hooks<RE::Hazard>::Install();
			Hooks<RE::ArrowProjectile>::Install();
			Hooks<RE::GrenadeProjectile>::Install();
			REX::INFO("on");
		}
	}
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "ObjectSwapper";
	a_info->version = 1;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se);
	return F4SE::GetMessagingInterface()->RegisterListener(OnMessage);
}
