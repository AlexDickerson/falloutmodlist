// A reload fills the gun when its animation reaches the event reloadComplete. Some gun mods put it at the very end, where
// the game often leaves the animation before getting there, and the gun stays as it was.
//
// 1.10.163: hkbClipGenerator::update (0x18AAE20, vfunc 0x8) advances the clip and fires the triggers passed since last time
// (0x18AD040). There a trigger's time counts from the clip's start, or from its end with m_relativeToEndOfClip, and its
// event id is the graph's own: context + 0x10 is that hkbBehaviorGraph. So a time changed before update runs is the time
// that counts.

#include "Fixes.h"
#include "ReloadTime.h"

namespace
{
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
			for (auto& trigger : triggers->list) {
				const auto to = ReloadTime::Move(trigger.m_localTime, trigger.m_relativeToEndOfClip, length);
				if (to && !trigger.m_acyclic && ReloadTime::IsReloadComplete(EventName(graph, trigger.m_event.m_id))) {
					trigger.m_localTime = *to;
					const auto name = a_clip.m_animationName.data();
					REX::INFO("{}: reloadComplete was at the end of {:.3f} s, now {} s before it", name ? name : "?", length, ReloadTime::LEAD);
				}
			}
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};
}

namespace Fixes
{
	bool LateReloadComplete()
	{
		REL::Relocation<std::uintptr_t> clips{ RE::hkbClipGenerator::VTABLE[0] };
		Update::original = clips.write_vfunc(0x8, Update::Hook);
		return true;
	}
}
