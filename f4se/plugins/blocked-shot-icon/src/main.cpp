#include "Verdict.h"

#include <DamageThresholdAPI.h>
#include <Startup.h>

#include <algorithm>
#include <array>
#include <atomic>
#include <charconv>
#include <cstring>
#include <mutex>
#include <span>
#include <utility>

namespace
{
	using Scaleform::GFx::Value;

	struct Settings
	{
		float blockedShare{ 0.10f };
		float seconds{ 3.0f };
		float x{ 112.0f };
		float y{ 0.0f };
		float height{ 14.0f };
	} settings;  // only the HUD's thread uses it once the game runs

	std::atomic<bool> readSettings{ false };  // set when a save loads, so changes don't need a restart

	// The player's hits since the last frame, on the enemy hit last.
	std::mutex    hitLock;
	std::uint32_t hitTarget{ 0 };  // an actor handle, 0 for none
	Hits          hits;

	// Runs on the game's worker threads.
	void OnHit(const DamageThreshold::Result& a_result)
	{
		if (a_result.hit->aggressor.get().get() != RE::PlayerCharacter::GetSingleton()) {
			return;
		}
		auto       handle = a_result.hit->target;  // a copy, because get_handle isn't const
		const auto target = handle.get_handle();

		std::lock_guard guard(hitLock);
		if (hitTarget != target) {
			hitTarget = target;
			hits = {};
		}
		for (const auto& outcome : std::span(a_result.outcomes, a_result.count)) {
			hits.damage += outcome.damage;
			hits.dealt += outcome.dealt;
			hits.threshold += outcome.threshold;
			hits.metThreshold += outcome.metThreshold;
		}
		hits.minimumShare = a_result.minimumShare;
	}

	// The enemy whose health bar is up, as an actor handle, or 0.
	std::uint32_t EnemyOnBar()
	{
		// From the 1.10.163 disassembly: UpdateDataModels passes this object on, and at 0x5C0 it holds the part that
		// picks the enemy (function 1362442). That part keeps an optional handle at 0x98, with its flag at 0x9C.
		static const REL::Relocation<const std::byte* const*> models{ REL::ID(910584) };
		const auto*                                            model = *models;
		if (!model || !*reinterpret_cast<const bool*>(model + 0x5C0 + 0x9C)) {
			return 0;
		}
		return *reinterpret_cast<const std::uint32_t*>(model + 0x5C0 + 0x98);
	}

	constexpr const char* ICONS_NAME = "ironManBlockedShot";

	// Shapes are drawn in white around 0,0, because the HUD tints everything on the bar in its own color.
	using Points = std::span<const std::array<double, 2>>;

	void Draw(Value& a_graphics, Points a_points)
	{
		const std::array<Value, 2> fill{ Value(0xFFFFFFu), Value(1.0) };
		a_graphics.Invoke("beginFill", fill);
		for (std::size_t i = 0; i < a_points.size(); ++i) {
			const std::array<Value, 2> point{ Value(a_points[i][0]), Value(a_points[i][1]) };
			a_graphics.Invoke(i == 0 ? "moveTo" : "lineTo", point);
		}
		a_graphics.Invoke("endFill");
	}

	bool AddShape(Scaleform::GFx::Movie& a_movie, Value& a_parent, const char* a_name, std::initializer_list<Points> a_parts)
	{
		Value shape;
		Value graphics;
		a_movie.CreateObject(&shape, "flash.display.Sprite");
		if (!shape.IsObject() || !shape.GetMember("graphics", &graphics) || !graphics.IsObject()) {
			return false;
		}
		for (const auto part : a_parts) {
			Draw(graphics, part);
		}
		shape.SetMember("visible", false);
		return a_parent.Invoke("addChild", std::array<Value, 1>{ shape }) && a_parent.SetMember(a_name, shape);
	}

	void Place(Value& a_icons)
	{
		// MeterBar_mc is 200 by 6 and starts at its own 0,0. The shields are drawn 20 high.
		a_icons.SetMember("x", 100.0 + settings.x);
		a_icons.SetMember("y", 3.0 + settings.y);
		a_icons.SetMember("scaleX", settings.height / 20.0);
		a_icons.SetMember("scaleY", settings.height / 20.0);
	}

	// Adds the icons to the bar as it is loaded. The interface file itself stays as it is, whoever made it.
	bool AddIcons(Scaleform::GFx::Movie& a_movie, Value& a_bar, Value& a_icons)
	{
		static constexpr std::array<std::array<double, 2>, 9> whole{ { { 0, -10 }, { 8, -7 }, { 8, 0 }, { 6, 5 }, { 0, 10 }, { -6, 5 }, { -8, 0 }, { -8, -7 }, { 0, -10 } } };
		// the same shield, split by a crack
		static constexpr std::array<std::array<double, 2>, 9> left{ { { -2, -9.5 }, { -4, -4 }, { 0, -1 }, { -4, 3 }, { -2, 9 }, { -7, 5 }, { -9, 0 }, { -9, -7 }, { -2, -9.5 } } };
		static constexpr std::array<std::array<double, 2>, 9> right{ { { 2, -9.5 }, { 0, -4 }, { 4, -1 }, { 0, 3 }, { 2, 9 }, { 7, 5 }, { 9, 0 }, { 9, -7 }, { 2, -9.5 } } };

		a_movie.CreateObject(&a_icons, "flash.display.MovieClip");  // unlike a Sprite, it accepts new members
		if (!a_icons.IsObject() || !AddShape(a_movie, a_icons, "blocked", { whole }) || !AddShape(a_movie, a_icons, "pierced", { left, right })) {
			return false;
		}

		// The game copies only the areas of a few clips to the screen: the name, MeterBar_mc, Bracket_mc and the skull and
		// legendary icons. Anything else is cut off. The area of MeterBar_mc grows with what is in it, so the icons go there.
		Value meter;
		if (!a_bar.GetMember("MeterBar_mc", &meter) || !meter.IsObject()) {
			return false;
		}
		return meter.Invoke("addChild", std::array<Value, 1>{ a_icons }) && a_bar.SetMember(ICONS_NAME, a_icons);
	}

	// The game's own object for the bar. It leads to the clip wherever the interface has put it.
	Value* FindBar(const RE::HUDMenu& a_menu)
	{
		static const auto vtable = REL::ID(1224018).address();  // HUDEnemyHealthMeter
		for (const auto& part : a_menu.hudObjects) {
			if (part && *reinterpret_cast<const std::uintptr_t*>(part.get()) == vtable) {
				return part.get();
			}
		}
		return nullptr;
	}

	// False if the icon can't be shown, so that it isn't tried again every frame.
	bool Show(const RE::HUDMenu& a_menu, Icon a_icon)
	{
		auto* const bar = FindBar(a_menu);
		if (!bar || !bar->IsObject() || !a_menu.uiMovie) {
			REX::ERROR("the HUD has no enemy health bar, so there is no icon");
			return false;
		}

		Value icons;
		if (!bar->GetMember(ICONS_NAME, &icons) || !icons.IsObject()) {
			if (a_icon == Icon::None) {
				return true;
			}
			if (!AddIcons(*a_menu.uiMovie, *bar, icons)) {
				REX::ERROR("could not add the icon to the enemy health bar");
				return false;
			}
			REX::INFO("added the icon to the enemy health bar");
		}
		Place(icons);
		for (const auto& [name, icon] : { std::pair{ "blocked", Icon::Blocked }, std::pair{ "pierced", Icon::Pierced } }) {
			if (Value shape; icons.GetMember(name, &shape) && shape.IsObject()) {
				shape.SetMember("visible", a_icon == icon);
			}
		}
		return true;
	}

	void ReadSetting(const char* a_name, float& a_value, float a_min, float a_max)
	{
		std::array<char, 32> text{};
		REX::W32::GetPrivateProfileStringA("Icon", a_name, "", text.data(), static_cast<std::uint32_t>(text.size()), ".\\Data\\F4SE\\Plugins\\BlockedShotIcon.ini");
		const auto end = text.data() + std::strlen(text.data());
		if (end == text.data()) {
			return;
		}
		float      value = 0.0f;
		const auto result = std::from_chars(text.data(), end, value);
		if (result.ec != std::errc{} || result.ptr != end || !(value >= a_min && value <= a_max)) {
			REX::WARN("{} must be a number from {} to {}, so it stays at {}", a_name, a_min, a_max, a_value);
			return;
		}
		a_value = value;
	}

	void ReadSettings()
	{
		ReadSetting("fBlockedShare", settings.blockedShare, 0.0f, 1.0f);
		ReadSetting("fSeconds", settings.seconds, 0.1f, 60.0f);
		ReadSetting("fX", settings.x, -2000.0f, 2000.0f);
		ReadSetting("fY", settings.y, -2000.0f, 2000.0f);
		ReadSetting("fHeight", settings.height, 1.0f, 200.0f);
	}

	// Runs each time the HUD updates, on the thread that may touch it.
	struct AdvanceMovie
	{
		static void Hook(RE::HUDMenu* a_menu, float a_seconds, std::uint64_t a_time)
		{
			original(a_menu, a_seconds, a_time);

			static std::uint32_t target{ 0 };
			static Icon          icon{ Icon::None };
			static float         left{ 0.0f };
			static Hits          last;
			static Icon          shown{ Icon::None };
			static const void*   movie{ nullptr };
			static bool          failed{ false };

			if (movie != a_menu->uiMovie.get()) {  // a new HUD starts without icons
				movie = a_menu->uiMovie.get();
				shown = Icon::None;
				failed = false;
			}

			if (readSettings.exchange(false)) {
				ReadSettings();
			}

			{
				std::lock_guard guard(hitLock);
				if (hitTarget != 0) {
					target = std::exchange(hitTarget, 0);
					icon = hits.Verdict(settings.blockedShare);
					left = settings.seconds;
					last = std::exchange(hits, {});
				}
			}
			left = std::max(0.0f, left - a_seconds);

			const auto wanted = left > 0.0f && icon != Icon::None && EnemyOnBar() == target ? icon : Icon::None;
			if (wanted != shown && !failed) {
				failed = !Show(*a_menu, wanted);
				shown = wanted;
				if (wanted != Icon::None && !failed) {
					REX::INFO("{}: {:.1f} of {:.1f} got through, armor {:.1f}, {:.1f} after piercing", wanted == Icon::Blocked ? "blocked" : "pierced", last.dealt, last.damage, last.threshold, last.metThreshold);
				}
			}
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		if (a_message->type == F4SE::MessagingInterface::kPostLoadGame) {
			readSettings = true;
		}
		if (a_message->type != F4SE::MessagingInterface::kPostLoad) {
			return;
		}
		const auto* api = DamageThreshold::Request();
		if (!api || !api->AddObserver(OnHit)) {
			REX::ERROR("Damage Threshold is missing or too old, so there is no icon");
			return;
		}
		REL::Relocation<std::uintptr_t> vtable{ RE::HUDMenu::VTABLE[0] };
		AdvanceMovie::original = vtable.write_vfunc(4, AdvanceMovie::Hook);
		REX::INFO("connected to Damage Threshold; blocked means at most {} got through", settings.blockedShare);
	}
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "BlockedShotIcon";
	a_info->version = 2;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se);
	ReadSettings();
	return F4SE::GetMessagingInterface()->RegisterListener(OnMessage);
}
