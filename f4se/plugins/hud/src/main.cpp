#include "Text.h"

#include <AmmoCounter.h>
#include <GameThread.h>
#include <Startup.h>

#include <algorithm>
#include <array>
#include <cmath>
#include <mutex>
#include <string>

namespace
{
	using Scaleform::GFx::Value;

	struct Settings
	{
		bool enabled{ true };
		bool ammoName{ true };
	} settings;  // read once, before the HUD exists

	const RE::BGSEquipIndex& GunIndex()
	{
		static const REL::Relocation<const RE::BGSEquipIndex*> index{ REL::ID(1148511) };
		return *index;
	}

	std::mutex  ammoLock;
	std::string ammoName;  // of the loaded ammo, empty without a gun

	std::string AmmoName()
	{
		const std::scoped_lock lock{ ammoLock };
		return ammoName;
	}

	// Runs each frame the game isn't paused, as part of the player's own update, so the gun is read at a fixed moment.
	// This isn't the HUD's thread, so it only leaves the name for the HUD to pick up. The thread check in the log says
	// "elsewhere" for it, because the game updates the player on a worker thread.
	struct PlayerUpdate
	{
		static void Hook(RE::PlayerCharacter* a_player, float a_delta)
		{
			original(a_player, a_delta);
			GameThread::Check("ammo name");

			constexpr float CHECK_SECONDS{ 0.25f };
			static float    age{ 0.0f };
			if (age += a_delta; age < CHECK_SECONDS) {
				return;
			}
			age = 0.0f;
			const auto             ammo = a_player->GetCurrentAmmo(GunIndex());
			const auto             name = ammo ? Text::AmmoName(RE::TESFullName::GetFullName(*ammo)) : std::string{};
			const std::scoped_lock lock{ ammoLock };
			ammoName = name;
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	double Number(const Value& a_object, const char* a_name, double a_default)
	{
		Value value;
		return a_object.GetMember(a_name, &value) && value.IsNumber() ? value.GetNumber() : a_default;
	}

	bool Visible(const Value& a_object)
	{
		Value value;
		return !a_object.GetMember("visible", &value) || !value.IsBoolean() || value.GetBoolean();
	}

	std::string Words(const Value& a_field)
	{
		Value value;
		return a_field.GetMember("text", &value) && value.IsString() ? value.GetString() : "";
	}

	void Fill(Value& a_graphics, const std::vector<Text::Step>& a_steps, std::uint32_t a_color, double a_offset)
	{
		a_graphics.Invoke("beginFill", std::array<Value, 2>{ Value(a_color), Value(1.0) });
		for (const auto& step : a_steps) {
			const auto& at = step.points;
			if (step.kind == Font::Q) {
				a_graphics.Invoke("curveTo", std::array<Value, 4>{ Value(at[0] + a_offset), Value(at[1] + a_offset), Value(at[2] + a_offset), Value(at[3] + a_offset) });
			} else if (step.kind != Font::Z) {
				a_graphics.Invoke(step.kind == Font::M ? "moveTo" : "lineTo", std::array<Value, 2>{ Value(at[0] + a_offset), Value(at[1] + a_offset) });
			}
		}
		a_graphics.Invoke("endFill");
	}

	// White on a hard black shadow. The game multiplies each part of the HUD by its color, so black stays black.
	void DrawWithShadow(Value& a_graphics, const std::vector<Text::Step>& a_steps)
	{
		Fill(a_graphics, a_steps, 0x000000u, 1.4);
		Fill(a_graphics, a_steps, 0xFFFFFFu, 0.0);
	}

	std::vector<Text::Step> Box(double a_left, double a_top, double a_right, double a_bottom)
	{
		return { { Font::M, { a_left, a_top } }, { Font::L, { a_right, a_top } }, { Font::L, { a_right, a_bottom } }, { Font::L, { a_left, a_bottom } }, { Font::Z } };
	}

	// The ammo counter: the game keeps filling in its text fields, which this hides and draws again. The drawings of
	// Magazines and Select Fire follow the same fields, so moving a field moves those too.
	class Counter
	{
	public:
		// False if it can't be shown, so that it isn't tried again on this HUD.
		bool Update(RE::HUDMenu& a_menu)
		{
			auto* const clip = AmmoCounter::Find(a_menu);
			Value       rounds;
			Value       reserve;
			Value       line;
			if (!clip || !clip->IsObject() || !a_menu.uiMovie || !Child(*clip, "ClipCount_tf", rounds) || !Child(*clip, "ReserveCount_tf", reserve)) {
				REX::ERROR("the HUD has no ammo counter as expected, so it keeps its look");
				return false;
			}
			Value drawing;
			if (!Child(*clip, DRAWING, drawing)) {
				if (!Add(a_menu, *clip, drawing)) {
					REX::ERROR("could not draw on the ammo counter, so it keeps its look");
					return false;
				}
				shown = {};
				movedTo = NAN;
				REX::INFO("the ammo counter has our look");
			}

			// A HUD layout can move the field at any time. Anything but our own last value is a new place.
			if (const double x = Number(rounds, "x", 0.0); std::isnan(movedTo) || std::abs(x - movedTo) > 0.06) {
				roundsX = x;
			}

			Look look;
			look.rounds = Text::Count(Words(rounds));
			look.reserve = Visible(reserve) ? Text::Count(Words(reserve)) : "";
			look.name = settings.ammoName ? AmmoName() : "";
			look.right = roundsX + FIELD_WIDTH;
			look.roundsY = Number(rounds, "y", 0.0);
			look.reserveX = Number(reserve, "x", 0.0);
			look.reserveY = Number(reserve, "y", 0.0);

			// Select Fire's marks end 5 left of the field and get wider with each mode.
			if (Value selector; Child(*clip, "ironManFireModes", selector) && Visible(selector)) {
				look.selectorWidth = Number(selector, "width", 0.0);
			}

			for (auto* field : { &rounds, &reserve }) {
				field->SetMember("alpha", 0.0);
			}
			if (Child(*clip, "AmmoLineInstance", line)) {
				line.SetMember("alpha", 0.0);
			}

			if (look != shown) {
				shown = look;
				if (!Draw(look, rounds, drawing, *clip)) {
					REX::ERROR("could not draw the ammo counter");
					return false;
				}
			}

			// The name isn't in the clip, so it doesn't follow it by itself.
			if (Value name; Child(*clip, NAME, name)) {
				for (const auto* member : { "x", "y", "scaleX", "scaleY", "alpha", "visible" }) {
					if (Value value; clip->GetMember(member, &value)) {
						name.SetMember(member, value);
					}
				}
			}
			return true;
		}

	private:
		static constexpr const char* DRAWING{ "ironManCounter" };
		static constexpr const char* NAME{ "ironManAmmoName" };

		static constexpr double FIELD_WIDTH{ 50.0 };
		static constexpr double ROUNDS_SIZE{ 44.0 };
		static constexpr double RESERVE_SIZE{ 24.0 };
		static constexpr double NAME_SIZE{ 15.0 };

		struct Look
		{
			std::string rounds;
			std::string reserve;
			std::string name;
			double      right{ 0.0 };
			double      roundsY{ 0.0 };
			double      reserveX{ 0.0 };
			double      reserveY{ 0.0 };
			double      selectorWidth{ 0.0 };

			bool operator==(const Look&) const = default;
		};

		static bool Child(const Value& a_object, const char* a_name, Value& a_child)
		{
			return a_object.GetMember(a_name, &a_child) && a_child.IsObject();
		}

		static bool Sprite(Scaleform::GFx::Movie& a_movie, Value& a_parent, Value& a_clip, const char* a_name, Value& a_sprite)
		{
			a_movie.CreateObject(&a_sprite, "flash.display.Sprite");
			return a_sprite.IsObject() && a_parent.Invoke("addChild", std::array<Value, 1>{ a_sprite }) && a_clip.SetMember(a_name, a_sprite);
		}

		// The game copies the area of each part of the HUD to the screen in that part's color. So the name, which is
		// white, is a part of its own next to the counter.
		static bool Add(RE::HUDMenu& a_menu, Value& a_clip, Value& a_drawing)
		{
			if (!Sprite(*a_menu.uiMovie, a_clip, a_clip, DRAWING, a_drawing)) {
				return false;
			}
			Value parent;
			Value name;
			if (!settings.ammoName) {
				return true;
			}
			if (!Child(a_clip, "parent", parent) || !Sprite(*a_menu.uiMovie, parent, a_clip, NAME, name)) {
				REX::ERROR("could not add the ammo name");
				return true;
			}
			// Never freed: the game keeps the pointer for as long as the HUD lives, and once the HUD is gone the object
			// inside can't be let go safely. The game makes a new HUD each time a save loads, so
			// this leaves a few hundred bytes behind each time.
			auto* const part = new RE::BSGFxShaderFXTarget(name);
			if (const auto source = RE::ApplyColorUpdateEvent::GetEventSource()) {
				source->UnregisterSink(part);  // white, whatever color the HUD has
			}
			part->CreateAndSetFiltersToColor(242, 242, 238, 1.0f);
			a_menu.shaderFXObjects.push_back(part);
			return true;
		}

		bool Draw(const Look& a_look, Value& a_rounds, const Value& a_drawing, const Value& a_clip)
		{
			Value graphics;
			if (!Child(a_drawing, "graphics", graphics)) {
				return false;
			}
			graphics.Invoke("clear");

			const double left = a_look.right - Text::Width(a_look.rounds, ROUNDS_SIZE);
			if (!a_look.rounds.empty()) {
				DrawWithShadow(graphics, Text::Outline(a_look.rounds, ROUNDS_SIZE, left, a_look.roundsY + 33.0));
			}
			// Select Fire puts its selector 5 left of the field.
			movedTo = std::min(roundsX, left - 5.0);
			a_rounds.SetMember("x", movedTo);

			// Magazines hides the field when it draws magazines there.
			double       nameRight = a_look.reserveX - 5.0;
			const double middle = a_look.reserveY + 21.0;
			if (!a_look.reserve.empty()) {
				const double reserveLeft = a_look.right - Text::Width(a_look.reserve, RESERVE_SIZE);
				DrawWithShadow(graphics, Text::Outline(a_look.reserve, RESERVE_SIZE, reserveLeft, middle + Middle(RESERVE_SIZE)));
				nameRight = reserveLeft - 8.0;
			}
			const double nameLeft = nameRight - Text::Width(a_look.name, NAME_SIZE);

			// over the full width of what is above and below it, and a little past the selector
			const double lineLeft = std::min({ movedTo - (a_look.selectorWidth > 0.0 ? 7.0 + a_look.selectorWidth : 0.0), a_look.reserveX, a_look.name.empty() ? a_look.reserveX : nameLeft });
			DrawWithShadow(graphics, Box(lineLeft, a_look.reserveY - 1.0, a_look.right, a_look.reserveY + 1.0));

			if (Value name; Child(a_clip, NAME, name) && Child(name, "graphics", graphics)) {
				graphics.Invoke("clear");
				DrawWithShadow(graphics, Text::Outline(a_look.name, NAME_SIZE, nameLeft, middle + Middle(NAME_SIZE)));
			}
			return true;
		}

		// From the middle of a line of capitals to the line they stand on.
		static double Middle(double a_size) { return a_size * Font::CAP_HEIGHT / Font::UNITS / 2.0; }

		Look   shown;
		double roundsX{ 0.0 };   // of the field, where the interface files or a HUD layout put it
		double movedTo{ NAN };  // where this put it
	};

	// Runs each time the HUD updates, on the thread that may touch it.
	struct AdvanceMovie
	{
		static void Hook(RE::HUDMenu* a_menu, float a_seconds, std::uint64_t a_time)
		{
			original(a_menu, a_seconds, a_time);

			static Counter     counter;
			static const void* movie{ nullptr };
			static bool        failed{ false };

			if (movie != a_menu->uiMovie.get()) {
				movie = a_menu->uiMovie.get();
				failed = false;
			}
			if (!failed) {
				failed = !counter.Update(*a_menu);
			}
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	bool ReadSwitch(const char* a_name)
	{
		return REX::W32::GetPrivateProfileIntA("AmmoCounter", a_name, 1, ".\\Data\\F4SE\\Plugins\\FieldHUD.ini") != 0;
	}

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		if (a_message->type == F4SE::MessagingInterface::kPostLoad) {
			REL::Relocation<std::uintptr_t> vtable{ RE::HUDMenu::VTABLE[0] };
			AdvanceMovie::original = vtable.write_vfunc(4, AdvanceMovie::Hook);
			if (settings.ammoName) {
				REL::Relocation<std::uintptr_t> player{ RE::PlayerCharacter::VTABLE[0] };
				PlayerUpdate::original = player.write_vfunc(0xCF, PlayerUpdate::Hook);
			}
		}
	}
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "FieldHUD";
	a_info->version = 1;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se);
	settings.enabled = ReadSwitch("bEnabled");
	settings.ammoName = ReadSwitch("bAmmoName");
	if (!settings.enabled) {
		REX::INFO("the ammo counter is switched off in FieldHUD.ini");
		return true;
	}
	return F4SE::GetMessagingInterface()->RegisterListener(OnMessage);
}
