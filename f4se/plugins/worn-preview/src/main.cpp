#include <Startup.h>
#include <SuitParts.h>

#include <algorithm>
#include <array>
#include <charconv>
#include <cmath>
#include <cstring>
#include <format>
#include <limits>
#include <memory>
#include <numbers>
#include <span>
#include <string>
#include <string_view>
#include <unordered_map>
#include <unordered_set>
#include <utility>
#include <vector>

extern "C" __declspec(dllimport) short __stdcall GetAsyncKeyState(int a_key);

namespace
{
	// A copy's name starts with this. At the bench, what part of the body has to fit follows, for Field Inventory
	// (GameGun.cpp), which gives the copy its place there: "IronManWornPreview 0 128", from the ground up.
	constexpr const char* COPY_NAME = "IronManWornPreview";

	// The node of the copy that has the face, the hair and the beard.
	constexpr const char* FACE_NAME = "IronManWornPreviewFace";

	bool IsCopy(const RE::NiAVObject& a_model) { return std::string_view{ a_model.name.c_str() }.starts_with(COPY_NAME); }

	struct Settings
	{
		float enabled{ 1.0f };
		float yaw{ 180.0f };
		float top{ 0.07f };
		float bottom{ 0.48f };
		float autoRotate{ 0.0f };
		float ownPose{ 0.0f };
		float turnSpeed{ 2.0f };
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
			.bottom = ReadSetting("fBottom", defaults.bottom, 0.0f, 1.0f),
			.autoRotate = ReadSetting("bAutoRotate", defaults.autoRotate, 0.0f, 1.0f),
			.ownPose = ReadSetting("bOwnPose", defaults.ownPose, 0.0f, 1.0f),
			.turnSpeed = ReadSetting("fTurnSpeed", defaults.turnSpeed, -20.0f, 20.0f)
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
			// size() counts the filled places, and the ones before the last may be empty.
			for (std::uint16_t i = 0; i < node->children.end_index(); ++i) {
				Walk(node->children[i].get(), a_visit);
			}
		}
	}

	using FindBone = bool(RE::NiAVObject*, const RE::BSFixedString*, RE::BSFlattenedBoneRef*);

	// The bones of a body or skeleton: its nodes, and the ones that only exist as an entry in a bone tree.
	// a_visit gets the name and the place of the transform relative to the parent.
	template <class F>
	void WalkBones(RE::NiAVObject* a_root, const F& a_visit)
	{
		Walk(a_root, [&](RE::NiAVObject& a_object) {
			if (!a_object.IsNode() || std::addressof(a_object) == a_root) {
				return;
			}
			a_visit(a_object.name, a_object.local);
			if (IsType(a_object, "BSFlattenedBoneTree")) {
				auto& tree = static_cast<RE::BSFlattenedBoneTree&>(a_object);
				for (std::int32_t i = 0; tree.bone && i < tree.boneCount; ++i) {
					if (!tree.bone[i].node) {
						a_visit(tree.bone[i].name, tree.bone[i].local);
					}
				}
			}
		});
	}

	void UpdateAll(RE::NiAVObject& a_object)
	{
		RE::NiUpdateData update;
		a_object.Update(update);
	}

	// The turn that takes one direction to another. Both have length 1 and aren't opposite.
	RE::NiMatrix3 TurnBetween(const RE::NiPoint3& a_from, const RE::NiPoint3& a_to)
	{
		const auto axis = a_from.Cross(a_to);
		const auto cosine = a_from.Dot(a_to);
		const auto turned = [&](const RE::NiPoint3& a_point) {
			const auto side = axis.Cross(a_point);
			return RE::NiPoint4(a_point + side + axis.Cross(side) / (1.0f + cosine));
		};
		return { turned({ 1.0f, 0.0f, 0.0f }), turned({ 0.0f, 1.0f, 0.0f }), turned({ 0.0f, 0.0f, 1.0f }) };
	}

	// The skeleton stands with its arms held out. This lets one of them hang down, a little away from the body.
	bool LowerArm(RE::NiAVObject& a_copy, const char* a_upper, const char* a_lower)
	{
		static const REL::Relocation<FindBone*> findBone{ REL::ID(1134414) };

		const RE::BSFixedString upperName(a_upper);
		const RE::BSFixedString lowerName(a_lower);
		RE::BSFlattenedBoneRef  upper;
		RE::BSFlattenedBoneRef  lower;
		if (!findBone(std::addressof(a_copy), std::addressof(upperName), std::addressof(upper)) || !upper.root ||
			!findBone(std::addressof(a_copy), std::addressof(lowerName), std::addressof(lower)) || !lower.root) {
			return false;
		}
		auto world = upper.GetWorldTransform();
		auto direction = lower.GetWorldTransform().translate - world.translate;
		if (direction.Unitize() < 1.0f || direction.z > 0.9f) {
			return false;
		}
		const RE::NiPoint3 down{ direction.x < 0.0f ? -0.375f : 0.375f, 0.0f, -0.927f };
		world.rotate = TurnBetween(direction, down) * world.rotate;

		RE::NiAVObject* node = upper.root.get();
		if (upper.boneIndex >= 0) {
			auto& tree = static_cast<RE::BSFlattenedBoneTree&>(*upper.root);
			auto& bone = tree.bone[upper.boneIndex];
			if (!bone.node) {
				const RE::NiTransform* parent = std::addressof(tree.world);
				if (bone.parent >= 0) {
					const auto& above = tree.bone[bone.parent];
					parent = above.node ? std::addressof(above.node->world) : std::addressof(above.world);
				}
				bone.local = parent->Invert() * world;
				return true;
			}
			node = bone.node.get();
		}
		if (!node->parent) {
			return false;
		}
		node->local = node->parent->world.Invert() * world;
		return true;
	}

	// The skeleton as it is in its file, which nothing animates, and the file's path.
	std::pair<RE::NiPointer<RE::NiNode>, const char*> LoadSkeleton(RE::TESRace& a_race, std::size_t a_sex)
	{
		const char* path = a_race.skeletonModel[a_sex].GetModel();
		if (!path || !*path) {
			path = a_race.skeletonModel[0].GetModel();
		}
		RE::BSModelDB::DBTraits::ArgsType args{};
		args.lodFadeMult = RE::ENUM_LOD_MULT::kActors;
		args.loadLevel = 3;
		args.performProcess = 1;
		RE::NiPointer<RE::NiNode> skeleton;
		const auto                error = path && *path ? RE::BSModelDB::Demand(path, std::addressof(skeleton), args) : RE::BSResource::ErrorCode::kNotExist;
		if (error != RE::BSResource::ErrorCode::kNone || !skeleton) {
			REX::WARN("could not load the skeleton {} (error {})", path ? path : "", std::to_underlying(error));
			return { nullptr, path };
		}
		return { std::move(skeleton), path };
	}

	// Gives the copy the pose the skeleton has in its own file, with the arms lowered, whatever the player is doing.
	void StandStill(RE::NiAVObject& a_copy, RE::TESRace& a_race, std::size_t a_sex)
	{
		static const REL::Relocation<FindBone*> findBone{ REL::ID(1134414) };

		const auto [skeleton, path] = LoadSkeleton(a_race, a_sex);
		if (!skeleton) {
			return;
		}
		std::unordered_map<std::string, RE::NiTransform> rest;
		WalkBones(skeleton.get(), [&](const RE::BSFixedString& a_name, const RE::NiTransform& a_local) {
			if (!a_name.empty()) {
				rest.emplace(a_name.c_str(), a_local);
			}
		});

		std::vector<std::pair<RE::NiTransform*, RE::NiTransform>> before;
		std::size_t                                               others = 0;
		WalkBones(std::addressof(a_copy), [&](const RE::BSFixedString& a_name, RE::NiTransform& a_local) {
			const auto found = a_name.empty() ? rest.end() : rest.find(a_name.c_str());
			if (found == rest.end()) {
				++others;
				return;
			}
			before.emplace_back(std::addressof(a_local), a_local);
			a_local = found->second;
		});
		UpdateAll(a_copy);

		const RE::BSFixedString headName("HEAD");
		RE::BSFlattenedBoneRef  head;
		const bool              found = findBone(std::addressof(a_copy), std::addressof(headName), std::addressof(head)) && head.root;
		const auto              height = found ? head.GetWorldTransform().translate.z : 0.0f;
		if (height < 80.0f || height > 160.0f) {
			REX::WARN("{} of {} bones have a pose in {}, which puts the head at {:.0f}, so the copy keeps the pose it has", before.size(), before.size() + others, path, height);
			for (const auto& [place, value] : before) {
				*place = value;
			}
			UpdateAll(a_copy);
			return;
		}
		const bool left = LowerArm(a_copy, "LArm_UpperArm", "LArm_ForeArm1");
		const bool right = LowerArm(a_copy, "RArm_UpperArm", "RArm_ForeArm1");
		UpdateAll(a_copy);
		REX::INFO("{} of {} bones take the pose of {}, head at {:.0f}, arms lowered: {} {}", before.size(), before.size() + others, path, height, left, right);
	}

	// Gives the copy the pose of the player's own bones. Reads them from the skeleton's bone tree, whose list of bones
	// stays the same, and not from the nodes' children: the game may be hanging a prop on a hand at this moment.
	void TakePose(RE::NiAVObject& a_copy, RE::NiAVObject& a_body)
	{
		std::unordered_map<std::string, RE::NiTransform> pose;
		auto* const                                      body = a_body.IsNode();
		for (std::uint16_t i = 0; body && i < body->children.end_index(); ++i) {
			auto* const child = body->children[i].get();
			if (!child || !IsType(*child, "BSFlattenedBoneTree")) {
				continue;
			}
			const auto& tree = static_cast<const RE::BSFlattenedBoneTree&>(*child);
			for (std::int32_t j = 0; tree.bone && j < tree.boneCount; ++j) {
				const auto& bone = tree.bone[j];
				if (!bone.name.empty()) {
					pose.emplace(bone.name.c_str(), bone.node ? bone.node->local : bone.local);
				}
			}
		}
		WalkBones(std::addressof(a_copy), [&](const RE::BSFixedString& a_name, RE::NiTransform& a_local) {
			if (const auto found = a_name.empty() ? pose.end() : pose.find(a_name.c_str()); found != pose.end()) {
				a_local = found->second;
			}
		});
		UpdateAll(a_copy);
	}

	// The container preview draws with the game's older, forward lighting. Its shader groups the meshes by a number
	// made from their flags, and leaves a whole group out when it has no shader of that number.
	class ForwardShaders
	{
	public:
		using Flag = RE::BSShaderProperty::EShaderPropertyFlag;

		// The number the game works out (Address Library 2989). Later kinds replace earlier ones.
		static std::uint32_t TechniqueOf(const RE::BSShaderProperty& a_shader)
		{
			constexpr auto bit = [](unsigned a_index) { return static_cast<Flag>(1ull << a_index); };
			constexpr std::array KINDS{
				std::pair{ Flag::kEnvMap, 0x01u },
				std::pair{ Flag::kGlowMap, 0x02u },
				std::pair{ Flag::kFace, 0x04u },
				std::pair{ Flag::kFaceGenRGBTint, 0x05u },
				std::pair{ Flag::kHairTint, 0x06u },
				std::pair{ Flag::kMultiTextureLandscape, 0x08u },
				std::pair{ bit(46), 0x13u },
				std::pair{ bit(33), 0x12u },
				std::pair{ bit(34), 0x0Du },
				std::pair{ bit(56), 0x0Bu },
				std::pair{ bit(61), 0x0Cu },
				std::pair{ Flag::kProjectedUV, 0x0Eu },
				std::pair{ Flag::kEyeReflect, 0x10u }
			};
			constexpr std::array OPTIONS{
				std::pair{ Flag::kVertexColors, 0x01u },
				std::pair{ Flag::kSkinned, 0x02u },
				std::pair{ Flag::kModelSpaceNormals, 0x04u },
				std::pair{ Flag::kProjectedUV, 0x08u },
				std::pair{ Flag::kAnisotropicLighting, 0x10u },
				std::pair{ Flag::kPipboyScreen, 0x20u },
				std::pair{ Flag::kMenuScreen, 0x80u }
			};

			std::uint32_t kind = 0, options = 0;
			for (const auto& [flag, number] : KINDS) {
				if (a_shader.flags.any(flag)) {
					kind = number;
				}
			}
			for (const auto& [flag, number] : OPTIONS) {
				if (a_shader.flags.any(flag)) {
					options |= number;
				}
			}
			if (a_shader.flags.any(Flag::kGrayscaleToPaletteColor) && !a_shader.flags.any(Flag::kFace, Flag::kFaceGenRGBTint)) {
				options |= 0x40;
			}
			return (kind << 8) | options;
		}

		ForwardShaders()
		{
			static const REL::Relocation<std::byte**> shader{ REL::ID(482744) };
			if (const auto* const forward = *shader) {
				vertex = Read(forward + 0x20);
				pixel = Read(forward + 0xB0);
			}
		}

		// Without any shader in the lists there is nothing to go by.
		bool Known() const { return !vertex.empty() && !pixel.empty(); }

		bool Draws(std::uint32_t a_technique) const
		{
			const auto pixelNumber = (a_technique & 0x4 ? a_technique : a_technique & ~0x2u) | 0x1;
			return vertex.contains(a_technique & 0x3F0F) && pixel.contains(pixelNumber);
		}

		std::size_t VertexCount() const { return vertex.size(); }
		std::size_t PixelCount() const { return pixel.size(); }

	private:
		using Numbers = std::unordered_set<std::uint32_t>;

		// The game's hash set of shaders: 0x0C slots, 0x28 the slots. A slot is a shader, which starts with its
		// number, and the next slot of its chain, which is null in an empty slot.
		static Numbers Read(const std::byte* a_set)
		{
			struct Slot
			{
				const std::uint32_t* shader;
				const Slot*          next;
			};

			Numbers           numbers;
			const auto        size = *reinterpret_cast<const std::uint32_t*>(a_set + 0x0C);
			const auto* const slots = *reinterpret_cast<const Slot* const*>(a_set + 0x28);
			for (std::uint32_t i = 0; slots && i < size; ++i) {
				if (slots[i].next && slots[i].shader) {
					numbers.insert(*slots[i].shader);
				}
			}
			return numbers;
		}

		Numbers vertex;
		Numbers pixel;
	};

	// A mesh's shader property that no other mesh uses, so that it can be changed. The player or the loaded model may
	// use the same one, and has to stay as it is. Nothing if the game can't copy it.
	RE::BSShaderProperty* OwnShader(RE::BSGeometry& a_mesh)
	{
		auto* const shader = static_cast<RE::BSShaderProperty*>(a_mesh.properties[1].get());
		if (!shader || shader->refCount <= 1) {
			return shader;
		}
		const RE::NiPointer<RE::BSShaderProperty> copy(static_cast<RE::BSShaderProperty*>(shader->Clone()));
		if (!copy || copy.get() == shader) {
			REX::WARN("{} has a material link that can't be copied, so it stays as it is", a_mesh.name.c_str());
			return nullptr;
		}
		copy->fadeNode = shader->fadeNode;
		a_mesh.properties[1] = copy;
		return copy.get();
	}

	// Makes the preview draw every mesh of the copy. Skin, faces, hair and glowing materials are kinds of their own
	// that never showed up in the preview, so they become plain ones, which keep their textures.
	void MakeDrawable(RE::NiAVObject& a_copy)
	{
		using Flag = RE::BSShaderProperty::EShaderPropertyFlag;

		const ForwardShaders shaders;
		REX::INFO("the preview has {} vertex and {} pixel shaders", shaders.VertexCount(), shaders.PixelCount());

		std::vector<RE::NiPointer<RE::BSGeometry>> hair;
		Walk(std::addressof(a_copy), [&](RE::NiAVObject& a_object) {
			auto* const mesh = a_object.IsGeometry();
			auto*       shader = mesh ? static_cast<RE::BSShaderProperty*>(mesh->properties[1].get()) : nullptr;
			// Effect materials have their own shader, and other rules.
			if (!shader || !shader->material || shader->material->GetType() != RE::BSShaderMaterial::Type::kLighting) {
				return;
			}
			shader = OwnShader(*mesh);
			if (!shader) {
				return;
			}

			const auto before = ForwardShaders::TechniqueOf(*shader);
			const bool drawn = shaders.Draws(before);
			if (shader->flags.any(Flag::kHairTint)) {
				hair.emplace_back(mesh);
			}
			shader->SetFlag(Flag::kTwoSided, true);
			if (shader->flags.any(Flag::kGlowMap, Flag::kFace, Flag::kFaceGenRGBTint, Flag::kHairTint)) {
				// The reflection flag goes too: the material isn't of that kind, so the shader would misread it.
				for (const auto flag : { Flag::kGlowMap, Flag::kFace, Flag::kFaceGenRGBTint, Flag::kHairTint, Flag::kEnvMap }) {
					shader->SetFlag(flag, false);
				}
			}
			if (shaders.Known()) {
				for (const auto flag : { Flag::kAnisotropicLighting, Flag::kEnvMap, Flag::kGrayscaleToPaletteColor, Flag::kVertexColors }) {
					if (shaders.Draws(ForwardShaders::TechniqueOf(*shader))) {
						break;
					}
					shader->SetFlag(flag, false);
				}
			}

			const auto after = ForwardShaders::TechniqueOf(*shader);
			REX::INFO("{}: drawing kind {:X} ({}) is now {:X} ({})", a_object.name.c_str(), before, drawn ? "has a shader" : "no shader", after, shaders.Draws(after) ? "has a shader" : "no shader");
		});

		// The game draws the kinds in the order in which it meets them. A head drawn after the hair covers it, so hair and
		// beard go to the end. The bones place them, so they need not stay below the face.
		auto* const body = a_copy.IsNode();
		for (const auto& mesh : hair) {
			if (body && mesh->parent) {
				mesh->parent->DetachChild(mesh.get());
				body->AttachChild(mesh.get(), false);
			}
		}
		REX::INFO("{} meshes of hair and beard are drawn last", hair.size());
	}

	constexpr std::size_t SLOTS = 32;

	// One piece the body wears: an armor, with the paint and color of the exact item.
	struct Worn
	{
		RE::TESObjectARMO*    armor{ nullptr };
		RE::TBO_InstanceData* instance{ nullptr };

		// The attachments that have a model of their own.
		std::vector<RE::BGSMod::Attachment::Mod*> mods{};
	};

	struct Slot
	{
		Worn                      worn;
		RE::TESObjectARMA*        addon{ nullptr };
		RE::BGSModelMaterialSwap* model{ nullptr };
	};
	using Slots = std::array<Slot, SLOTS>;

	// The parts and paints that a suit's attachments choose.
	SuitParts::Table suits;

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
	// A suit also shows the ones that its attachments choose. Each comes with its paint, if it has one.
	std::vector<std::pair<RE::TESObjectARMA*, RE::BGSMaterialSwap*>> AddonsOf(const Worn& a_worn, const RE::TESRace* a_race)
	{
		const auto&   data = a_worn.instance ? *static_cast<const RE::TESObjectARMO::InstanceData*>(a_worn.instance) : a_worn.armor->armorData;
		std::uint16_t index = 0;
		for (const auto& [own, addon] : a_worn.armor->modelArray) {
			if (addon && FitsRace(*addon, a_race) && own <= data.index) {
				index = std::max(index, own);
			}
		}
		const auto                                                       choice = suits.Read(*a_worn.armor, a_worn.instance);
		std::vector<std::pair<RE::TESObjectARMA*, RE::BGSMaterialSwap*>> addons;
		for (const auto& [own, addon] : a_worn.armor->modelArray) {
			if (!addon || !FitsRace(*addon, a_race)) {
				continue;
			}
			if (own == 0 || own == index) {
				addons.emplace_back(addon, nullptr);
			} else if (std::ranges::find(choice.parts, own) != choice.parts.end()) {
				addons.emplace_back(addon, choice.paints[SuitParts::ZoneOf(own)]);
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
		for (const auto& [addon, paint] : AddonsOf(a_worn, a_race)) {
			auto* const model = ModelOf(*addon, a_sex);
			for (std::size_t i = 0; i < SLOTS; ++i) {
				auto& slot = a_slots[i];
				if (Fills(*addon, i) && (!slot.addon || priority(*slot.addon) <= priority(*addon))) {
					slot = { a_worn, addon, paint ? suits.Painted(*model, *paint) : model };
				}
			}
		}
	}

	using SwapMaterials = void(RE::NiAVObject*, RE::BGSModelMaterialSwap*, RE::BGSMaterialSwap*, RE::TBO_InstanceData*, void*);
	using ShowSegments = void(RE::BipedAnim*, RE::BSTriShape*, std::int32_t, bool);
	using FindSubsegment = std::uint32_t(RE::BSGeometrySegmentData*, std::uint32_t, std::uint32_t);

	// Makes a skinned mesh follow the bones of a_body instead of the ones in its own file. Returns how many of its bones
	// the body doesn't have. Those are for cloth, and only the game's physics would move them. Here they stay where the
	// model has them, relative to the closest bone of the torso or head.
	// a_names has the bones' names if the skin itself no longer knows them.
	std::size_t Bind(RE::BSSkin::Instance& a_skin, RE::NiNode& a_body, const std::vector<RE::BSFixedString>& a_names = {})
	{
		static const REL::Relocation<FindBone*> findBone{ REL::ID(1134414) };

		const auto count = std::min(a_skin.bones.size(), a_skin.rawBones.size());
		const auto placeOf = [&](std::uint32_t a_index) -> const RE::NiTransform& { return a_skin.boneData->boneTransforms[a_index].transform; };

		struct Missing
		{
			std::uint32_t     index;
			RE::BSFixedString name;
		};
		std::vector<Missing>       missing;
		std::vector<std::uint32_t> torso;
		std::vector<std::uint32_t> all;
		for (std::uint32_t i = 0; i < count; ++i) {
			const auto             name = i < a_names.size() ? a_names[i] : a_skin.GetBoneName(i);
			RE::BSFlattenedBoneRef found;
			if (name.empty() || !findBone(std::addressof(a_body), std::addressof(name), std::addressof(found)) || !found.root) {
				missing.push_back({ i, name });
				continue;
			}
			if (found.boneIndex < 0) {
				a_skin.bones[i] = found.root.get();
				a_skin.rawBones[i] = std::addressof(found.root->world);
			} else {
				auto& bone = static_cast<RE::BSFlattenedBoneTree*>(found.root.get())->bone[found.boneIndex];
				a_skin.bones[i] = nullptr;
				a_skin.rawBones[i] = bone.node ? std::addressof(bone.node->world) : std::addressof(bone.world);
			}
			all.push_back(i);
			const std::string_view text(name.c_str());
			if (!text.starts_with("LLeg") && !text.starts_with("RLeg") && !text.starts_with("LArm") && !text.starts_with("RArm")) {
				torso.push_back(i);
			}
		}
		a_skin.rootNode = std::addressof(a_body);

		const auto& anchors = torso.empty() ? all : torso;
		const bool  placed = a_skin.boneData && a_skin.boneData->boneTransforms.size() >= count && !anchors.empty();
		for (const auto& [index, name] : missing) {
			auto* const node = new RE::NiNode();
			node->name = name;
			node->local = RE::NiTransform::IDENTITY;
			if (placed) {
				const auto own = placeOf(index).Invert();
				const auto anchor = std::ranges::min(anchors, {}, [&](std::uint32_t a_anchor) {
					const auto way = placeOf(a_anchor).Invert().translate - own.translate;
					return way.x * way.x + way.y * way.y + way.z * way.z;
				});
				node->local = a_body.world.Invert() * (*a_skin.rawBones[anchor] * (placeOf(anchor) * own));
			}
			node->world = a_body.world * node->local;
			a_body.AttachChild(node, true);
			a_skin.bones[index] = node;
			a_skin.rawBones[index] = std::addressof(node->world);
		}
		return missing.size();
	}

	using ScaleMap = RE::BSTHashMap<RE::BSFixedString, RE::NiPoint3>;

	// How wide the game makes each bone of a skin. It has nothing to do with the skeleton: every skin has its own list,
	// and a mesh without one is drawn as wide as its file has it, so it doesn't fit the ones around it.
	struct Widths
	{
		std::unordered_map<std::string, RE::NiPoint3> weight;   // from the player's body weight
		std::unordered_map<std::string, RE::NiPoint3> under;    // what the clothes add to all that is worn with them
		const RE::TESObjectARMA*                      clothes{ nullptr };  // the part that brings those, which doesn't get them itself
		RE::NiPoint3                                  neck{};              // from the thickness of the player's neck
	};

	std::unordered_map<std::string, RE::NiPoint3> Read(const ScaleMap& a_map)
	{
		std::unordered_map<std::string, RE::NiPoint3> read;
		for (const auto& [name, scale] : a_map) {
			read.emplace(name.c_str(), scale);
		}
		return read;
	}

	// The widths from the player's weight, worked out by the game's own code for the bones of a_body.
	Widths WidthsOf(RE::PlayerCharacter& a_player, RE::TESNPC& a_npc, RE::NiNode& a_body)
	{
		using GetWeight = void(RE::TESNPC*, RE::TESObjectREFR*, RE::NiPoint3*);
		using MakeScales = void(RE::TESNPC*, RE::NiAVObject*, ScaleMap**, const RE::NiPoint3*);
		using GetFaceBone = void(RE::TESNPC*, std::uint32_t, RE::BGSCharacterMorph::Transform*);
		static const REL::Relocation<GetWeight*>   getWeight{ REL::ID(754257) };
		static const REL::Relocation<MakeScales*>  makeScales{ REL::ID(1091278) };
		static const REL::Relocation<GetFaceBone*> getFaceBone{ REL::ID(433851) };

		Widths       widths;
		RE::NiPoint3 weight{};
		getWeight(std::addressof(a_npc), std::addressof(a_player), std::addressof(weight));
		ScaleMap* scales = nullptr;
		makeScales(std::addressof(a_npc), std::addressof(a_body), std::addressof(scales), std::addressof(weight));
		if (scales) {
			widths.weight = Read(*scales);
			std::destroy_at(scales);
			RE::free(scales);
		}

		const std::size_t sex = a_npc.GetSex() == RE::SEX::kFemale ? 1 : 0;
		const auto* const face = a_npc.formRace ? a_npc.formRace->faceRelatedData[sex] : nullptr;
		if (face && face->neckFatFacialBoneRegion) {
			RE::BGSCharacterMorph::Transform bone{};
			getFaceBone(std::addressof(a_npc), face->neckFatFacialBoneRegion->id, std::addressof(bone));
			if (bone.position.z > 0.0f) {
				widths.neck = face->neckFatAdjustmentScales * (bone.position.z * a_npc.GetFacialBoneMorphIntensity());
			}
		}
		REX::INFO("weight {:.2f} {:.2f} {:.2f}: {} bones get a width of their own, neck {:.3f} {:.3f}", weight.x, weight.y, weight.z, widths.weight.size(), widths.neck.y, widths.neck.z);
		return widths;
	}

	// Gives a skin its widths. a_addon is the part it belongs to, or null for the face. a_names has the names of its bones.
	void Widen(RE::BSSkin::Instance& a_skin, const Widths& a_widths, const RE::TESObjectARMA* a_addon, const std::vector<RE::BSFixedString>& a_names)
	{
		constexpr std::uint32_t NO_UNDERARMOR_SCALING = 1u << 6;

		using SetScales = void(RE::BSSkin::Instance*, const void*, std::uint32_t);
		static const REL::Relocation<SetScales*> setScales{ REL::ID(1175284) };

		const bool over = a_addon && a_addon != a_widths.clothes && !(a_addon->formFlags & NO_UNDERARMOR_SCALING);
		const bool worn = a_addon && (over || a_addon == a_widths.clothes);

		// The game copies these with instructions that need this alignment.
		struct alignas(16) Scale
		{
			float own, x, y, unused;
		};
		static const RE::BSFixedString neck("Neck");
		std::vector<Scale>             scales;
		for (const auto& name : a_names) {
			// The first number says whether the bone has a width of its own.
			Scale             scale{ 0.0f, 1.0f, 1.0f, 0.0f };
			const std::string key(name.c_str());
			if (const auto found = a_widths.weight.find(key); found != a_widths.weight.end()) {
				scale = { found->second.x, found->second.y, found->second.z, 0.0f };
			}
			if (worn && name == neck && (a_widths.neck.y != 0.0f || a_widths.neck.z != 0.0f)) {
				scale = { 1.0f, scale.x + a_widths.neck.y, scale.y + a_widths.neck.z, 0.0f };
			}
			if (over) {
				if (const auto found = a_widths.under.find(key); found != a_widths.under.end()) {
					scale = { 1.0f, scale.x + found->second.y, scale.y + found->second.z, 0.0f };
				}
			}
			scales.push_back(scale);
		}
		if (!scales.empty()) {
			setScales(std::addressof(a_skin), scales.data(), static_cast<std::uint32_t>(scales.size()));
		}
	}

	std::vector<RE::BSFixedString> BonesOf(const RE::BSSkin::Instance& a_skin)
	{
		std::vector<RE::BSFixedString> names;
		for (std::uint32_t i = 0; i < a_skin.GetBoneCount(); ++i) {
			names.push_back(a_skin.GetBoneName(i));
		}
		return names;
	}

	// Loads the model of one body part or attachment and puts its meshes on the body. Returns how many.
	std::size_t Attach(RE::NiNode& a_body, RE::BipedAnim& a_biped, RE::BGSModelMaterialSwap& a_model, RE::TBO_InstanceData* a_instance, std::int32_t a_index, RE::TESNPC& a_npc, const RE::TESObjectARMA& a_addon, const Widths& a_widths)
	{
		static const REL::Relocation<SwapMaterials*> swapMaterials{ REL::ID(283363) };
		static const REL::Relocation<ShowSegments*>  showSegments{ REL::ID(580514) };

		const auto* const                  path = a_model.GetModel();
		RE::BSModelDB::DBTraits::ArgsType args{};
		args.lodFadeMult = RE::ENUM_LOD_MULT::kActors;
		args.loadLevel = 3;
		args.faceGenModel = (a_model.flags & 1) != 0;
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
		swapMaterials(part.get(), std::addressof(a_model), nullptr, a_instance, nullptr);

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

		std::size_t cloth = 0;
		for (const auto& mesh : meshes) {
			const auto names = BonesOf(*mesh->skinInstance);
			cloth += Bind(*mesh->skinInstance, a_body, names);
			Widen(*mesh->skinInstance, a_widths, std::addressof(a_addon), names);
			if (mesh->parent) {
				mesh->parent->DetachChild(mesh.get());
			}
			a_body.AttachChild(mesh.get(), true);
			// The loaded model would keep pointing at this preview's node after the preview is gone.
			if (auto* const shader = OwnShader(*mesh)) {
				shader->fadeNode = a_body.IsFadeNode();
			}
			// Hides the bits of the mesh that belong to slots other parts have taken.
			if (auto* const shape = mesh->IsTriShape()) {
				showSegments(std::addressof(a_biped), shape, a_index, false);
			}
		}
		REX::INFO("slot {}: {}, {} meshes, {} cloth bones held still, {} meshes without a skin left out", a_index + 30, path, meshes.size(), cloth, rigid);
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

	// Shows the hair, ears, face and beard of the copy, except what its own headgear hides. The player's hair may still be
	// partly hidden from headgear they no longer wear, so what the copy starts with says nothing.
	void UpdateHair(RE::NiAVObject& a_body, const Slots& a_after, const RE::TESRace& a_race)
	{
		constexpr std::array FACE_SLOTS{ 0u, 1u, 2u, 16u, 17u, 18u, 19u };

		static const REL::Relocation<FindSubsegment*> findSubsegment{ REL::ID(453731) };

		Walk(std::addressof(a_body), [&](RE::NiAVObject& a_object) {
			if (std::string_view{ a_object.name.c_str() } != FACE_NAME) {
				return;
			}
			Walk(std::addressof(a_object), [&](RE::NiAVObject& a_part) {
				// Hair and faces are dynamic shapes, so this can't ask for one kind of shape.
				auto* const mesh = a_part.IsGeometry();
				auto* const segments = mesh ? mesh->GetSegmentData() : nullptr;
				if (!segments) {
					return;
				}
				for (const auto slot : FACE_SLOTS) {
					const bool hide = HidesHead(a_after, a_race, slot);
					for (std::uint32_t i = 0; i < segments->GetSegmentCount(); ++i) {
						const auto found = findSubsegment(segments, i, slot + 30);
						if (found >= 0xFF) {
							continue;
						}
						const auto part = static_cast<std::uint8_t>(found);
						const bool shown = segments->IsEnabled(i, part);
						// Hiding counts up and showing resets the count, so each happens only when needed.
						if (hide && shown) {
							segments->DisableSegment(i, part, false);
						} else if (!hide && !shown) {
							segments->EnableSegment(i, part, false);
						}
						REX::INFO("{}: the part for slot {} was {} and is {}", a_part.name.c_str(), slot + 30, shown ? "shown" : "hidden", hide ? "hidden" : "shown");
					}
				}
			});
		});
	}

	// Whether the item is only for the head: hair, face, eyes, beard, mouth, neck and so on.
	bool OnlyOnHead(const RE::TESObjectARMO& a_armor)
	{
		constexpr std::uint32_t HEAD = 0b0101'1111'0000'0000'0000'0111;
		const auto              slots = static_cast<std::uint32_t>(a_armor.bipedModelData.bipedObjectSlots);
		return slots && !(slots & ~HEAD);
	}

	// Puts a_item on the copy, which has only a skeleton and a face. The player's own gear is only read.
	bool Dress(RE::NiAVObject& a_copy, const Worn& a_item, Widths& a_widths)
	{
		constexpr std::size_t BODY = 3;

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

		Slots       before;
		auto* const skin = npc->formSkin ? npc->formSkin : race->formSkin;
		for (std::size_t i = 0; i < SLOTS; ++i) {
			const auto& object = biped->object[i];
			auto* const armor = object.parent.object && object.parent.object->GetFormType() == RE::ENUM_FORM_ID::kARMO ? static_cast<RE::TESObjectARMO*>(object.parent.object) : nullptr;
			before[i] = { { armor, object.parent.instanceData.get() }, object.armorAddon, nullptr };
		}

		// The head shows alone. Other gear goes on bare skin, or over the player's clothes if it covers only a part.
		Slots      after;
		const bool head = OnlyOnHead(*a_item.armor);
		if (!head) {
			if (skin) {
				PutOn(after, { skin }, race, sex);
			}
			const auto& clothes = before[BODY].worn;
			const bool  clashes = clothes.armor && (clothes.armor->bipedModelData.bipedObjectSlots & a_item.armor->bipedModelData.bipedObjectSlots);
			if (clothes.armor && clothes.armor != skin && clothes.armor != a_item.armor && !clashes) {
				PutOn(after, clothes, race, sex);
			}
		}
		PutOn(after, a_item, race, sex);

		// Clothes can make all that is worn with them wider, so that it doesn't sink into them. The game takes this from
		// the first piece that has such a list.
		for (const auto& slot : after) {
			if (a_widths.clothes || !slot.worn.armor || slot.worn.armor == skin) {
				continue;
			}
			for (const auto& entry : slot.worn.armor->modelArray) {
				if (entry.armorAddon && entry.armorAddon->scaleModifiers[sex]) {
					a_widths.clothes = entry.armorAddon;
					a_widths.under = Read(*entry.armorAddon->scaleModifiers[sex]);
					REX::INFO("{:08X} widens {} bones of what is worn with it", entry.armorAddon->GetFormID(), a_widths.under.size());
					break;
				}
			}
		}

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
		std::int32_t                          first = -1;
		std::vector<const RE::TESObjectARMA*> done;
		for (std::size_t i = 0; i < SLOTS; ++i) {
			const auto& slot = after[i];
			if (!slot.addon || std::ranges::find(done, slot.addon) != done.end()) {
				continue;
			}
			done.push_back(slot.addon);
			const bool own = slot.worn.armor == a_item.armor;
			if (own && first < 0) {
				first = static_cast<std::int32_t>(i);
			}
			if (slot.model->model.empty()) {
				continue;
			}
			const auto meshes = Attach(*body, *slots, *slot.model, slot.worn.instance, static_cast<std::int32_t>(i), *npc, *slot.addon, a_widths);
			if (own) {
				shown += meshes;
			}
		}
		if (first >= 0) {
			for (auto* const mod : a_item.mods) {
				shown += Attach(*body, *slots, *mod, a_item.instance, first, *npc, *after[first].addon, a_widths);
			}
		}
		if (!shown) {
			REX::WARN("nothing of the item could be put on");
			return false;
		}
		UpdateHair(a_copy, after, *race);
		return true;
	}

	// The attachments of an item that have a model.
	std::vector<RE::BGSMod::Attachment::Mod*> ModsOf(const RE::ExtraDataList* a_extra)
	{
		std::vector<RE::BGSMod::Attachment::Mod*> mods;
		const auto* const                         extra = a_extra ? a_extra->GetByType<RE::BGSObjectInstanceExtra>() : nullptr;
		for (const auto& data : extra ? extra->GetIndexData() : std::span<RE::BGSMod::ObjectIndexData>{}) {
			auto* const mod = data.disabled ? nullptr : RE::TESForm::GetFormByID<RE::BGSMod::Attachment::Mod>(data.objectID);
			if (mod && !mod->model.empty()) {
				mods.push_back(mod);
			}
		}
		return mods;
	}

	// Puts copies of the player's face, hair and beard on a_body. The game animates the face on another thread while this
	// runs, so nothing of the player's may change, not even for a moment.
	std::size_t CopyFace(RE::PlayerCharacter& a_player, RE::NiNode& a_body, const Widths& a_widths)
	{
		auto* const face = a_player.GetFaceNodeSkinned();
		if (!face) {
			REX::WARN("the player has no face to copy");
			return 0;
		}
		const RE::NiPointer<RE::NiAVObject> keep(face);
		const RE::NiPointer<RE::NiNode>     holder(new RE::NiNode());
		holder->name = FACE_NAME;
		holder->local = RE::NiTransform::IDENTITY;
		a_body.AttachChild(holder.get(), true);

		std::vector<RE::NiPointer<RE::BSGeometry>> meshes;
		Walk(face, [&](RE::NiAVObject& a_object) {
			if (auto* const mesh = a_object.IsGeometry(); mesh && mesh->skinInstance) {
				meshes.emplace_back(mesh);
			}
		});

		std::size_t copied = 0, held = 0;
		for (const auto& mesh : meshes) {
			const RE::NiPointer<RE::BSSkin::Instance> source = mesh->skinInstance;
			const auto                                names = BonesOf(*source);

			// The game gives a mesh a skin of its own only if the skin's root is being copied too. So this says that it
			// was, to a node without bones, and Bind finds the right ones by name.
			const RE::NiPointer<RE::NiNode> root(new RE::NiNode());
			RE::NiCloningProcess            process{};
			process.copyType = RE::NiCloningProcess::CopyType::kCopyExact;
			process.appendChar = '$';
			process.scale = { 1.0f, 1.0f, 1.0f };
			process.cloneMap.emplace(source->rootNode, root.get());
			auto* const object = static_cast<RE::NiObject*>(mesh.get())->CreateClone(process);
			const RE::NiPointer<RE::NiObject> clone(object);
			if (!object || object == mesh.get()) {
				REX::WARN("{} can't be copied", mesh->name.c_str());
				continue;
			}
			static_cast<RE::NiObject*>(mesh.get())->ProcessClone(process);

			auto* const copy = object->IsGeometry();
			auto* const skin = copy ? copy->skinInstance.get() : nullptr;
			if (!skin || skin == source.get() || skin->rawBones.size() != names.size() || skin->bones.size() != names.size()) {
				REX::WARN("{} has no skin of its own in the copy", mesh->name.c_str());
				continue;
			}
			held += Bind(*skin, a_body, names);
			Widen(*skin, a_widths, nullptr, names);
			copy->controllers.reset();
			auto* const shader = static_cast<RE::BSShaderProperty*>(copy->properties[1].get());
			if (shader && shader != mesh->properties[1].get()) {
				shader->fadeNode = a_body.IsFadeNode();
			}
			holder->AttachChild(copy, true);
			++copied;
		}
		REX::INFO("{} of {} face meshes copied, {} of their bones held still", copied, meshes.size(), held);
		return copied;
	}

	// The copy starts as the skeleton in its file. Of the player's own body it only reads.
	RE::NiPointer<RE::NiAVObject> CopyPlayer(const Worn& a_item, bool a_ownPose)
	{
		auto* const player = RE::PlayerCharacter::GetSingleton();
		auto* const body = player ? player->Get3D(false) : nullptr;
		if (!body) {
			REX::WARN("the player has no third-person body");
			return nullptr;
		}

		auto* const npc = player->GetNPC();
		auto* const race = npc ? npc->formRace : nullptr;
		const auto  sex = npc && npc->GetSex() == RE::SEX::kFemale ? 1u : 0u;
		const auto  skeleton = race ? LoadSkeleton(*race, sex).first : nullptr;
		if (!skeleton) {
			REX::WARN("the player has no skeleton to start from");
			return nullptr;
		}

		REX::INFO("copying {} ({})", skeleton->name.c_str(), skeleton->GetRTTI() ? skeleton->GetRTTI()->GetName() : "?");
		const RE::NiPointer<RE::NiAVObject> copy(static_cast<RE::NiAVObject*>(skeleton->Clone()));
		auto* const                         root = copy ? copy->IsNode() : nullptr;
		if (!root) {
			REX::ERROR("the game made no copy");
			return nullptr;
		}
		Walk(copy.get(), [](RE::NiAVObject& a_object) {
			a_object.collisionObject.reset();
			a_object.controllers.reset();
		});
		copy->SetAppCulled(false);
		copy->fadeAmount = 1.0f;
		if (auto* const fade = copy->IsFadeNode()) {
			fade->currentFade = 1.0f;
			fade->currentDecalFade = 1.0f;
		}
		copy->name = COPY_NAME;

		// New meshes are placed by the bones, so these have to be where the copy will have them.
		copy->local.translate = {};
		copy->local.rotate.MakeIdentity();
		copy->local.scale = body->local.scale;
		UpdateAll(*copy);
		if (a_ownPose) {
			TakePose(*copy, *body);
		} else {
			StandStill(*copy, *race, sex);
		}
		auto widths = WidthsOf(*player, *npc, *root);
		if (!CopyFace(*player, *root, widths)) {
			return nullptr;
		}
		REX::INFO("copied");
		if (!Dress(*copy, a_item, widths)) {
			return nullptr;
		}
		MakeDrawable(*copy);
		return copy;
	}

	// The part of the body that has to fit, from the ground up.
	struct Span
	{
		float bottom;
		float top;
	};

	Span SpanOf(RE::NiAVObject& a_copy, const RE::TESObjectARMO& a_armor)
	{
		static const REL::Relocation<FindBone*> findBone{ REL::ID(1134414) };

		if (OnlyOnHead(a_armor)) {
			const RE::BSFixedString name("HEAD");
			RE::BSFlattenedBoneRef  bone;
			const bool              found = findBone(std::addressof(a_copy), std::addressof(name), std::addressof(bone)) && bone.root;
			const auto              height = found ? (a_copy.world.Invert() * bone.GetWorldTransform()).translate.z : 0.0f;
			const auto              head = height > 20.0f && height < 200.0f ? height : 119.0f;
			return { head - 12.0f, head + 16.0f };
		}
		// A little more than a person with a hat.
		return { 0.0f, 128.0f };
	}

	struct Placement
	{
		RE::NiPoint3 offset;
		float        distance;
	};

	// Where the copy has to go for a_span to lie between the two heights on the screen that the settings name.
	// The game goes the distance along the line through its own point on the screen, and then adds the offset's
	// sideways and upward parts, but not its forward part.
	Placement Place(const RE::Inventory3DManager& a_manager, const Settings& a_settings, const Span& a_span)
	{
		const auto size = a_span.top - a_span.bottom;
		const auto middle = (a_span.top + a_span.bottom) / 2.0f;

		// Right for the usual field of view.
		const auto      usual = size / ((a_settings.bottom - a_settings.top) * 0.944f);
		const Placement fallback{ { 0.0f, usual, -middle }, usual };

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

		const auto forward = size / ((a_settings.bottom - a_settings.top) * height);
		const auto distance = forward / model.y;
		const auto x = forward * body.x / body.y - distance * model.x;
		const auto z = forward * body.z / body.y - middle - distance * model.z;
		REX::INFO("view height {:.3f}, the game's point at {:.2f} {:.2f}, {:.0f} to {:.0f} up, distance {:.1f}, offset {:.1f} {:.1f}",
			height, a_manager.modelPosition.x, a_manager.modelPosition.y, a_span.bottom, a_span.top, distance, x, z);
		return { { x, distance, z }, distance };
	}

	// The menu keeps a distance for each model it has. It would be the length of the offset, which is far too much for a
	// head close to the camera. False if the menu doesn't have the model yet.
	bool SetDistance(RE::Inventory3DManager& a_manager, const RE::NiAVObject* a_model, float a_distance)
	{
		constexpr std::size_t ENTRY_SIZE = 0xA0;
		constexpr std::size_t MODEL = 0x10;
		constexpr std::size_t DISTANCE = 0x28;

		auto* const base = reinterpret_cast<std::byte*>(std::addressof(a_manager));
		auto* const entries = *reinterpret_cast<std::byte**>(base + 0x30);
		const auto  count = *reinterpret_cast<const std::uint32_t*>(base + 0x40);
		bool        found = false;
		for (std::uint32_t i = 0; entries && i < count; ++i) {
			auto* const entry = entries + i * ENTRY_SIZE;
			if (*reinterpret_cast<RE::NiAVObject**>(entry + MODEL) == a_model) {
				*reinterpret_cast<float*>(entry + DISTANCE) = a_distance;
				found = true;
			}
		}
		return found;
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

	// Field Inventory's page covers the armor bench and shows what the game draws for it. Without the page, the bench
	// keeps its own previews.
	bool AtArmorBench(const RE::Inventory3DManager* a_manager)
	{
		static const bool page = REX::W32::GetModuleHandleW(L"FieldInventory.dll") != nullptr;
		const auto* const ui = page ? RE::UI::GetSingleton() : nullptr;
		const auto        menu = ui ? ui->GetMenu<RE::ExamineMenu>() : nullptr;
		if (!menu || std::addressof(menu->inv3DModelManager) != a_manager || menu->inspectMode) {
			return false;
		}
		const auto* const base = menu->workbenchRef ? menu->workbenchRef->GetObjectReference() : nullptr;
		const auto* const bench = base ? base->As<RE::TESFurniture>() : nullptr;
		return bench && bench->wbData.type == RE::WorkbenchData::Type::kArmor;
	}

	// The function that places, lights and shows a loaded preview model. It releases a_model itself.
	using ShowModel = void(RE::Inventory3DManager*, RE::TESForm*, RE::TESBoundObject*, RE::NiPointer<RE::NiAVObject>*, std::uint64_t);
	ShowModel* showModel{ nullptr };

	// Read from the settings each time a copy is shown.
	bool  turnCopies{ false };
	float turnSpeed{ 2.0f };

	void Show(RE::Inventory3DManager* a_manager, RE::TESForm* a_form, RE::TESBoundObject* a_item, RE::NiPointer<RE::NiAVObject>* a_model, std::uint64_t a_hash)
	{
		if (!a_item || a_item->GetFormType() != RE::ENUM_FORM_ID::kARMO || !*a_model || RE::PowerArmor::PlayerInPowerArmor()) {
			return showModel(a_manager, a_form, a_item, a_model, a_hash);
		}
		const bool bench = AtArmorBench(a_manager);
		if (!bench && !InContainerMenu(a_manager)) {
			return showModel(a_manager, a_form, a_item, a_model, a_hash);
		}
		const auto settings = ReadSettings();

		// The menu keeps the last few models, so this may be a copy from before.
		bool copied = IsCopy(**a_model);
		if (!copied && settings.enabled != 0.0f) {
			// The menu keeps the selected item, with its paint and color, on a reference of its own.
			auto* const reference = a_manager->tempRef;
			const bool  same = reference && reference->GetObjectReference() == a_item && reference->extraList;
			const Worn  item{ static_cast<RE::TESObjectARMO*>(a_item), same ? reference->extraList->GetInstanceData() : nullptr, ModsOf(same ? reference->extraList.get() : nullptr) };
			REX::INFO("selected {:08X}{}, {} attachments", a_item->GetFormID(), item.instance ? "" : ", without its own paint or color", item.mods.size());
			if (auto copy = CopyPlayer(item, settings.ownPose != 0.0f)) {
				*a_model = std::move(copy);
				copied = true;
			}
		}
		if (!copied) {
			return showModel(a_manager, a_form, a_item, a_model, a_hash);
		}

		turnCopies = settings.autoRotate != 0.0f;
		turnSpeed = settings.turnSpeed;
		auto* const        model = a_model->get();
		const auto         span = SpanOf(*model, static_cast<const RE::TESObjectARMO&>(*a_item));
		const auto         place = Place(*a_manager, settings, span);
		if (bench) {
			model->name = std::format("{} {:.0f} {:.0f}", COPY_NAME, span.bottom, span.top);
		}
		const OwnTransform transform(*a_item, settings, place.offset);
		if (!SetDistance(*a_manager, model, place.distance)) {
			// The first call only makes the menu's entry for the model. Each call releases one reference.
			model->IncRefCount();
			auto* first = model;
			showModel(a_manager, a_form, a_item, reinterpret_cast<RE::NiPointer<RE::NiAVObject>*>(std::addressof(first)), a_hash);
			if (!SetDistance(*a_manager, model, place.distance)) {
				REX::WARN("the menu has no entry for the model, so its distance is off");
			}
		}
		showModel(a_manager, a_form, a_item, a_model, a_hash);
		REX::INFO("shown");
	}

	// Turns the model by an angle around the upright axis and one around the sideways axis, at most MOST_TURN at once.
	using TurnModel = void(RE::Inventory3DManager*, const float*);
	TurnModel*      turnModel{ nullptr };
	constexpr float MOST_TURN = 0.08f;

	// How far the mouse has moved since the last frame, in screen widths, while it drags the model.
	// A drag starts with the left button over the model, between the two item lists and above the item card.
	float Dragged()
	{
		constexpr int VK_LEFT_BUTTON = 1;
		static bool   wasDown = false;
		static bool   dragging = false;
		static float  last = 0.0f;

		const auto* const cursor = RE::MenuCursor::GetSingleton();
		const auto        width = cursor ? static_cast<float>(cursor->maxCursorX - cursor->minCursorX) : 0.0f;
		const auto        height = cursor ? static_cast<float>(cursor->maxCursorY - cursor->minCursorY) : 0.0f;
		const bool        down = (GetAsyncKeyState(VK_LEFT_BUTTON) & 0x8000) != 0;
		if (!down || width <= 0.0f || height <= 0.0f) {
			wasDown = down;
			dragging = false;
			return 0.0f;
		}
		const auto x = static_cast<float>(cursor->cursorPosX - cursor->minCursorX) / width;
		const auto y = static_cast<float>(cursor->cursorPosY - cursor->minCursorY) / height;
		if (!wasDown) {
			dragging = x > 0.4f && x < 0.6f && y > 0.03f && y < 0.55f;
			last = x;
			REX::INFO("mouse button down at {:.2f} {:.2f}{}", x, y, dragging ? ", turning" : "");
		}
		wasDown = true;
		const auto moved = dragging ? x - last : 0.0f;
		last = x;
		return moved;
	}

	// Called in each frame while the menu is open, to turn the model a little.
	void Turn(RE::Inventory3DManager* a_manager, const float* a_angles)
	{
		// The model on show is the last one.
		const auto* const base = reinterpret_cast<const std::byte*>(a_manager);
		const auto* const entries = *reinterpret_cast<const std::byte* const*>(base + 0x30);
		const auto        count = *reinterpret_cast<const std::uint32_t*>(base + 0x40);
		const auto* const model = entries && count ? *reinterpret_cast<const RE::NiAVObject* const*>(entries + (count - 1) * 0xA0 + 0x10) : nullptr;
		if (!model || !IsCopy(*model) || !InContainerMenu(a_manager)) {
			return turnModel(a_manager, a_angles);
		}
		// The same direction as in the game's own code for turning with the mouse.
		const auto angle = Dragged() * turnSpeed * -2.0f * std::numbers::pi_v<float>;
		if (angle != 0.0f) {
			const auto steps = std::clamp(static_cast<int>(std::ceil(std::abs(angle) / MOST_TURN)), 1, 40);
			const std::array<float, 2> step{ angle / static_cast<float>(steps), 0.0f };
			for (int i = 0; i < steps; ++i) {
				turnModel(a_manager, step.data());
			}
		} else if (turnCopies) {
			turnModel(a_manager, a_angles);
		}
	}

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		static bool done = false;
		if (a_message->type == F4SE::MessagingInterface::kGameDataReady && a_message->data && !std::exchange(done, true)) {
			if (auto* const data = RE::TESDataHandler::GetSingleton()) {
				suits.Load(*data);
			}
		}
	}

	// The two calls to it: for a model that just loaded, and for one the menu still had.
	bool Install()
	{
		const auto       show = REL::ID(1006347).address();
		const auto       turn = REL::ID(1210026).address();
		const std::array calls{ REL::ID(309422).address() + 0x230, REL::ID(75489).address() + 0x5A0 };
		const auto       turnCall = REL::ID(1044322).address() + 0x45;
		const auto       goesTo = [](std::uintptr_t a_call, std::uintptr_t a_target) {
			std::int32_t distance = 0;
			std::memcpy(&distance, reinterpret_cast<const void*>(a_call + 1), sizeof(distance));
			return *reinterpret_cast<const std::uint8_t*>(a_call) == 0xE8 && a_call + 5 + distance == a_target;
		};
		if (!std::ranges::all_of(calls, [&](std::uintptr_t a_call) { return goesTo(a_call, show); })) {
			REX::ERROR("the preview code is not as expected; another plugin may have changed it");
			return false;
		}
		showModel = reinterpret_cast<ShowModel*>(show);
		for (const auto call : calls) {
			REL::GetTrampoline().write_call<5>(call, Show);
		}
		if (goesTo(turnCall, turn)) {
			turnModel = reinterpret_cast<TurnModel*>(turn);
			REL::GetTrampoline().write_call<5>(turnCall, Turn);
		} else {
			REX::WARN("the code that turns the previews is not as expected, so they keep turning");
		}
		return true;
	}
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "WornPreview";
	a_info->version = 4;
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
	F4SE::GetMessagingInterface()->RegisterListener(OnMessage);
	return true;
}
