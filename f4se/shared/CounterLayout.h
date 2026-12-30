#pragma once

namespace AmmoCounter
{
	// Decides when a drawing has to be brought up to date.
	template <class State>
	class LayoutRefresh
	{
	public:
		// Call it on every update of the HUD. Calls a_show(redraw) when a_wanted changed, for a new HUD, and
		// twice a second, because the layout can change at any time. Stops for this HUD once a_show fails.
		template <class F>
		void Update(const void* a_movie, float a_seconds, const State& a_wanted, F&& a_show)
		{
			// A replacement at the same address still gets its missing sprite drawn by Show on the next layout check.
			const bool newMovie = movie != a_movie;
			if (newMovie) {
				movie = a_movie;
				failed = false;
			}
			if (failed) {
				return;
			}
			const bool changed = newMovie || a_wanted != shown;
			age += a_seconds;
			if (!changed && age < 0.5f) {
				return;
			}
			age = 0.0f;
			failed = !a_show(changed);
			shown = a_wanted;
		}

	private:
		State       shown{};
		float       age{ 0.0f };
		const void* movie{ nullptr };
		bool        failed{ false };
	};
}
