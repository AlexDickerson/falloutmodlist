#include <Startup.h>

#include <algorithm>
#include <array>
#include <charconv>
#include <cmath>
#include <cstring>
#include <limits>
#include <numbers>
#include <string_view>
#include <unordered_map>
#include <utility>
#include <vector>

namespace
{
	constexpr const char* COPY_NAME = "IronManWornPreview";

	struct Settings
	{
		float enabled{ 1.0f };
		float yaw{ 180.0f };
		float top{ 0.07f };
		float bottom{ 0.48f };
	};

	float ReadSetting(const char* a_name, float a_default, float a_min, float a_max)
	{
		std::array<char, 32> text{};
		REX::W32::GetPrivateProfileStringA("Preview", a_name, "", text.data(), static_cast<std::uint32_t>(text.size()), ".\\Data\\F4SE\\Plugins\\WornPreview.ini");
		const auto end = text.data() + std::strlen(text.data());
		if (end == text.data()) {
			return a_default;
		}
		float      value = 0.0f;
		const auto result = std::from_chars(text.data(), end, value);
		if (result.ec != std::errc{} || result.ptr != end || !(value >= a_min && value <= a_max)) {
			REX::WARN("{} must be a number from {} to {}, so it is {}", a_name, a_min, a_max, a_default);
			return a_default;
		}
		return value;
	}

	Settings ReadSettings()
	{
		const Settings defaults;
		Settings       settings{
			.enabled = ReadSetting("bEnabled", defaults.enabled, 0.0f, 1.0f),
			.yaw = ReadSetting("fYaw", defaults.yaw, -360.0f, 360.0f),
			.top = ReadSetting("fTop", defaults.top, 0.0f, 1.0f),
			.bottom = ReadSetting("fBottom", defaults.bottom, 0.0f, 1.0f)
		};
		if (settings.bottom - settings.top < 0.05f) {
			REX::WARN("fBottom must be at least 0.05 more than fTop, so they are {} and {}", defaults.top, defaults.bottom);
			settings.top = defaults.top;
			settings.bottom = defaults.bottom;
		}
		return settings;
	}

	bool IsType(const RE::NiObject& a_object, std::string_view a_type)
	{
		const auto* type = a_object.GetRTTI();
		return type && type->GetName() && a_type == type->GetName();
	}

	// Calls a_visit for the object and everything below it.
	template <class F>
	void Walk(RE::NiAVObject* a_object, const F& a_visit)
	{
		if (!a_object) {
			return;
		}
		a_visit(*a_object);
		if (auto* node = a_object->IsNode()) {
			for (std::uint16_t i = 0; i < node->children.size(); ++i) {
				Walk(node->children[i].get(), a_visit);
			}
		}
	}

	// Takes parts off the body that a copy must not have, and puts them back when it goes out of scope.
	class Stripped
	{
	public:
		explicit Stripped(RE::NiAVObject* a_root)
		{
			Walk(a_root, [&](RE::NiAVObject& a_object) {
				// The pointers move without touching reference counts, so nothing is released in between.
				Take(a_object.collisionObject);
				Take(a_object.controllers);
				Take(a_object.extra);
				if (IsType(a_object, "BSFaceGenNiNode")) {
					Take(static_cast<RE::BSFaceGenNiNode&>(a_object).faceGenAnimationData);
				}
			});
		}

		~Stripped()
		{
			for (const auto& [place, value] : taken) {
				*place = value;
			}
		}

		Stripped(const Stripped&) = delete;
		Stripped& operator=(const Stripped&) = delete;

		[[nodiscard]] std::size_t Count() const { return taken.size(); }

	private:
		template <class T>
		void Take(T& a_pointer)
		{
			static_assert(sizeof(T) == sizeof(void*));
			auto* const place = reinterpret_cast<void**>(std::addressof(a_pointer));
			if (*place) {
				taken.emplace_back(place, std::exchange(*place, nullptr));
			}
		}

		std::vector<std::pair<void**, void*>> taken;
	};

	struct Pair
	{
		RE::NiAVObject* from;
		RE::NiAVObject* to;
	};

	// Lists what was copied to what. False if the copy has another shape than the original.
	bool Match(RE::NiAVObject* a_from, RE::NiAVObject* a_to, std::vector<Pair>& a_pairs)
	{
		if (!a_from || !a_to) {
			return !a_from && !a_to;
		}
		a_pairs.push_back({ a_from, a_to });
		auto* const from = a_from->IsNode();
		auto* const to = a_to->IsNode();
		if (!from || !to) {
			return !from && !to;
		}
		for (std::uint16_t i = 0; i < from->children.size(); ++i) {
			auto* const child = from->children[i].get();
			if (!child) {
				continue;
			}
			if (i >= to->children.size() || !Match(child, to->children[i].get(), a_pairs)) {
				return false;
			}
		}
		return true;
	}

	// Points every skinned mesh of the copy at the copy's skeleton. False if one still depends on the player's.
	bool CheckSkins(const std::vector<Pair>& a_pairs)
	{
		std::unordered_map<const RE::NiAVObject*, RE::NiAVObject*>                    copies;
		std::vector<std::pair<const RE::BSFlattenedBoneTree*, RE::BSFlattenedBoneTree*>> trees;
		for (const auto& [from, to] : a_pairs) {
			copies.emplace(from, to);
			if (IsType(*from, "BSFlattenedBoneTree") && IsType(*to, "BSFlattenedBoneTree")) {
				trees.emplace_back(static_cast<const RE::BSFlattenedBoneTree*>(from), static_cast<RE::BSFlattenedBoneTree*>(to));
			}
		}

		// Where the copy keeps the transform that a_transform is in the original.
		const auto copyOf = [&](const RE::NiTransform* a_transform) -> RE::NiTransform* {
			for (const auto& [from, to] : trees) {
				if (!from->bone || !to->bone || from->boneCount != to->boneCount) {
					continue;
				}
				for (std::int32_t i = 0; i < from->boneCount; ++i) {
					const auto& bone = from->bone[i];
					if (a_transform == &bone.world || (bone.node && a_transform == &bone.node->world)) {
						auto& copy = to->bone[i];
						return copy.node ? &copy.node->world : &copy.world;
					}
				}
			}
			return nullptr;
		};

		std::size_t skins = 0, shared = 0, repaired = 0, lost = 0;
		for (const auto& [from, to] : a_pairs) {
			auto* const fromMesh = from->IsGeometry();
			auto* const toMesh = to->IsGeometry();
			if (!fromMesh || !toMesh || !fromMesh->skinInstance) {
				continue;
			}
			++skins;
			const auto& source = *fromMesh->skinInstance;
			auto* const skin = toMesh->skinInstance.get();
			if (!skin || skin == &source || skin->rawBones.size() != source.rawBones.size() || skin->bones.size() != source.bones.size()) {
				++shared;
				REX::WARN("{} has no skin of its own in the copy", from->name.c_str());
				continue;
			}
			for (std::uint32_t i = 0; i < source.rawBones.size(); ++i) {
				const auto* const old = source.rawBones[i];
				if (!old || (skin->rawBones[i] && skin->rawBones[i] != old)) {
					continue;
				}
				const auto node = i < source.bones.size() && source.bones[i] ? copies.find(source.bones[i]) : copies.end();
				if (node != copies.end()) {
					skin->bones[i] = node->second;
					skin->rawBones[i] = &node->second->world;
					++repaired;
				} else if (auto* const transform = copyOf(old)) {
					skin->rawBones[i] = transform;
					++repaired;
				} else {
					++lost;
				}
			}
		}
		REX::INFO("{} skinned meshes, {} bone trees; {} without their own skin, {} bones re-pointed, {} bones not found", skins, trees.size(), shared, repaired, lost);
		return skins > 0 && shared == 0 && lost == 0;
	}

	constexpr std::size_t SLOTS = 32;

	// One piece the body wears: an armor, with the paint and color of the exact item.
	struct Worn
	{
		RE::TESObjectARMO*    armor{ nullptr };
		RE::TBO_InstanceData* instance{ nullptr };
	};

	struct Slot
	{
		Worn                      worn;
		RE::TESObjectARMA*        addon{ nullptr };
		RE::BGSModelMaterialSwap* model{ nullptr };
	};
	using Slots = std::array<Slot, SLOTS>;

	bool Fills(const RE::BGSBipedObjectForm& a_form, std::size_t a_slot)
	{
		return (a_form.bipedModelData.bipedObjectSlots >> a_slot) & 1;
	}

	RE::BGSModelMaterialSwap* ModelOf(RE::TESObjectARMA& a_addon, std::size_t a_sex)
	{
		auto& own = a_addon.bipedModel[a_sex];
		return own.model.empty() ? std::addressof(a_addon.bipedModel[0]) : std::addressof(own);
	}

	bool FitsRace(const RE::TESObjectARMA& a_addon, const RE::TESRace* a_race)
	{
		for (auto* race = a_race; race; race = race->armorParentRace) {
			if (a_addon.formRace == race || std::ranges::find(a_addon.additionalRaces, race) != a_addon.additionalRaces.end()) {
				return true;
			}
		}
		return false;
	}

	// Which body parts of the armor the game shows: those with index 0, and those with the item's own index
	// or, if there are none, the highest one below it.
	std::vector<RE::TESObjectARMA*> AddonsOf(const Worn& a_worn, const RE::TESRace* a_race)
	{
		const auto&   data = a_worn.instance ? *static_cast<const RE::TESObjectARMO::InstanceData*>(a_worn.instance) : a_worn.armor->armorData;
		std::uint16_t index = 0;
		for (const auto& [own, addon] : a_worn.armor->modelArray) {
			if (addon && FitsRace(*addon, a_race) && own <= data.index) {
				index = std::max(index, own);
			}
		}
		std::vector<RE::TESObjectARMA*> addons;
		for (const auto& [own, addon] : a_worn.armor->modelArray) {
			if (addon && FitsRace(*addon, a_race) && (own == 0 || own == index)) {
				addons.push_back(addon);
			}
		}
		return addons;
	}

	// Puts a piece on, the way the game does: it pushes out what shares a slot, then takes its slots by priority.
	void PutOn(Slots& a_slots, const Worn& a_worn, const RE::TESRace* a_race, std::size_t a_sex)
	{
		for (std::size_t i = 0; i < SLOTS; ++i) {
			const auto* const addon = a_slots[i].addon;
			if (addon && a_slots[i].worn.armor != a_worn.armor && Fills(*a_worn.armor, i)) {
				for (auto& slot : a_slots) {
					if (slot.addon == addon) {
						slot = {};
					}
				}
			}
		}
		const auto priority = [&](const RE::TESObjectARMA& a_addon) { return static_cast<std::uint8_t>(a_addon.data.priorities[a_sex]); };
		for (auto* const addon : AddonsOf(a_worn, a_race)) {
			for (std::size_t i = 0; i < SLOTS; ++i) {
				auto& slot = a_slots[i];
				if (Fills(*addon, i) && (!slot.addon || priority(*slot.addon) <= priority(*addon))) {
					slot = { a_worn, addon, ModelOf(*addon, a_sex) };
				}
			}
		}
	}

	using FindBone = bool(RE::NiAVObject*, const RE::BSFixedString*, RE::BSFlattenedBoneRef*);
	using SwapMaterials = void(RE::NiAVObject*, RE::BGSModelMaterialSwap*, RE::BGSMaterialSwap*, RE::TBO_InstanceData*, void*);
	using ShowSegments = void(RE::BipedAnim*, RE::BSTriShape*, std::int32_t, bool);
	using FindSubsegment = std::uint32_t(RE::BSGeometrySegmentData*, std::uint32_t, std::uint32_t);

	// Makes a skinned mesh follow the bones of a_body instead of the ones in its own file.
	void Bind(RE::BSSkin::Instance& a_skin, RE::NiNode& a_body)
	{
		static const REL::Relocation<FindBone*> findBone{ REL::ID(1134414) };

		for (std::uint32_t i = 0; i < a_skin.bones.size() && i < a_skin.rawBones.size(); ++i) {
			const RE::NiPointer<RE::NiAVObject> own(a_skin.bones[i]);
			if (!own) {
				continue;
			}
			RE::BSFlattenedBoneRef found;
			if (!findBone(std::addressof(a_body), std::addressof(own->name), std::addressof(found))) {
				// A bone that only this model has comes along with it.
				if (own->parent) {
					own->parent->DetachChild(own.get());
				}
				a_body.AttachChild(own.get(), true);
			} else if (found.boneIndex < 0) {
				a_skin.bones[i] = found.root.get();
				a_skin.rawBones[i] = std::addressof(found.root->world);
			} else {
				auto& bone = static_cast<RE::BSFlattenedBoneTree*>(found.root.get())->bone[found.boneIndex];
				a_skin.bones[i] = nullptr;
				a_skin.rawBones[i] = bone.node ? std::addressof(bone.node->world) : std::addressof(bone.world);
			}
		}
		a_skin.rootNode = std::addressof(a_body);
	}

	// Loads the model of one body part and puts its meshes on the body. Returns how many.
	std::size_t Attach(RE::NiNode& a_body, RE::BipedAnim& a_biped, const Slot& a_slot, std::int32_t a_index, RE::TESNPC& a_npc)
	{
		static const REL::Relocation<SwapMaterials*> swapMaterials{ REL::ID(283363) };
		static const REL::Relocation<ShowSegments*>  showSegments{ REL::ID(580514) };

		const auto* const                  path = a_slot.model->GetModel();
		RE::BSModelDB::DBTraits::ArgsType args{};
		args.lodFadeMult = RE::ENUM_LOD_MULT::kActors;
		args.loadLevel = 3;
		args.faceGenModel = (a_slot.model->flags & 1) != 0;
		args.performProcess = 1;
		args.loadTextures = 1;

		RE::NiPointer<RE::NiNode> source;
		const auto                error = RE::BSModelDB::Demand(path, std::addressof(source), args);
		if (error != RE::BSResource::ErrorCode::kNone || !source) {
			REX::WARN("could not load {} (error {})", path, std::to_underlying(error));
			return 0;
		}
		const RE::NiPointer<RE::NiAVObject> part(static_cast<RE::NiAVObject*>(source->Clone()));
		if (!part) {
			REX::WARN("could not copy {}", path);
			return 0;
		}
		swapMaterials(part.get(), a_slot.model, nullptr, a_slot.worn.instance, nullptr);

		RE::NiColorA tint;
		a_npc.CalculateBodyTintColor(tint, nullptr, true);
		RE::BSFaceGenUtils::UpdateBodyTintColorsOnScene(part.get(), tint);

		std::vector<RE::NiPointer<RE::BSGeometry>> meshes;
		std::size_t                                rigid = 0;
		Walk(part.get(), [&](RE::NiAVObject& a_object) {
			a_object.collisionObject.reset();
			if (auto* const mesh = a_object.IsGeometry()) {
				if (mesh->skinInstance) {
					meshes.emplace_back(mesh);
				} else {
					++rigid;
				}
			}
		});

		for (const auto& mesh : meshes) {
			Bind(*mesh->skinInstance, a_body);
			if (mesh->parent) {
				mesh->parent->DetachChild(mesh.get());
			}
			a_body.AttachChild(mesh.get(), true);
			if (auto* const shader = static_cast<RE::BSShaderProperty*>(mesh->properties[1].get())) {
				shader->fadeNode = a_body.IsFadeNode();
			}
			// Hides the bits of the mesh that belong to slots other parts have taken.
			if (auto* const shape = mesh->IsTriShape()) {
				showSegments(std::addressof(a_biped), shape, a_index, false);
			}
		}
		REX::INFO("slot {}: {}, {} meshes, {} without a skin left out", a_index + 30, path, meshes.size(), rigid);
		return meshes.size();
	}

	// Whether something on the head hides the hair or other bits of the head in this slot.
	bool HidesHead(const Slots& a_slots, const RE::TESRace& a_race, std::size_t a_slot)
	{
		const auto* const addon = a_slots[a_slot].addon;
		return addon && std::ranges::any_of(std::array{ a_race.data.headObject, a_race.data.hairObject }, [&](auto a_object) {
			const auto slot = static_cast<std::size_t>(std::to_underlying(a_object));
			return slot < SLOTS && a_slots[slot].addon == addon;
		});
	}

	void UpdateHair(RE::NiAVObject& a_body, const Slots& a_before, const Slots& a_after, const RE::TESRace& a_race)
	{
		static const REL::Relocation<FindSubsegment*> findSubsegment{ REL::ID(453731) };

		Walk(std::addressof(a_body), [&](RE::NiAVObject& a_object) {
			if (!IsType(a_object, "BSFaceGenNiNode")) {
				return;
			}
			Walk(std::addressof(a_object), [&](RE::NiAVObject& a_part) {
				auto* const shape = a_part.IsSubIndexTriShape();
				auto* const segments = shape ? shape->segmentData : nullptr;
				if (!segments) {
					return;
				}
				for (std::size_t slot = 0; slot < SLOTS; ++slot) {
					const bool hide = HidesHead(a_after, a_race, slot);
					if (hide == HidesHead(a_before, a_race, slot)) {
						continue;
					}
					for (std::uint32_t i = 0; i < segments->GetSegmentCount(); ++i) {
						const auto found = findSubsegment(segments, i, static_cast<std::uint32_t>(slot + 30));
						if (found >= 0xFF) {
							continue;
						}
						if (hide) {
							segments->DisableSegment(i, static_cast<std::uint8_t>(found), false);
						} else {
							segments->EnableSegment(i, static_cast<std::uint8_t>(found), false);
						}
					}
				}
			});
		});
	}

	// Takes off what shares a slot with a_item and puts a_item on the copy. The player's own gear is only read.
	bool Dress(RE::NiAVObject& a_copy, const std::vector<Pair>& a_pairs, const Worn& a_item)
	{
		auto* const player = RE::PlayerCharacter::GetSingleton();
		auto* const npc = player->GetNPC();
		auto* const biped = player->biped.get();
		auto* const body = a_copy.IsNode();
		auto* const race = npc ? npc->formRace : nullptr;
		if (!race || !biped || !body) {
			REX::WARN("the player has no worn gear to read");
			return false;
		}
		const std::size_t sex = npc->GetSex() == RE::SEX::kFemale ? 1 : 0;
		if (AddonsOf(a_item, race).empty()) {
			REX::INFO("this item has no model for the player's race");
			return false;
		}

		Slots             before;
		std::vector<Worn> kept;
		auto* const       skin = npc->formSkin ? npc->formSkin : race->formSkin;
		for (std::size_t i = 0; i < SLOTS; ++i) {
			const auto& object = biped->object[i];
			auto* const armor = object.parent.object && object.parent.object->GetFormType() == RE::ENUM_FORM_ID::kARMO ? static_cast<RE::TESObjectARMO*>(object.parent.object) : nullptr;
			before[i] = { { armor, object.parent.instanceData.get() }, object.armorAddon, nullptr };
			const bool clashes = armor && (armor->bipedModelData.bipedObjectSlots & a_item.armor->bipedModelData.bipedObjectSlots);
			if (armor && armor != skin && armor != a_item.armor && !clashes && std::ranges::find(kept, armor, &Worn::armor) == kept.end()) {
				kept.push_back(before[i].worn);
			}
		}

		Slots after;
		if (skin) {
			PutOn(after, { skin, nullptr }, race, sex);
		}
		for (const auto& worn : kept) {
			PutOn(after, worn, race, sex);
		}
		PutOn(after, a_item, race, sex);

		// Take off what is no longer worn, and the item itself, which may be on in another paint.
		std::unordered_map<const RE::NiAVObject*, RE::NiAVObject*> copies;
		for (const auto& [from, to] : a_pairs) {
			copies.emplace(from, to);
		}
		std::vector<const RE::TESObjectARMA*> present;
		std::size_t                           removed = 0;
		for (std::size_t i = 0; i < SLOTS; ++i) {
			const auto& object = biped->object[i];
			const auto  copy = object.partClone ? copies.find(object.partClone.get()) : copies.end();
			if (copy == copies.end() || !object.armorAddon) {
				continue;
			}
			const bool stays = std::ranges::any_of(after, [&](const Slot& a_slot) {
				return a_slot.addon == object.armorAddon && a_slot.worn.armor != a_item.armor;
			});
			if (stays) {
				present.push_back(object.armorAddon);
			} else {
				copy->second->SetAppCulled(true);
				++removed;
			}
		}
		REX::INFO("{} other pieces stay on, {} parts come off", kept.size(), removed);

		// The game's segment code reads a biped. This one only says what is in each slot: it has no actor,
		// so that code can't reach the player, and it owns nothing, so it is never destroyed.
		alignas(RE::BipedAnim) std::array<std::byte, sizeof(RE::BipedAnim)> buffer{};
		auto* const slots = reinterpret_cast<RE::BipedAnim*>(buffer.data());
		for (std::size_t i = 0; i < SLOTS; ++i) {
			slots->object[i].parent.object = after[i].worn.armor;
			slots->object[i].armorAddon = after[i].addon;
			slots->object[i].part = after[i].model;
		}

		std::size_t                           shown = 0;
		std::vector<const RE::TESObjectARMA*> done = present;
		for (std::size_t i = 0; i < SLOTS; ++i) {
			const auto& slot = after[i];
			if (!slot.addon || std::ranges::find(done, slot.addon) != done.end()) {
				continue;
			}
			done.push_back(slot.addon);
			if (slot.model->model.empty()) {
				continue;
			}
			const auto meshes = Attach(*body, *slots, slot, static_cast<std::int32_t>(i), *npc);
			if (slot.worn.armor == a_item.armor) {
				shown += meshes;
			}
		}
		if (!shown) {
			REX::WARN("nothing of the item could be put on");
			return false;
		}
		UpdateHair(a_copy, before, after, *race);
		return true;
	}

	RE::NiPointer<RE::NiAVObject> CopyPlayer(const Worn& a_item)
	{
		auto* const player = RE::PlayerCharacter::GetSingleton();
		auto* const body = player ? player->Get3D(false) : nullptr;
		if (!body) {
			REX::WARN("the player has no third-person body");
			return nullptr;
		}

		REX::INFO("copying {} ({})", body->name.c_str(), body->GetRTTI() ? body->GetRTTI()->GetName() : "?");
		RE::NiPointer<RE::NiAVObject> copy;
		{
			const Stripped stripped(body);
			REX::INFO("took {} parts off", stripped.Count());
			auto* const object = body->Clone();
			copy.reset(static_cast<RE::NiAVObject*>(object));
		}
		if (!copy) {
			REX::ERROR("the game made no copy");
			return nullptr;
		}
		REX::INFO("copied");

		std::vector<Pair> pairs;
		if (!Match(body, copy.get(), pairs)) {
			REX::ERROR("the copy differs from the body after {} parts", pairs.size());
			return nullptr;
		}
		if (!CheckSkins(pairs)) {
			REX::ERROR("the copy still depends on the player's skeleton");
			return nullptr;
		}

		// A mesh takes its fading from the node its shader names. In first person the player's own may be faded out.
		auto* const fade = copy->IsFadeNode();
		std::size_t hidden = 0;
		for (const auto& [from, to] : pairs) {
			hidden += to->GetAppCulled();
			auto* const mesh = to->IsGeometry();
			auto* const shader = mesh ? static_cast<RE::BSShaderProperty*>(mesh->properties[1].get()) : nullptr;
			if (shader && fade && shader->fadeNode && static_cast<RE::NiAVObject*>(shader->fadeNode) == body) {
				shader->fadeNode = fade;
			}
		}
		copy->SetAppCulled(false);
		copy->fadeAmount = 1.0f;
		copy->name = COPY_NAME;
		REX::INFO("{} parts, {} of them hidden", pairs.size(), hidden);
		if (!Dress(*copy, pairs, a_item)) {
			return nullptr;
		}
		return copy;
	}

	// A little more than a person with a hat, from the ground up.
	constexpr float BODY_HEIGHT = 128.0f;

	// The offset that puts the body between the two heights on the screen that the settings name.
	// The game takes the offset's length as the distance, goes that far along the line through its own point on the
	// screen, and then adds the offset's sideways and upward parts, but not its forward part.
	RE::NiPoint3 Offset(const RE::Inventory3DManager& a_manager, const Settings& a_settings)
	{
		// Right for the usual field of view.
		const RE::NiPoint3 fallback{ 0.0f, 330.0f, -BODY_HEIGHT / 2.0f };

		auto* const renderer = RE::Interface3D::Renderer::GetByName(a_manager.str3DRendererName);
		auto* const camera = renderer ? (renderer->useLongRangeCamera ? renderer->nativeAspectLongRange : renderer->nativeAspect).get() : nullptr;
		if (!camera || !a_manager.modelPositionInScreenCoords || a_manager.useBoundForScale || a_manager.modelPosition.z != 1.0f) {
			REX::WARN("the menu places models in another way, so the body has the usual size");
			return fallback;
		}

		const auto& view = camera->viewFrustum;
		const auto  height = view.top - view.bottom;
		const auto  rayThrough = [&](float a_x, float a_y) {
			RE::NiPoint3 origin;
			RE::NiPoint3 ray;
			camera->ViewPointToRay(std::lerp(view.left, view.right, a_x), view.top - a_y * height, &origin, &ray);
			return ray;
		};
		const auto body = rayThrough(a_manager.modelPosition.x, (a_settings.top + a_settings.bottom) / 2.0f);
		const auto model = rayThrough(a_manager.modelPosition.x, a_manager.modelPosition.y);
		if (!(height > 0.0f && body.y > 0.5f && model.y > 0.5f)) {
			REX::WARN("the preview camera is not as expected, so the body has the usual size");
			return fallback;
		}

		const auto forward = BODY_HEIGHT / ((a_settings.bottom - a_settings.top) * height);
		const auto distance = forward / model.y;
		const auto x = forward * body.x / body.y - distance * model.x;
		const auto z = forward * body.z / body.y - BODY_HEIGHT / 2.0f - distance * model.z;
		const auto rest = distance * distance - x * x - z * z;
		REX::INFO("view height {:.3f}, the game's point at {:.2f} {:.2f}, distance {:.1f}, offset {:.1f} {:.1f}",
			height, a_manager.modelPosition.x, a_manager.modelPosition.y, distance, x, z);
		return rest > 0.0f ? RE::NiPoint3{ x, std::sqrt(rest), z } : fallback;
	}

	// The menu remembers the distance of a model it still has. This makes it read the offset again, so that changed
	// settings count at once.
	void ForgetDistance(RE::Inventory3DManager& a_manager, const RE::NiAVObject* a_model)
	{
		constexpr std::size_t ENTRY_SIZE = 0xA0;
		constexpr std::size_t MODEL = 0x10;
		constexpr std::size_t DISTANCE = 0x28;

		auto* const base = reinterpret_cast<std::byte*>(std::addressof(a_manager));
		auto* const entries = *reinterpret_cast<std::byte**>(base + 0x30);
		const auto  count = *reinterpret_cast<const std::uint32_t*>(base + 0x40);
		for (std::uint32_t i = 0; entries && i < count; ++i) {
			auto* const entry = entries + i * ENTRY_SIZE;
			if (*reinterpret_cast<RE::NiAVObject**>(entry + MODEL) == a_model) {
				*reinterpret_cast<float*>(entry + DISTANCE) = std::numeric_limits<float>::max();
			}
		}
	}

	// Stands in for the item's own preview transform, which is made for the item's own model.
	class OwnTransform
	{
	public:
		OwnTransform(RE::TESBoundObject& a_item, const Settings& a_settings, const RE::NiPoint3& a_offset) :
			item(a_item)
		{
			auto* const form = reinterpret_cast<RE::BGSTransform*>(buffer.data());
			form->data.position = a_offset;
			form->data.rotation = { 0.0f, 0.0f, a_settings.yaw * std::numbers::pi_v<float> / 180.0f };
			form->data.scale = 1.0f;
			form->data.minZoom = -1.0f;
			form->data.maxZoom = 1.0f;
			original = std::exchange(item.previewTransform.transform, form);
		}

		~OwnTransform() { item.previewTransform.transform = original; }

		OwnTransform(const OwnTransform&) = delete;
		OwnTransform& operator=(const OwnTransform&) = delete;

	private:
		// The game only reads the numbers of the form while it places the model, so it needs no real form.
		alignas(RE::BGSTransform) std::array<std::byte, sizeof(RE::BGSTransform)> buffer{};
		RE::TESBoundObject& item;
		RE::BGSTransform*   original;
	};

	bool InContainerMenu(const RE::Inventory3DManager* a_manager)
	{
		const auto* ui = RE::UI::GetSingleton();
		const auto  menu = ui ? ui->GetMenu<RE::ContainerMenu>() : nullptr;
		return menu && std::addressof(menu->inv3DModelManager) == a_manager;
	}

	// The function that places, lights and shows a loaded preview model. It releases a_model itself.
	using ShowModel = void(RE::Inventory3DManager*, RE::TESForm*, RE::TESBoundObject*, RE::NiPointer<RE::NiAVObject>*, std::uint64_t);
	ShowModel* showModel{ nullptr };

	void Show(RE::Inventory3DManager* a_manager, RE::TESForm* a_form, RE::TESBoundObject* a_item, RE::NiPointer<RE::NiAVObject>* a_model, std::uint64_t a_hash)
	{
		if (!a_item || a_item->GetFormType() != RE::ENUM_FORM_ID::kARMO || !*a_model || !InContainerMenu(a_manager) || RE::PowerArmor::PlayerInPowerArmor()) {
			return showModel(a_manager, a_form, a_item, a_model, a_hash);
		}
		const auto settings = ReadSettings();

		// The menu keeps the last few models, so this may be a copy from before.
		bool copied = (*a_model)->name == std::string_view(COPY_NAME);
		if (!copied && settings.enabled != 0.0f) {
			// The menu keeps the selected item, with its paint and color, on a reference of its own.
			auto* const reference = a_manager->tempRef;
			const bool  same = reference && reference->GetObjectReference() == a_item && reference->extraList;
			const Worn  item{ static_cast<RE::TESObjectARMO*>(a_item), same ? reference->extraList->GetInstanceData() : nullptr };
			REX::INFO("selected {:08X}{}", a_item->GetFormID(), item.instance ? "" : ", without its own paint or color");
			if (auto copy = CopyPlayer(item)) {
				*a_model = std::move(copy);
				copied = true;
			}
		}
		if (!copied) {
			return showModel(a_manager, a_form, a_item, a_model, a_hash);
		}

		ForgetDistance(*a_manager, a_model->get());
		const OwnTransform transform(*a_item, settings, Offset(*a_manager, settings));
		showModel(a_manager, a_form, a_item, a_model, a_hash);
		REX::INFO("shown");
	}

	// The two calls to it: for a model that just loaded, and for one the menu still had.
	bool Install()
	{
		const auto           target = REL::ID(1006347).address();
		const std::array     calls{ REL::ID(309422).address() + 0x230, REL::ID(75489).address() + 0x5A0 };
		const auto           expected = [&](std::uintptr_t a_call) {
            std::int32_t distance = 0;
            std::memcpy(&distance, reinterpret_cast<const void*>(a_call + 1), sizeof(distance));
            return *reinterpret_cast<const std::uint8_t*>(a_call) == 0xE8 && a_call + 5 + distance == target;
		};
		if (!std::ranges::all_of(calls, expected)) {
			REX::ERROR("the preview code is not as expected; another plugin may have changed it");
			return false;
		}
		showModel = reinterpret_cast<ShowModel*>(target);
		for (const auto call : calls) {
			REL::GetTrampoline().write_call<5>(call, Show);
		}
		return true;
	}
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "WornPreview";
	a_info->version = 2;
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
	return true;
}
