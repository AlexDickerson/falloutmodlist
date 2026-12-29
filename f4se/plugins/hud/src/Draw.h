#pragma once

#include "Text.h"

#include <array>
#include <string>
#include <vector>

// Drawing on the game's HUD. Use it only from HUDMenu::AdvanceMovie, which runs on the thread that may touch the HUD.
namespace Draw
{
	using Scaleform::GFx::Value;

	inline double Number(const Value& a_object, const char* a_name, double a_default)
	{
		Value value;
		if (!a_object.GetMember(a_name, &value)) {
			return a_default;
		}
		// whole numbers, such as numChildren, have types of their own
		return value.IsNumber() ? value.GetNumber() : value.IsInt() ? value.GetInt() : value.IsUInt() ? value.GetUInt() : a_default;
	}

	inline bool Visible(const Value& a_object)
	{
		Value value;
		return !a_object.GetMember("visible", &value) || !value.IsBoolean() || value.GetBoolean();
	}

	inline std::string Words(const Value& a_field)
	{
		Value value;
		return a_field.GetMember("text", &value) && value.IsString() ? value.GetString() : "";
	}

	inline void Fill(Value& a_graphics, const std::vector<Text::Step>& a_steps, std::uint32_t a_color, double a_offset = 0.0, double a_alpha = 1.0)
	{
		a_graphics.Invoke("beginFill", std::array<Value, 2>{ Value(a_color), Value(a_alpha) });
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

	// Words and lines in white, which the game turns into the color of their part of the HUD.
	inline void DrawWhite(Value& a_graphics, const std::vector<Text::Step>& a_steps, double a_alpha = 1.0)
	{
		Fill(a_graphics, a_steps, 0xFFFFFFu, 0.0, a_alpha);
	}

	inline bool Child(const Value& a_object, const char* a_name, Value& a_child)
	{
		return a_object.GetMember(a_name, &a_child) && a_child.IsObject();
	}

	// From the middle of a line of capitals to the line they stand on.
	inline double Middle(double a_size) { return a_size * Font::CAP_HEIGHT / Font::UNITS / 2.0; }

	// The game's own object for a part of the HUD. It leads to the clip wherever the interface has put it.
	inline RE::HUDComponentBase* Find(const RE::HUDMenu& a_menu, REL::ID a_vtable)
	{
		const auto vtable = a_vtable.address();
		for (const auto& part : a_menu.hudObjects) {
			if (part && *reinterpret_cast<const std::uintptr_t*>(part.get()) == vtable) {
				return part.get();
			}
		}
		return nullptr;
	}

	// The game turns what is hostile or belongs to somebody red by giving a target in the part its warning color.
	inline const RE::BSGFxShaderFXTarget* Warning(const RE::BSGFxShaderFXTarget& a_target)
	{
		if (a_target.HUDColorType.get() == RE::HUDColorTypes::kWarningColor) {
			return &a_target;
		}
		for (const auto* const child : a_target.shaderFXObjects) {
			if (child) {
				if (const auto* const warning = Warning(*child)) {
					return warning;
				}
			}
		}
		return nullptr;
	}

	// Gives a drawing of ours the color of a part of the game's. Only the color: the game's part can carry a
	// background box of its own, which would come with the rest.
	inline void CopyColor(RE::BSGFxShaderFXTarget& a_to, const RE::BSGFxShaderFXTarget& a_from)
	{
		const auto* const warning = Warning(a_from);
		const auto&       source = warning ? warning->shaderFX : a_from.shaderFX;
		a_to.shaderFX.colorMultipliers = source.colorMultipliers;
		a_to.shaderFX.colorBrightness = source.colorBrightness;
	}

	// Adds an empty drawing to a_parent. a_owner remembers it under a_name, so a new HUD is noticed by its absence.
	inline bool AddSprite(Scaleform::GFx::Movie& a_movie, Value& a_parent, Value& a_owner, const char* a_name, Value& a_sprite)
	{
		a_movie.CreateObject(&a_sprite, "flash.display.Sprite");
		return a_sprite.IsObject() && a_parent.Invoke("addChild", std::array<Value, 1>{ a_sprite }) && a_owner.SetMember(a_name, a_sprite);
	}

	// The game copies the area of each part of the HUD to the screen in that part's color. This makes a drawing such a
	// part, with a color of its own. It must be outside every other part's clip.
	inline RE::BSGFxShaderFXTarget* AddPart(RE::HUDMenu& a_menu, const Value& a_sprite, std::uint8_t a_red, std::uint8_t a_green, std::uint8_t a_blue)
	{
		// Never freed: the game keeps the pointer for as long as the HUD lives, and once the HUD is gone the object
		// inside can't be let go safely. The game makes a new HUD each time a save loads, so this leaves a few hundred
		// bytes behind each time.
		auto* const part = new RE::BSGFxShaderFXTarget(a_sprite);
		if (const auto source = RE::ApplyColorUpdateEvent::GetEventSource()) {
			source->UnregisterSink(part);  // it would still be called after its HUD is gone
		}
		part->CreateAndSetFiltersToColor(a_red, a_green, a_blue, 1.0f);
		a_menu.shaderFXObjects.push_back(part);
		return part;
	}
}
