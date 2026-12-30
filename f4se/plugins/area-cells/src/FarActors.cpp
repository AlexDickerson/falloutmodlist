#include "FarActors.h"

namespace
{
	// The standard grid of 5 cells reaches 2.5 cells from the player.
	constexpr std::array<float, 3> DISTANCES{ 0.0f, 2.5f * 4096.0f, 1.5f * 4096.0f };
	constexpr float                 BAND{ 512.0f };  // so that nobody at the edge flickers
	constexpr auto                  PAUSE{ std::chrono::milliseconds(100) };

	std::size_t                             chosen{ 0 };
	std::unordered_set<RE::TESFormID>       hidden;  // only those are shown again: the game hides some itself
	std::size_t                             counted{ 0 };
	std::chrono::steady_clock::time_point   last{};
}

namespace FarActors
{
	void Frame(bool a_on)
	{
		const auto distance = a_on ? DISTANCES[chosen] : 0.0f;
		const auto now = std::chrono::steady_clock::now();
		if (now - last < PAUSE || (distance == 0.0f && hidden.empty())) {
			return;
		}
		last = now;
		const auto lists = RE::ProcessLists::GetSingleton();
		const auto player = RE::PlayerCharacter::GetSingleton();
		if (!lists || !player) {
			return;
		}
		const auto                        from = player->GetPosition();
		std::unordered_set<RE::TESFormID> still;
		counted = 0;
		lists->ForEachHighActor([&](RE::Actor* a_actor) {
			const auto model = a_actor == player ? nullptr : a_actor->Get3D();
			if (!model) {
				return RE::BSContainer::ForEachResult::kContinue;
			}
			++counted;
			const auto id = a_actor->GetFormID();
			const bool ours = hidden.contains(id);
			const auto offset = a_actor->GetPosition() - from;
			const auto away = std::sqrt(offset.x * offset.x + offset.y * offset.y + offset.z * offset.z);
			if (distance != 0.0f && away > (ours ? distance - BAND : distance)) {
				if (ours || !model->GetAppCulled()) {
					if (!model->GetAppCulled()) {
						model->SetAppCulled(true);
					}
					still.insert(id);
				}
			} else if (ours) {
				model->SetAppCulled(false);
			}
			return RE::BSContainer::ForEachResult::kContinue;
		});
		hidden = std::move(still);  // who isn't in the list any more has no model to show again
	}

	float NextDistance()
	{
		chosen = (chosen + 1) % DISTANCES.size();
		return DISTANCES[chosen];
	}

	std::string Status()
	{
		return std::format("far people: hidden past {:.0f}, {} of {} hidden", DISTANCES[chosen], hidden.size(), counted);
	}
}
