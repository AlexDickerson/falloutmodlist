// Faults in gun mods' reload animations, put right in the clip's list of triggers:
// - A reload fills the gun when its animation reaches the event reloadComplete. Some put it at the very end, where the game
//   often leaves the animation before getting there, and the gun stays as it was.
// - HaBCR's shell by shell reload ends at the event reloadEnd. Some put it just after initiateStart, from which on the
//   player can fire, and a shot in between leaves HaBCR thinking the reload goes on. The two change places.
// - One gun's shell by shell reload counts its last shell late, during the pump, so a shot before then leaves it out.
//   That reloadComplete moves to right after the one before (see ReloadTime::LastShell).
//
// 1.10.163: hkbClipGenerator::update (0x18AAE20, vfunc 0x8) advances the clip and fires the triggers passed since last time
// (0x18AD040). There a trigger's time counts from the clip's start, or from its end with m_relativeToEndOfClip, and its
// event id is the graph's own: context + 0x10 is that hkbBehaviorGraph. So a time changed before update runs is the time
// that counts.

#include "EngineCalculations.h"
#include "Fixes.h"
#include "ReloadTime.h"
#include "Settings.h"

#include <mutex>

namespace
{
	bool lateComplete{ false };  // which of the two are on
	bool earlyEnd{ false };
	bool lastShell{ false };
	bool listEvents{ false };  // [Debug] bReloadLog

	// hkbClipTriggerArray, which CommonLibF4 only declares.
	struct Triggers
	{
		std::byte                       base[0x10];
		RE::hkArray<RE::hkbClipTrigger> list;
	};
	static_assert(offsetof(Triggers, list) == 0x10);

	std::string_view EventName(const RE::hkbBehaviorGraph* a_graph, std::int32_t a_id)
	{
		const auto data = a_graph ? a_graph->m_data : nullptr;
		const auto strings = data ? data->m_stringData : nullptr;
		if (!strings || a_id < 0 || a_id >= strings->m_eventNames.size()) {
			return {};
		}
		const auto name = strings->m_eventNames[a_id].data();
		return name ? name : "";
	}

	// The length the clip plays: control + 0x38 is its hkaAnimationBinding, binding + 0x18 the animation, and
	// hkaAnimation + 0x14 the duration, less what the clip crops off. 0 if any is missing.
	float Length(const RE::hkbClipGenerator& a_clip)
	{
		const auto at = [](const void* a_from, std::size_t a_offset) {
			return a_from ? *reinterpret_cast<const std::byte* const*>(static_cast<const std::byte*>(a_from) + a_offset) : nullptr;
		};
		const auto animation = at(at(a_clip.m_animationControl, 0x38), 0x18);
		if (!animation) {
			return 0.0f;
		}
		const auto whole = *reinterpret_cast<const float*>(animation + 0x14);
		return EngineCalculations::ClipLength(whole, a_clip.m_cropStartAmountLocalTime, a_clip.m_cropEndAmountLocalTime);
	}

	// For finding out why a fix passes an animation by: each reload clip's events as the game holds them, once per list.
	void List(const RE::hkbClipGenerator& a_clip, const RE::hkbBehaviorGraph* a_graph, const Triggers& a_triggers, float a_length)
	{
		const std::string_view clip{ a_clip.m_animationName.data() ? a_clip.m_animationName.data() : "?" };
		const auto             contains = [](std::string_view a_text, std::string_view a_part) {
            const auto lower = [](char a_c) { return a_c >= 'A' && a_c <= 'Z' ? static_cast<char>(a_c + 32) : a_c; };
            return !std::ranges::search(a_text, a_part, {}, lower, lower).empty();
		};
		if (!contains(clip, "reload")) {
			return;
		}
		static std::mutex                                        lock;
		static std::vector<std::pair<const Triggers*, std::int32_t>> listed;
		const std::scoped_lock                                   guard{ lock };
		const std::pair                                          key{ &a_triggers, a_triggers.list.size() };
		if (listed.size() >= 500 || std::ranges::find(listed, key) != listed.end()) {
			return;
		}
		listed.push_back(key);
		REX::INFO("{}: mode {}, {:.3f} s, {} events, list {}", clip, static_cast<int>(a_clip.m_mode), a_length, key.second,
			static_cast<const void*>(&a_triggers));
		for (const auto& trigger : a_triggers.list) {
			REX::INFO("    {} at {:.3f}{}{}{}", EventName(a_graph, trigger.m_event.m_id), trigger.m_localTime,
				trigger.m_relativeToEndOfClip ? " from the end" : "", trigger.m_acyclic ? ", acyclic" : "",
				trigger.m_isAnnotation ? ", annotation" : "");
		}
	}

	struct Update
	{
		static void Hook(RE::hkbClipGenerator* a_clip, void* a_context, float a_delta)
		{
			Check(*a_clip, a_context);
			original(a_clip, a_context, a_delta);
		}

		static void Check(const RE::hkbClipGenerator& a_clip, void* a_context)
		{
			const auto triggers = reinterpret_cast<Triggers*>(a_clip.m_triggers);
			if (!triggers || !a_context) {
				return;
			}
			const RE::hkbBehaviorGraph* graph = *reinterpret_cast<RE::hkbBehaviorGraph**>(static_cast<std::byte*>(a_context) + 0x10);
			const auto                  length = Length(a_clip);
			if (listEvents) {
				List(a_clip, graph, *triggers, length);
			}
			if (a_clip.m_mode != 0) {  // the fixes are for single play only
				return;
			}
			if (lastShell) {
				MoveLastShell(a_clip, graph, *triggers, length);
			}
			if (earlyEnd) {
				SwapEnd(a_clip, graph, *triggers, length);
			}
			if (!lateComplete) {
				return;
			}
			for (auto& trigger : triggers->list) {
				const auto to = ReloadTime::Move(trigger.m_localTime, trigger.m_relativeToEndOfClip, length);
				if (to && !trigger.m_acyclic && ReloadTime::Is(EventName(graph, trigger.m_event.m_id), "reloadcomplete")) {
					trigger.m_localTime = *to;
					const auto name = a_clip.m_animationName.data();
					REX::INFO("{}: reloadComplete was at the end of {:.3f} s, now {} s before it", name ? name : "?", length, ReloadTime::LEAD);
				}
			}
		}

		static void MoveLastShell(const RE::hkbClipGenerator& a_clip, const RE::hkbBehaviorGraph* a_graph, Triggers& a_triggers, float a_length)
		{
			// The length first: this runs for every clip on every update.
			if (std::abs(a_length - ReloadTime::LAST_SHELL_LENGTH) >= 0.002f) {
				return;
			}
			std::array<float, ReloadTime::LAST_SHELL_COUNTS.size()> counts{};
			RE::hkbClipTrigger*                                     last = nullptr;
			std::size_t                                             found = 0;
			for (auto& trigger : a_triggers.list) {
				if (trigger.m_acyclic || !ReloadTime::Is(EventName(a_graph, trigger.m_event.m_id), "reloadcomplete")) {
					continue;
				}
				if (found == counts.size()) {
					return;  // more than this clip has
				}
				counts[found++] = ReloadTime::At(trigger.m_localTime, trigger.m_relativeToEndOfClip, a_length);
				last = &trigger;
			}
			const auto to = ReloadTime::LastShell(std::span{ counts.data(), found }, a_length);
			if (!to) {
				return;
			}
			last->m_localTime = last->m_relativeToEndOfClip ? *to - a_length : *to;
			const auto name = a_clip.m_animationName.data();
			REX::INFO("{}: the last shell now counts at {} s", name ? name : "?", *to);
		}

		static void SwapEnd(const RE::hkbClipGenerator& a_clip, const RE::hkbBehaviorGraph* a_graph, Triggers& a_triggers, float a_length)
		{
			if (a_length <= 0.0f) {
				return;
			}
			const auto named = [a_graph](const RE::hkbClipTrigger& a_trigger, std::string_view a_name) {
				return !a_trigger.m_acyclic && ReloadTime::Is(EventName(a_graph, a_trigger.m_event.m_id), a_name);
			};
			const auto index = [&](const RE::hkbClipTrigger& a_trigger) {
				return static_cast<std::size_t>(&a_trigger - a_triggers.list.begin());
			};
			const auto late = [&](const RE::hkbClipTrigger& a_start, const RE::hkbClipTrigger& a_end) {
				return ReloadTime::Swap(ReloadTime::At(a_start.m_localTime, a_start.m_relativeToEndOfClip, a_length), index(a_start),
					ReloadTime::At(a_end.m_localTime, a_end.m_relativeToEndOfClip, a_length), index(a_end));
			};
			// A clip can hold a second reloadEnd at its own end, so each one is looked at, not just the last.
			for (auto& start : a_triggers.list) {
				if (!named(start, "initiatestart")) {
					continue;
				}
				for (auto& end : a_triggers.list) {
					if (!late(start, end) || !named(end, "reloadend")) {
						continue;
					}
					// Animation threads can share a list, and two swaps would undo each other.
					static std::mutex      lock;
					const std::scoped_lock guard{ lock };
					if (named(start, "initiatestart") && named(end, "reloadend")) {
						std::swap(start.m_event, end.m_event);
						const auto clip = a_clip.m_animationName.data();
						REX::INFO("{}: reloadEnd now comes before initiateStart", clip ? clip : "?");
					}
					return;
				}
			}
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// The fixes share the one hook.
	bool Install()
	{
		static bool installed = false;
		if (!std::exchange(installed, true)) {
			listEvents = Settings::Read("Debug", "bReloadLog", 0) != 0;
			REL::Relocation<std::uintptr_t> clips{ RE::hkbClipGenerator::VTABLE[0] };
			Update::original = clips.write_vfunc(0x8, Update::Hook);
		}
		return true;
	}
}

namespace Fixes
{
	bool LateReloadComplete()
	{
		lateComplete = true;
		return Install();
	}

	bool EarlyReloadEnd()
	{
		earlyEnd = true;
		return Install();
	}

	bool LastShellCount()
	{
		lastShell = true;
		return Install();
	}
}
