#include "Rules.h"

#include <GameThread.h>
#include <GunLightsAPI.h>
#include <Startup.h>

// Gun mods already carry a real light: a node at the lens names an add-on node record (ADDN), and that names a spotlight
// (LIGH) with the "off by default" flag. The game only switches those on for NPCs in the dark. This does the same for the
// player's gun, with a key. A laser is a shape on the gun, so its key hides that. All addresses, and the layout of
// BSValueNode, were checked in a disassembly of 1.10.163.
//
// In first person the game keeps the gun around the point (0, 0, 0) of the map instead of around the player: its own
// function for the player's eyes (ID 206778) adds the player's place to that of the first person eye. A light made on
// that gun shines from there. So the first person light gets a node of its own, which follows the gun at its real place.
namespace
{
	constexpr const char* DEFAULTS_FILE{ ".\\Data\\MCM\\Config\\GunLights\\settings.ini" };
	constexpr const char* SETTINGS_FILE{ ".\\Data\\MCM\\Settings\\GunLights.ini" };

	struct Settings
	{
		std::int32_t  lightKey{ 0 };
		std::int32_t  laserKey{ 0 };
		float         brightness{ 0.0f };
		std::uint32_t range{ 0 };
		float         width{ 0.0f };
		bool          shadows{ false };
		float         dotSize{ 1.0f };
		float         nightDot{ 3.0f }, nightDotSize{ 1.0f }, nightDotNear{ 450.0f }, nightBeam{ 1.5f };  // for finding the right numbers, not for release

		static float ReadNumber(const char* a_section, const char* a_name, float a_default, float a_min, float a_max)
		{
			float value = a_default;
			for (const auto file : { DEFAULTS_FILE, SETTINGS_FILE }) {
				std::array<char, 32> text{};
				REX::W32::GetPrivateProfileStringA(a_section, a_name, "", text.data(), static_cast<std::uint32_t>(text.size()), file);
				const auto end = text.data() + std::strlen(text.data());
				if (end == text.data()) {
					continue;
				}
				float      number = 0.0f;
				const auto result = std::from_chars(text.data(), end, number);
				if (result.ec == std::errc{} && result.ptr == end && number >= a_min && number <= a_max) {
					value = number;
				} else {
					REX::WARN("[{}] {} must be a number from {} to {}, so {} is used", a_section, a_name, a_min, a_max, value);
				}
			}
			return value;
		}

		static Settings Read()
		{
			constexpr auto LAST_KEY = static_cast<float>(Rules::KEYS.size() - 1);
			Settings       settings;
			settings.lightKey = Rules::KeyCode(ReadNumber("Controls", "iLightKey", 6.0f, 0.0f, LAST_KEY));
			settings.laserKey = Rules::KeyCode(ReadNumber("Controls", "iLaserKey", 10.0f, 0.0f, LAST_KEY));
			settings.brightness = ReadNumber("Light", "fBrightness", 3.0f, 0.1f, 20.0f);
			settings.range = static_cast<std::uint32_t>(ReadNumber("Light", "fRange", 2000.0f, 100.0f, 10000.0f));
			settings.width = ReadNumber("Light", "fWidth", 70.0f, 10.0f, 150.0f);
			settings.shadows = ReadNumber("Light", "bShadows", 0.0f, 0.0f, 1.0f) != 0.0f;
			settings.dotSize = ReadNumber("Laser", "fDotSize", 1.0f, 0.5f, 2.5f);
			settings.nightDot = ReadNumber("Tune", "fNightDot", 3.0f, 0.0f, 20.0f);
			settings.nightDotSize = ReadNumber("Tune", "fNightDotSize", 1.0f, 0.2f, 5.0f);
			settings.nightDotNear = ReadNumber("Tune", "fNightDotNear", 450.0f, 0.0f, 3000.0f);
			settings.nightBeam = ReadNumber("Tune", "fNightBeam", 1.5f, 0.0f, 10.0f);
			REX::INFO("night vision: dot {}, dot size {}, near {}, beam {}", settings.nightDot, settings.nightDotSize, settings.nightDotNear, settings.nightBeam);
			REX::INFO("keys {} and {}, brightness {}, range {}, width {}, shadows {}, dot size {}", settings.lightKey, settings.laserKey,
				settings.brightness, settings.range, settings.width, settings.shadows, settings.dotSize);
			return settings;
		}
	};

	using Object = RE::NiPointer<RE::NiAVObject>;

	template <class F>
	void ForEachChild(RE::NiAVObject* a_object, const F& a_visit)
	{
		if (const auto node = a_object ? a_object->IsNode() : nullptr) {
			for (std::uint16_t i = 0; i < node->children.end_index(); ++i) {
				if (const auto child = node->children[i].get()) {
					a_visit(*child);
				}
			}
		}
	}

	std::string_view NameOf(const RE::NiAVObject& a_object)
	{
		const auto name = a_object.name.c_str();
		return name ? name : "";
	}

	namespace Flashlight
	{
		// The lights that gun mods and helmet lamps use. Filled once, before any save loads.
		std::vector<RE::TESObjectLIGH*> lights;
		std::vector<std::uint32_t>      nodes;  // the numbers by which a model names them

		using Flag = RE::OBJ_LIGH::Flag;

		void Find(RE::TESDataHandler& a_data)
		{
			for (const auto node : a_data.GetFormArray<RE::BGSAddonNode>()) {
				const auto light = node ? node->light : nullptr;
				if (!light || !light->data.flags.all(Flag::kOffByDefault) || !light->data.flags.any(Flag::kNonShadowSpotlight, Flag::kShadowSpotlight)) {
					continue;
				}
				nodes.push_back(node->index);
				if (std::ranges::find(lights, light) == lights.end()) {
					lights.push_back(light);
				}
			}
			REX::INFO("{} add-on nodes with a flashlight, {} different lights", nodes.size(), lights.size());
		}

		std::uint32_t NumberOf(const RE::NiAVObject& a_lens)
		{
			return *reinterpret_cast<const std::uint32_t*>(reinterpret_cast<const std::byte*>(&a_lens) + 0x144);
		}

		void Collect(RE::NiAVObject& a_object, std::vector<Object>& a_lenses)
		{
			const auto rtti = a_object.GetRTTI();
			if (rtti && rtti->GetName() && std::string_view{ rtti->GetName() } == "BSValueNode" && std::ranges::find(nodes, NumberOf(a_object)) != nodes.end()) {
				a_lenses.emplace_back(&a_object);
			}
			ForEachChild(&a_object, [&](RE::NiAVObject& a_child) { Collect(a_child, a_lenses); });
		}

		std::vector<Object> LensesOf(const std::vector<Object>& a_gun)
		{
			std::vector<Object> lenses;
			for (const auto& part : a_gun) {
				Collect(*part, lenses);
			}
			return lenses;
		}

		// What the game calls for an NPC in the dark. It goes through all children, and does nothing where a light is
		// already as wanted.
		void Switch(RE::NiAVObject& a_object, bool a_on, bool a_neverShadow)
		{
			using func_t = void(RE::NiNode*, bool, bool);
			static const REL::Relocation<func_t*> func{ REL::ID(1427484) };
			if (const auto node = a_object.IsNode()) {
				func(node, a_on, a_neverShadow);
			}
		}

		// Every mod has its own idea of bright. The game copies the record's numbers when it makes the light, so they are
		// only changed for that moment: NPCs and helmet lamps keep theirs.
		template <class F>
		void WithSettings(const Settings& a_settings, const F& a_make)
		{
			struct Own
			{
				RE::OBJ_LIGH data;
				float        fade;
			};
			std::vector<Own> own;
			own.reserve(lights.size());
			for (const auto light : lights) {
				own.push_back({ light->data, light->fade });
				light->fade = a_settings.brightness;
				light->data.radius = a_settings.range;
				light->data.fov = a_settings.width;
				light->data.flags.reset(Flag::kNonShadowSpotlight, Flag::kShadowSpotlight);
				light->data.flags.set(a_settings.shadows ? Flag::kShadowSpotlight : Flag::kNonShadowSpotlight);
			}
			a_make();
			for (std::size_t i = 0; i < lights.size(); ++i) {
				lights[i]->data = own[i].data;
				lights[i]->fade = own[i].fade;
			}
		}

		// The light of a gun in first person. Its node has no parent, so nothing else ever touches it, and the game
		// attaches a light to such a node at once instead of in a later task.
		class Own
		{
		public:
			Own(const Object& a_lens, const RE::NiPoint3& a_player, bool a_neverShadow) :
				lens(a_lens), place(new RE::NiNode())
			{
				using find_t = RE::BGSAddonNode*(RE::TESDataHandler*, std::uint32_t);
				using make_t = RE::NiAVObject*(RE::TESObjectLIGH*, RE::TESObjectREFR*, RE::NiNode*, bool, bool, bool, void*, float, bool);
				static const REL::Relocation<find_t*> find{ REL::ID(177954) };
				static const REL::Relocation<make_t*> make{ REL::ID(30546) };

				Follow(a_player);
				const auto node = find(RE::TESDataHandler::GetSingleton(), NumberOf(*lens));
				if (node && node->light) {
					// The same as the game's own call for a gun.
					light.reset(make(node->light, nullptr, place.get(), true, true, false, nullptr, 0.0f, a_neverShadow));
					Follow(a_player);
				}
				Glow(*lens);
			}

			void Follow(const RE::NiPoint3& a_player)
			{
				place->local.rotate = lens->world.rotate;
				place->local.translate = lens->world.translate + a_player;
				RE::NiUpdateData update;
				place->Update(update);
			}

			void Remove()
			{
				using remove_t = void(RE::NiNode*, RE::NiAVObject*);
				static const REL::Relocation<remove_t*>    remove{ REL::ID(1158402) };
				static const REL::Relocation<RE::NiNode**> world{ REL::ID(1327069) };
				if (light && *world) {
					remove(*world, light.get());
				}
				light.reset();
				lens->SetAppCulled(true);
			}

			Object                   lens;
			RE::NiPointer<RE::NiNode> place;
			Object                   light;

		private:
			// The shine in the lens is hidden while the light is off.
			static void Glow(RE::NiAVObject& a_object)
			{
				a_object.SetAppCulled(false);
				ForEachChild(&a_object, [](RE::NiAVObject& a_child) { Glow(a_child); });
			}
		};
	}

	namespace Laser
	{
		void Collect(RE::NiAVObject& a_object, std::vector<Object>& a_beams)
		{
			bool cylinder = false;
			ForEachChild(&a_object, [&](RE::NiAVObject& a_child) { cylinder = cylinder || Rules::IsCylinderBeam(NameOf(a_child)); });
			ForEachChild(&a_object, [&](RE::NiAVObject& a_child) {
				const auto name = NameOf(a_child);
				if (Rules::IsBeam(name) || Rules::IsCylinderBeam(name) || (cylinder && Rules::IsCylinderDot(name))) {
					a_beams.emplace_back(&a_child);
				} else {
					Collect(a_child, a_beams);
				}
			});
		}
	}

	// A laser's dot with a soft rim. The mods draw it as a disc of one color, ten centimeters wide and with a hard edge.
	class Dot
	{
	public:
		using Shape = RE::NiPointer<RE::BSGeometry>;
		using Flag = RE::BSShaderProperty::EShaderPropertyFlag;

		static RE::BSEffectShaderProperty* ShaderOf(const RE::BSGeometry& a_shape)
		{
			const auto shader = a_shape.properties[1].get();
			const auto rtti = shader ? shader->GetRTTI() : nullptr;
			return rtti && rtti->GetName() && std::string_view{ rtti->GetName() } == "BSEffectShaderProperty" ? static_cast<RE::BSEffectShaderProperty*>(shader) : nullptr;
		}

		// The shape needs both properties and a material.
		explicit Dot(RE::BSGeometry& a_shape) :
			shape(&a_shape)
		{
			const auto shader = ShaderOf(a_shape);
			// A material can be shared with the guns of others, so this dot gets a copy of its own.
			shader->SetMaterial(shader->material, true);
			auto&      material = *static_cast<RE::BSEffectShaderMaterial*>(shader->material);
			own = { material.baseColor.r, material.baseColor.g, material.baseColor.b };
			REX::INFO("dot \"{}\": color {:.2f} {:.2f} {:.2f} times {:.1f}, blending {:X}, addressing {}, {}", NameOf(a_shape), material.baseColor.r, material.baseColor.g,
				material.baseColor.b, material.baseColorScale, a_shape.GetAlphaProperty()->flags.flags, material.textureAddressing, material.sourceTexturePath.c_str());
			SetColor(nullptr);
			// A texture that moves would drift out of the middle, so that one keeps its size.
			fixedSize = shader->controllers || material.textureAddressing > REPEAT;
			if (!fixedSize) {
				material.textureAddressing = CLAMP;
				if (const auto texture = OurTexture()) {
					material.baseTexture = texture;
					ours = true;
				}
			}
			SetBrightness(Rules::DOT_BRIGHTNESS);
			// Adds its light to what is behind it, with no hard cut at half strength.
			const auto alpha = a_shape.GetAlphaProperty();
			alpha->flags.flags = ADD_LIGHT;
			alpha->alphaTestRef = 0;
			shader->SetFlag(Flag::kAlphaTest, false);
			shader->SetFlag(Flag::kZBufferWrite, false);
			shader->DoClearRenderPasses();
		}

		// Without a color, the mod's own.
		void SetColor(const Rules::Color* a_color) const
		{
			if (const auto shader = ShaderOf(*shape); shader && shader->material) {
				const auto color = Rules::DotColor(a_color ? *a_color : own);
				static_cast<RE::BSEffectShaderMaterial*>(shader->material)->baseColor = { color.r, color.g, color.b, 1.0f };
			}
		}

		// Night vision multiplies all light, which would turn even the faint glow at the edge into a white square.
		void SetBrightness(float a_brightness) const
		{
			if (const auto shader = ShaderOf(*shape); shader && shader->material) {
				static_cast<RE::BSEffectShaderMaterial*>(shader->material)->baseColorScale = a_brightness * (ours ? 1.0f : Rules::DOT_BRIGHTNESS_MOD_TEXTURE / Rules::DOT_BRIGHTNESS);
			}
		}

		void Resize(const RE::NiPoint3& a_eye, float a_size, float a_near) const
		{
			const auto shader = ShaderOf(*shape);
			if (fixedSize || !shader || !shader->material) {
				return;
			}
			const auto distance = (shape->world.translate - a_eye).Length();
			const auto shrink = Rules::NightShrink(Rules::DotShrink(distance, a_size, ours), distance, a_near);
			const auto start = 0.5f - 0.5f * shrink;
			for (int i = 0; i < 2; ++i) {
				shader->material->texCoordScale[i] = { shrink, shrink };
				shader->material->texCoordOffset[i] = { start, start };
			}
		}

		// Auto Beam puts the shape's own zero point on the spot the laser hits, but some mods drew the dot beside that point.
		// It works out the place anew each time and may skip frames, so a place that is still ours is left alone.
		void Center()
		{
			auto& local = shape->local;
			if (local.translate == placed) {
				AimBeam(spot);  // the beam can be new even if the spot is the same
				return;
			}
			spot = local.translate;
			AimBeam(spot);
			const auto offset = local.rotate * shape->modelBound.center * local.scale;
			if (!std::exchange(centered, true)) {
				REX::INFO("dot \"{}\": its middle is {:.2f} {:.2f} {:.2f} beside the spot", NameOf(*shape), offset.x, offset.y, offset.z);
			}
			local.translate = local.translate - offset;
			placed = local.translate;
			RE::NiUpdateData update;
			shape->UpdateTransforms(update);
		}

		Shape shape;

	private:
		static constexpr std::uint8_t  CLAMP{ 0 }, REPEAT{ 3 };  // as in the model files
		static constexpr std::uint16_t ADD_LIGHT{ 0x100D };      // source alpha, one, no test

		// The game may give the name back in other letter case.
		static bool IsNamedLaserDot(std::string_view a_name)
		{
			constexpr std::string_view FILE{ "laserdot.dds" };
			return a_name.size() >= FILE.size() && std::ranges::equal(a_name.substr(a_name.size() - FILE.size()), FILE, {}, [](char a_letter) {
				return static_cast<char>(std::tolower(static_cast<unsigned char>(a_letter)));
			});
		}

		static Rules::Vector ToVector(const auto& a_point) { return { a_point.x, a_point.y, a_point.z }; }

		// Auto Beam aims the beam as if the node above it weren't turned, but some mods did turn it, by up to half a degree.
		// Beam and dot hang from the same node, so this needs no place in the world.
		void AimBeam(const RE::NiPoint3& a_spot)
		{
			ForEachChild(shape->parent, [&](RE::NiAVObject& a_child) {
				const auto beam = a_child.IsGeometry();
				if (!beam || !Rules::IsBeam(NameOf(*beam)) || Rules::IsDot(NameOf(*beam))) {
					return;
				}
				auto&      local = beam->local;
				const auto along = ToVector(local.rotate[1]);
				// The line through the beam's middle, which isn't always the shape's own zero line.
				const RE::NiPoint3 middle{ beam->modelBound.center.x, 0.0f, beam->modelBound.center.z };
				const auto         start = local.translate + local.rotate * middle * local.scale;
				const Rules::Turn  turn{ along, ToVector(a_spot - start) };
				if (!std::exchange(aimed, true)) {
					const auto miss = along.Cross(ToVector(a_spot - start));
					REX::INFO("beam \"{}\": passes {:.2f} beside the spot, {:.0f} away{}", NameOf(*beam), std::sqrt(miss.Dot(miss) / along.Dot(along)),
						(a_spot - start).Length(), turn.Small() ? "" : ", too far off to correct");
				}
				if (turn.Small()) {
					for (int i = 0; i < 3; ++i) {
						const auto column = turn(ToVector(local.rotate[i]));
						local.rotate[i].x = column.x;
						local.rotate[i].y = column.y;
						local.rotate[i].z = column.z;
					}
					RE::NiUpdateData update;
					beam->UpdateTransforms(update);
				}
			});
		}

		// For a missing file the game hands out a white one, which would draw a square.
		static RE::NiPointer<RE::NiTexture> OurTexture()
		{
			// Never freed: the game's renderer is gone by the time a plugin's own objects are.
			static const auto& TEXTURE = *new RE::NiPointer<RE::NiTexture>([] {
				RE::NiPointer<RE::NiTexture> texture;
				RE::BSShaderManager::GetTexture("textures\\GunLights\\LaserDot.dds", true, texture, false, false, false);
				const bool found = texture && texture->rendererTexture && IsNamedLaserDot(texture->GetName());
				REX::INFO("our dot texture: {} (\"{}\")", found ? "loaded" : "missing, the mods' own stay", texture ? texture->GetName() : "");
				return found ? texture : RE::NiPointer<RE::NiTexture>{};
			}());
			return TEXTURE;
		}

		RE::NiPoint3 placed{ std::numeric_limits<float>::max(), 0.0f, 0.0f };
		RE::NiPoint3 spot;
		Rules::Color own{};
		bool         centered{ false };
		bool         aimed{ false };
		bool         fixedSize{ false };
		bool         ours{ false };
	};

	// A laser's beam in the picked color. The mods use the same grey textures for red, green and blue lasers.
	class Paint
	{
	public:
		explicit Paint(RE::BSGeometry& a_shape) :
			shape(&a_shape)
		{
			// A material can be shared with the guns of others.
			const auto shader = Dot::ShaderOf(a_shape);
			shader->SetMaterial(shader->material, true);
			own = static_cast<RE::BSEffectShaderMaterial*>(shader->material)->baseColor;
			shader->DoClearRenderPasses();
		}

		void SetColor(const Rules::Color* a_color) const
		{
			if (const auto shader = Dot::ShaderOf(*shape); shader && shader->material) {
				static_cast<RE::BSEffectShaderMaterial*>(shader->material)->baseColor = a_color ? RE::NiColorA{ a_color->r, a_color->g, a_color->b, own.a } : own;
			}
		}

		Dot::Shape shape;

	private:
		RE::NiColorA own;
	};

	// Which laser is on the gun: the attachment whose model has a beam, or the gun itself if none has.
	namespace Sight
	{
		std::string IdOf(RE::TESForm& a_form)
		{
			const auto file = a_form.GetFile(0);
			return file ? std::format("{:06X}|{}", a_form.GetLocalFormID(), file->GetFilename()) : std::string{};
		}

		bool HasBeam(RE::BGSMod::Attachment::Mod& a_part)
		{
			static std::map<std::uint32_t, bool> known;
			const auto [entry, isNew] = known.try_emplace(a_part.formID, false);
			const auto path = isNew ? a_part.GetModel() : nullptr;
			if (path && *path) {
				RE::BSModelDB::DBTraits::ArgsType args{};
				args.lodFadeMult = RE::ENUM_LOD_MULT::kActors;
				args.loadLevel = 3;
				args.performProcess = 1;
				RE::NiPointer<RE::NiNode> model;
				if (RE::BSModelDB::Demand(path, std::addressof(model), args) == RE::BSResource::ErrorCode::kNone && model) {
					std::vector<Object> beams;
					Laser::Collect(*model, beams);
					entry->second = !beams.empty();
				}
			}
			return entry->second;
		}

		std::string Of(const RE::PlayerCharacter& a_player)
		{
			std::vector<std::uint32_t> parts;
			RE::TESBoundObject*        gun = nullptr;
			if (const auto inventory = a_player.inventoryList) {
				const RE::BSAutoReadLock lock{ inventory->rwLock };
				for (const auto& item : inventory->data) {
					if (!item.object || !item.object->Is(RE::ENUM_FORM_ID::kWEAP)) {
						continue;
					}
					for (auto stack = item.stackData.get(); stack; stack = stack->nextStack.get()) {
						const auto extra = stack->IsEquipped() && stack->extra ? stack->extra->GetByType<RE::BGSObjectInstanceExtra>() : nullptr;
						if (!extra) {
							continue;
						}
						gun = item.object;
						for (const auto& part : extra->GetIndexData()) {
							if (!part.disabled) {
								parts.push_back(part.objectID);
							}
						}
					}
				}
			}
			for (const auto id : parts) {
				if (const auto part = RE::TESForm::GetFormByID<RE::BGSMod::Attachment::Mod>(id); part && HasBeam(*part)) {
					return IdOf(*part);
				}
			}
			return gun ? IdOf(*gun) : std::string{};
		}
	}

	// Whether the player looks through night vision: goggles, a helmet or a scope.
	bool NightVision()
	{
		const auto tes = RE::TES::GetSingleton();
		if (!tes) {
			return false;
		}
		for (const auto& filter : tes->activeImageSpaceModifiers) {
			const auto form = filter && !filter->flags.any(RE::ImageSpaceModifierInstance::FLAGS::kStopped) ? filter->IsForm() : nullptr;
			const auto name = form && form->imageSpaceMod ? form->imageSpaceMod->GetFormEditorID() : nullptr;
			if (name && Rules::IsNightVision(name)) {
				return true;
			}
		}
		return false;
	}

	// The colors picked so far, by laser. For all saves.
	class Colors
	{
	public:
		void Load()
		{
			std::ifstream     file{ FILE, std::ios::binary };
			std::stringstream text;
			text << file.rdbuf();
			picks = Rules::ReadPicks(text.view());
		}

		std::size_t Of(const std::string& a_laser) const
		{
			const auto pick = picks.find(a_laser);
			return pick != picks.end() ? pick->second : 0;
		}

		std::size_t Next(const std::string& a_laser)
		{
			const auto color = (Of(a_laser) + 1) % Rules::LASER_COLORS.size();
			picks[a_laser] = color;
			std::ofstream file{ FILE, std::ios::binary | std::ios::trunc };
			file << Rules::WritePicks(picks);
			file.close();
			if (!file) {
				REX::ERROR("the laser colors can't be saved in {}", FILE);
			}
			return color;
		}

	private:
		static constexpr const char* FILE{ ".\\Data\\F4SE\\Plugins\\GunLights_Colors.txt" };

		Rules::Picks picks;
	};

	// Everything on the bone that holds the gun, in first or in third person.
	std::vector<Object> GunIn(RE::NiAVObject* a_body)
	{
		static const RE::BSFixedString BONE{ "Weapon" };

		std::vector<Object> gun;
		if (const auto bone = a_body ? a_body->GetObjectByName(BONE) : nullptr) {
			ForEachChild(bone, [&](RE::NiAVObject& a_child) { gun.emplace_back(&a_child); });
		}
		return gun;
	}

	bool InFirstPerson()
	{
		const auto camera = RE::PlayerCamera::GetSingleton();
		return camera && (camera->QCameraEquals(RE::CameraState::kFirstPerson) || camera->QCameraEquals(RE::CameraState::kIronSights));
	}

	class Gun
	{
	public:
		void Load()
		{
			const std::scoped_lock lock{ mutex };
			settings = Settings::Read();
			lightKey = settings.lightKey;
			laserKey = settings.laserKey;
			colors.Load();
			renew = true;
		}

		// The light belongs to the place it was made in, so it is made again after a loading screen.
		void Renew()
		{
			const std::scoped_lock lock{ mutex };
			renew = true;
		}

		// Another save is about to load, and its guns are new.
		void Forget()
		{
			const std::scoped_lock lock{ mutex };
			lit.clear();
			RemoveOwn({});
			dots.clear();
			paints.clear();
			painted.clear();
			hidden.clear();
			renew = true;
		}

		void PressLight(RE::PlayerCharacter& a_player)
		{
			const std::scoped_lock lock{ mutex };
			const auto             gun = GunIn(Body(a_player, InFirstPerson()));
			if (Flashlight::LensesOf(gun).empty()) {
				RE::SendHUDMessage::ShowHUDMessage("This gun has no flashlight", nullptr, false, false);
				return;
			}
			lightOn = !lightOn;
			changed = true;
			REX::INFO("flashlight {}", lightOn ? "on" : "off");
		}

		void PressLaser(RE::PlayerCharacter& a_player)
		{
			const std::scoped_lock lock{ mutex };
			if (Beams(a_player).empty()) {
				RE::SendHUDMessage::ShowHUDMessage("This gun has no laser", nullptr, false, false);
				return;
			}
			laserOn = !laserOn;
			changed = true;
			REX::INFO("laser {}", laserOn ? "on" : "off");
		}

		void HoldLaser(RE::PlayerCharacter& a_player)
		{
			const std::scoped_lock lock{ mutex };
			const auto             beams = Beams(a_player);
			if (beams.empty()) {
				return;
			}
			sight = Sight::Of(a_player);
			if (sight.empty()) {
				REX::WARN("the laser on this gun has no plugin, so its color can't change");
				return;
			}
			const auto color = colors.Next(sight);
			const auto name = Rules::LASER_COLORS[color].name;
			const auto hint = color == Rules::INFRARED && !NightVision() ? " (needs night vision)" : "";
			RE::SendHUDMessage::ShowHUDMessage(std::format("Laser color: {}{}", name, hint).c_str(), nullptr, false, false);
			REX::INFO("laser {}: {}", sight, name);
			laserOn = true;
			changed = true;
		}

		GunLightsAPI::State Read(const RE::PlayerCharacter& a_player)
		{
			const std::scoped_lock lock{ mutex };
			const bool             drawn = a_player.GetWeaponMagicDrawn();
			return { drawn && !Flashlight::LensesOf(GunIn(Body(a_player, InFirstPerson()))).empty(), lightOn, drawn && !Beams(a_player).empty(), laserOn, lightKey, laserKey };
		}

		void Update(RE::PlayerCharacter& a_player, float a_seconds)
		{
			const std::scoped_lock lock{ mutex };
			const bool             first = InFirstPerson();
			const bool             drawn = a_player.GetWeaponMagicDrawn() && !a_player.IsDead(false);
			const bool             moved = std::exchange(wasFirst, first) != first;
			const bool             put = std::exchange(wasDrawn, drawn) != drawn;
			for (auto& light : own) {
				light.Follow(a_player.data.location);
			}
			if (const auto body = Body(a_player, first)) {
				const auto camera = RE::PlayerCamera::GetSingleton();
				const auto eye = first && a_player.firstPersonEye ? a_player.firstPersonEye->world.translate :
				                 camera && camera->cameraRoot     ? camera->cameraRoot->world.translate :
				                                                    body->world.translate;
				for (const auto& dot : dots) {
					dot.Resize(eye, settings.dotSize * (nightVision ? settings.nightDotSize : 1.0f), nightVision ? settings.nightDotNear : 0.0f);
				}
			}
			if (!recheck.Due(a_seconds, changed || renew || moved || put)) {
				return;
			}
			changed = false;
			const auto lamp = lightOn && drawn ? GunIn(Body(a_player, first)) : std::vector<Object>{};
			UpdateLight(first ? std::vector<Object>{} : lamp);
			UpdateOwn(first ? Flashlight::LensesOf(lamp) : std::vector<Object>{}, a_player.data.location);
			renew = false;
			nightVision = NightVision();
			UpdateSight(a_player);
			UpdateLaser(a_player);
			UpdateDots(first && drawn ? GunIn(Body(a_player, true)) : std::vector<Object>{});
			UpdateColor(a_player);
		}

		void CenterDots()
		{
			const std::scoped_lock lock{ mutex };
			for (auto& dot : dots) {
				dot.Center();
			}
		}

		std::atomic<std::int32_t> lightKey{ 0 };
		std::atomic<std::int32_t> laserKey{ 0 };

	private:
		static RE::NiAVObject* Body(const RE::PlayerCharacter& a_player, bool a_first)
		{
			return a_first ? a_player.firstPerson3D.get() : a_player.Get3D(false);
		}

		static std::vector<Object> Beams(const RE::PlayerCharacter& a_player)
		{
			std::vector<Object> beams;
			for (const bool first : { true, false }) {
				for (const auto& part : GunIn(Body(a_player, first))) {
					Laser::Collect(*part, beams);
				}
			}
			return beams;
		}

		// "lit" keeps the parts of a gun that was put away or swapped just long enough to switch their light off.
		void UpdateLight(std::vector<Object> a_gun)
		{
			for (const auto& part : lit) {
				if (renew || std::ranges::find(a_gun, part) == a_gun.end()) {
					Flashlight::Switch(*part, false, true);
				}
			}
			lit = std::move(a_gun);
			if (!lit.empty()) {
				Flashlight::WithSettings(settings, [&] {
					for (const auto& part : lit) {
						Flashlight::Switch(*part, true, !settings.shadows);
					}
				});
			}
		}

		void RemoveOwn(const std::vector<Object>& a_keep)
		{
			std::erase_if(own, [&](Flashlight::Own& a_light) {
				if (std::ranges::find(a_keep, a_light.lens) != a_keep.end()) {
					return false;
				}
				a_light.Remove();
				return true;
			});
		}

		void UpdateOwn(std::vector<Object> a_lenses, const RE::NiPoint3& a_player)
		{
			RemoveOwn(renew ? std::vector<Object>{} : a_lenses);
			std::erase_if(a_lenses, [&](const Object& a_lens) { return std::ranges::find(own, a_lens, &Flashlight::Own::lens) != own.end(); });
			if (!a_lenses.empty()) {
				Flashlight::WithSettings(settings, [&] {
					for (const auto& lens : a_lenses) {
						own.emplace_back(lens, a_player, !settings.shadows);
					}
				});
			}
		}

		// On nearly all guns the named object is a node, with the beam and the dot below it. A beam that was never recolored
		// keeps the material it came with. In first person the dot has a color of its own, see Dot. In third person it keeps
		// the mod's look and only changes color.
		void AddPaints(RE::NiAVObject& a_object, bool a_dots)
		{
			const auto shape = !a_dots && Rules::IsDot(NameOf(a_object)) ? nullptr : a_object.IsGeometry();
			const auto shader = shape ? Dot::ShaderOf(*shape) : nullptr;
			if (shader && shader->material && std::ranges::find(paints, shape, [](const Paint& a_paint) { return a_paint.shape.get(); }) == paints.end()) {
				REX::INFO("\"{}\" gets a color of its own", NameOf(*shape));
				paints.emplace_back(*shape);
			}
			ForEachChild(&a_object, [&](RE::NiAVObject& a_child) { AddPaints(a_child, a_dots); });
		}

		// Looks up the laser only when the shapes are new, because that goes through the player's items.
		void UpdateSight(const RE::PlayerCharacter& a_player)
		{
			auto beams = Beams(a_player);
			if (beams != painted) {
				painted = std::move(beams);
				sight = painted.empty() ? std::string{} : Sight::Of(a_player);
			}
		}

		void UpdateColor(const RE::PlayerCharacter& a_player)
		{
			const auto pick = colors.Of(sight);
			const auto color = pick != 0 ? &Rules::LASER_COLORS[pick].color : nullptr;
			// A gun that is put away and drawn again keeps its shapes, which must not count the picked color as the mod's own.
			std::erase_if(paints, [](const Paint& a_paint) { return a_paint.shape->refCount == 1; });
			if (color) {
				for (const auto& beam : painted) {
					AddPaints(*beam, false);
				}
				std::vector<Object> third;
				for (const auto& part : GunIn(Body(a_player, false))) {
					Laser::Collect(*part, third);
				}
				for (const auto& beam : third) {
					AddPaints(*beam, true);
				}
			}
			auto beam = color ? *color : Rules::Color{};
			if (pick == Rules::INFRARED) {
				beam = { settings.nightBeam, settings.nightBeam, settings.nightBeam };
			}
			for (const auto& paint : paints) {
				paint.SetColor(color ? &beam : nullptr);
			}
			for (const auto& dot : dots) {
				dot.SetColor(color);
				dot.SetBrightness(nightVision ? settings.nightDot : Rules::DOT_BRIGHTNESS);
			}
		}

		static void CollectDots(RE::NiAVObject& a_object, std::vector<Dot::Shape>& a_dots)
		{
			const auto shape = Rules::IsDot(NameOf(a_object)) ? a_object.IsGeometry() : nullptr;
			if (shape && shape->GetAlphaProperty()) {
				if (const auto shader = Dot::ShaderOf(*shape); shader && shader->material) {
					a_dots.emplace_back(shape);
				}
			}
			ForEachChild(&a_object, [&](RE::NiAVObject& a_child) { CollectDots(a_child, a_dots); });
		}

		// First person only: in third person the dot doesn't show. A gun that is put away and drawn again keeps its dot,
		// so nothing is styled twice while its model lives.
		void UpdateDots(const std::vector<Object>& a_gun)
		{
			std::erase_if(dots, [](const Dot& a_dot) { return a_dot.shape->refCount == 1; });  // only held by us
			std::vector<Dot::Shape> now;
			for (const auto& part : a_gun) {
				CollectDots(*part, now);
			}
			for (const auto& shape : now) {
				if (std::ranges::find(dots, shape, &Dot::shape) == dots.end()) {
					dots.emplace_back(*shape);
				}
			}
		}

		// Only shows again what it hid: a mod may keep a beam hidden for its own reasons.
		void UpdateLaser(const RE::PlayerCharacter& a_player)
		{
			const bool infrared = colors.Of(sight) == Rules::INFRARED;
			const bool seen = !infrared || nightVision;
			if (infrared && std::exchange(wasSeen, seen) != seen) {
				REX::INFO("infrared laser {}", seen ? "shows, night vision is on" : "hidden, night vision is off");
			}
			if (laserOn && seen) {
				for (const auto& beam : hidden) {
					beam->SetAppCulled(false);
				}
				hidden.clear();
				return;
			}
			std::vector<Object> now;
			for (auto& beam : Beams(a_player)) {
				const bool ours = std::ranges::find(hidden, beam) != hidden.end();
				if (ours || !beam->GetAppCulled()) {
					beam->SetAppCulled(true);
					now.push_back(std::move(beam));
				}
			}
			hidden = std::move(now);
		}

		std::mutex                   mutex;
		Settings                     settings;
		Rules::Recheck               recheck;
		std::vector<Object>          lit;  // third person
		std::vector<Flashlight::Own> own;  // first person
		std::vector<Object>          hidden;
		std::vector<Dot>             dots;
		std::vector<Paint>           paints;
		std::vector<Object>          painted;  // the shapes that the color was last looked up for
		std::string                  sight;    // the laser they belong to
		Colors                       colors;
		bool                         lightOn{ false };
		bool                         laserOn{ true };
		bool                         changed{ false };
		bool                         renew{ false };
		bool                         wasFirst{ false };
		bool                         wasDrawn{ false };
		bool                         wasSeen{ false };
		bool                         nightVision{ false };
	};
	Gun gun;

	enum class Action
	{
		kLight,
		kLaser,
		kLaserColor
	};

	void Press(Action a_action)
	{
		const auto player = RE::PlayerCharacter::GetSingleton();
		const auto ui = RE::UI::GetSingleton();
		if (!player || !ui || ui->GameIsPaused() || !player->GetWeaponMagicDrawn()) {
			return;
		}
		switch (a_action) {
		case Action::kLight:
			gun.PressLight(*player);
			break;
		case Action::kLaser:
			gun.PressLaser(*player);
			break;
		case Action::kLaserColor:
			gun.HoldLaser(*player);
			break;
		}
	}

	class KeyHandler : public RE::BSInputEventUser
	{
		// Only listens. Answering false leaves the key to everything else that uses it.
		bool ShouldHandleEvent(const RE::InputEvent* a_event) override
		{
			const auto button = a_event ? a_event->As<RE::ButtonEvent>() : nullptr;
			if (button && button->device == RE::INPUT_DEVICE::kKeyboard && button->idCode != 0) {
				if (button->idCode == gun.lightKey && button->QJustPressed()) {
					GameThread::AddTask("flashlight key", [] { Press(Action::kLight); });
				}
				if (button->idCode == gun.laserKey) {
					switch (laser.Look(button->QAnalogValue() != 0.0f, button->QHeldDownSecs())) {
					case Rules::TapOrHold::Event::kTap:
						GameThread::AddTask("laser key", [] { Press(Action::kLaser); });
						break;
					case Rules::TapOrHold::Event::kHold:
						GameThread::AddTask("laser color", [] { Press(Action::kLaserColor); });
						break;
					default:
						break;
					}
				}
			}
			return false;
		}

		Rules::TapOrHold laser;
	};

	class MenuSink : public RE::BSTEventSink<RE::MenuOpenCloseEvent>
	{
		RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent& a_event, RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override
		{
			if (!a_event.opening) {
				if (a_event.menuName == std::string_view{ "PauseMenu" }) {
					gun.Load();  // MCM opens from there and saves each change right away
				} else if (a_event.menuName == std::string_view{ "LoadingMenu" }) {
					gun.Renew();
				}
			}
			return RE::BSEventNotifyControl::kContinue;
		}
	};

	// Each frame that the game isn't paused.
	struct PlayerUpdate
	{
		static void Hook(RE::PlayerCharacter* a_player, float a_delta)
		{
			original(a_player, a_delta);
			gun.Update(*a_player, a_delta);
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// Auto Beam aims the beam and places the dot from a call in the game's frame function. This takes the same call after it.
	struct AfterAutoBeam
	{
		static void Hook(void* a_this)
		{
			original(a_this);
			gun.CenterDots();
		}

		static void Install()
		{
			if (!REX::W32::GetModuleHandleA("AutoBeam.dll")) {
				REX::INFO("no Auto Beam, so dots stay where their mods put them");
				return;
			}
			const auto call = REL::ID(633524).address() + 0x22D;
			if (*reinterpret_cast<const std::uint8_t*>(call) != 0xE8) {
				REX::ERROR("no call at {:X}, so dots aren't centered", call);
				return;
			}
			original = reinterpret_cast<decltype(original)>(REL::GetTrampoline().write_call<5>(call, Hook));
		}

		static inline void (*original)(void*){ nullptr };
	};

	void Start()
	{
		static KeyHandler keys;
		static MenuSink   menus;

		const auto data = RE::TESDataHandler::GetSingleton();
		const auto controls = RE::MenuControls::GetSingleton();
		const auto ui = RE::UI::GetSingleton();
		if (!data || !controls || !ui) {
			REX::ERROR("the game isn't ready, so the keys do nothing");
			return;
		}
		Flashlight::Find(*data);
		gun.Load();
		controls->RegisterHandler(&keys);
		ui->RegisterSink(&menus);
		REL::Relocation<std::uintptr_t> player{ RE::PlayerCharacter::VTABLE[0] };
		AfterAutoBeam::Install();
		PlayerUpdate::original = player.write_vfunc(0xCF, PlayerUpdate::Hook);
	}

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		switch (a_message->type) {
		case F4SE::MessagingInterface::kGameDataReady:
			if (static bool started = false; a_message->data && !std::exchange(started, true)) {
				Start();
			}
			break;
		case F4SE::MessagingInterface::kPreLoadGame:
			gun.Forget();
			break;
		default:
			break;
		}
	}
}

// See include/GunLightsAPI.h.
extern "C" __declspec(dllexport) bool GunLights_Read(GunLightsAPI::State* a_state)
{
	const auto player = RE::PlayerCharacter::GetSingleton();
	if (!player || !a_state) {
		return false;
	}
	*a_state = gun.Read(*player);
	return true;
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "GunLights";
	a_info->version = 1;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se, { .trampoline = true, .trampolineSize = 64 });
	return F4SE::GetMessagingInterface()->RegisterListener(OnMessage);
}
