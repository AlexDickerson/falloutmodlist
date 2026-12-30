#include "FarActors.h"

namespace
{
	// The standard grid of 5 cells reaches 2.5 cells from the player.
	constexpr std::array<float, 3> DISTANCES{ 0.0f, 2.5f * 4096.0f, 1.5f * 4096.0f };
	constexpr float                 BAND{ 512.0f };  // so that nobody at the edge flickers
	constexpr auto                  PAUSE{ std::chrono::milliseconds(100) };

	constexpr std::size_t           COMPARE{ DISTANCES.size() };
	constexpr auto                  TURN{ std::chrono::seconds(2) };
	constexpr auto                  SETTLE{ std::chrono::milliseconds(500) };  // left out after a change
	constexpr std::size_t           TURNS{ 12 };                               // until the log is written

	std::size_t                             chosen{ 0 };  // a distance, or COMPARE
	std::size_t                             turn{ 0 };
	std::chrono::steady_clock::time_point   turnSince{};
	std::chrono::steady_clock::time_point   before{};
	std::array<std::vector<float>, DISTANCES.size()> lengths;
	std::unordered_set<RE::TESFormID>       hidden;  // only those are shown again: the game hides some itself
	std::size_t                             counted{ 0 };
	std::chrono::steady_clock::time_point   last{};

	std::size_t Current() { return chosen == COMPARE ? turn % DISTANCES.size() : chosen; }

	void Tell()
	{
		for (std::size_t i = 0; i < lengths.size(); ++i) {
			auto& all = lengths[i];
			if (!all.empty()) {
				std::ranges::sort(all);
				REX::INFO("far people: hidden past {:.0f}: {} frames, half under {:.1f} ms, 95% under {:.1f} ms", DISTANCES[i], all.size(), all[all.size() / 2], all[all.size() * 19 / 20]);
			}
			all.clear();
		}
	}

	void Compare(std::chrono::steady_clock::time_point a_now)
	{
		const auto length = a_now - before;
		before = a_now;
		if (a_now - turnSince > TURN) {
			turnSince = a_now;
			last = {};
			if (++turn % TURNS == 0) {
				Tell();
			}
		} else if (a_now - turnSince > SETTLE) {
			lengths[Current()].push_back(std::chrono::duration<float, std::milli>(length).count());
		}
	}
}

namespace FarActors
{
	void Frame(bool a_on)
	{
		const auto now = std::chrono::steady_clock::now();
		if (chosen == COMPARE && a_on) {
			Compare(now);
		}
		const auto distance = a_on ? DISTANCES[Current()] : 0.0f;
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

	std::string Next()
	{
		if (chosen == COMPARE) {
			Tell();
		}
		chosen = (chosen + 1) % (COMPARE + 1);
		turn = 0;
		turnSince = before = std::chrono::steady_clock::now();
		return chosen == COMPARE ? "comparing, see the log" : chosen == 0 ? "everybody is drawn" : std::format("people past {:.0f} are not drawn", DISTANCES[chosen]);
	}

	std::string Status()
	{
		return std::format("far people: hidden past {:.0f}, {} of {} hidden", DISTANCES[Current()], hidden.size(), counted);
	}
}
