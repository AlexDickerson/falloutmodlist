#pragma once

#include "Draw.h"

#include <format>

// Writes the compass's clips to the log, to see how the game fills it. Off unless FieldHUD.ini asks for it.
namespace Probe
{
	using Scaleform::GFx::Value;

	inline void Dump(const Value& a_clip, const std::string& a_path, int a_depth, int& a_lines)
	{
		if (a_lines <= 0) {
			return;
		}
		--a_lines;
		const auto at = [&](const char* a_name, double a_default) { return Draw::Number(a_clip, a_name, a_default); };
		REX::INFO(std::format("{} x={:.1f} y={:.1f} w={:.1f} h={:.1f} sx={:.2f} a={:.2f} v={} f={:.0f} '{}'", a_path, at("x", 0), at("y", 0),
			at("width", 0), at("height", 0), at("scaleX", 1), at("alpha", 1), Draw::Visible(a_clip), at("currentFrame", 0), Draw::Words(a_clip)));
		const int count = static_cast<int>(at("numChildren", 0));
		for (int i = 0; a_depth > 0 && i < count; ++i) {
			Value child;
			Value name;
			Value copy{ a_clip };
			if (copy.Invoke("getChildAt", &child, std::array<Value, 1>{ Value(i) }) && child.IsObject()) {
				const bool named = child.GetMember("name", &name) && name.IsString();
				Dump(child, std::format("{}/{}:{}", a_path, i, named ? name.GetString() : "?"), a_depth - 1, a_lines);
			}
		}
	}

	inline void Compass(RE::HUDMenu& a_menu, float a_seconds)
	{
		static const void* movie{ nullptr };
		static float       age{ 0.0f };
		static int         left{ 0 };
		if (movie != a_menu.uiMovie.get()) {
			movie = a_menu.uiMovie.get();
			age = 0.0f;
			left = 6;
		}
		if (left <= 0 || (age += a_seconds) < 10.0f) {
			return;
		}
		age = 0.0f;
		--left;
		Value compass;
		Value root;
		int   lines{ 500 };
		if (a_menu.uiMovie->GetVariable(&compass, "root.BottomCenterGroup_mc.CompassWidget_mc")) {
			Dump(compass, "compass", 6, lines);
		}
		lines = 200;
		if (a_menu.uiMovie->GetVariable(&root, "root")) {
			Dump(root, "root", 2, lines);
		}
	}
}
