// Two faults in gun mods' reload animations, put right in the clip's list of triggers:
// - A reload fills the gun when its animation reaches the event reloadComplete. Some put it at the very end, where the game
//   often leaves the animation before getting there, and the gun stays as it was.
// - HaBCR's shell by shell reload ends at the event reloadEnd. Some put it just after initiateStart, from which on the
//   player can fire, and a shot in between leaves HaBCR thinking the reload goes on. The two change places.
//
// 1.10.163: hkbClipGenerator::update (0x18AAE20, vfunc 0x8) advances the clip and fires the triggers passed since last time
// (0x18AD040). There a trigger's time counts from the clip's start, or from its end with m_relativeToEndOfClip, and its
// event id is the graph's own: context + 0x10 is that hkbBehaviorGraph. So a time changed before update runs is the time
// that counts.

#include "Fixes.h"
#include "ReloadTime.h"

#include <mutex>

namespace
{
	bool lateComplete{ false };  // which of the two are on
	bool earlyEnd{ false };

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
		return whole - a_clip.m_cropStartAmountLocalTime - a_clip.m_cropEndAmountLocalTime;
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
			if (!triggers || !a_context || a_clip.m_mode != 0) {  // single play only
				return;
			}
			const RE::hkbBehaviorGraph* graph = *reinterpret_cast<RE::hkbBehaviorGraph**>(static_cast<std::byte*>(a_context) + 0x10);
			const auto                  length = Length(a_clip);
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

		static void SwapEnd(const RE::hkbClipGenerator& a_clip, const RE::hkbBehaviorGraph* a_graph, Triggers& a_triggers, float a_length)
		{
			if (a_length <= 0.0f) {
				return;
			}
			RE::hkbClipTrigger* start{ nullptr };
			RE::hkbClipTrigger* end{ nullptr };
			for (auto& trigger : a_triggers.list) {
				if (trigger.m_acyclic) {
					continue;
				}
				const auto name = EventName(a_graph, trigger.m_event.m_id);
				if (ReloadTime::Is(name, "initiatestart")) {
					start = &trigger;
				} else if (ReloadTime::Is(name, "reloadend")) {
					end = &trigger;
				}
			}
			const auto swap = [&] {
				return ReloadTime::Swap(ReloadTime::At(start->m_localTime, start->m_relativeToEndOfClip, a_length),
					static_cast<std::size_t>(start - a_triggers.list.begin()),
					ReloadTime::At(end->m_localTime, end->m_relativeToEndOfClip, a_length),
					static_cast<std::size_t>(end - a_triggers.list.begin()));
			};
			if (!start || !end || !swap()) {
				return;
			}
			// Animation threads can share a list, and two swaps would undo each other.
			static std::mutex          lock;
			const std::scoped_lock     guard{ lock };
			const auto                 name = EventName(a_graph, start->m_event.m_id);
			if (ReloadTime::Is(name, "initiatestart") && swap()) {
				std::swap(start->m_event, end->m_event);
				const auto clip = a_clip.m_animationName.data();
				REX::INFO("{}: reloadEnd now comes before initiateStart", clip ? clip : "?");
			}
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// Both fixes share the one hook.
	bool Install()
	{
		static bool installed = false;
		if (!std::exchange(installed, true)) {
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
}
