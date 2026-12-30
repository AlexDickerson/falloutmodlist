#pragma once

#include <algorithm>
#include <array>
#include <cstdint>
#include <map>
#include <optional>

// The reload without a spare magazine: the gun goes down while loose rounds are loaded, comes up again and then reloads
// as always. Knows nothing about the game, so it is tested without it.
class SlowReload
{
public:
	using ID = std::uint32_t;

	enum class Hands
	{
		kDown,
		kMoving,
		kUp
	};

	enum class Do
	{
		kNothing,
		kLower,
		kRaise,
		kReload
	};

	// From raising the gun until a reload starts, which differs a lot between the views. First guesses, replaced by
	// the measured time.
	static constexpr float RAISE_FIRST_PERSON_SECONDS{ 1.9f };
	static constexpr float RAISE_THIRD_PERSON_SECONDS{ 0.5f };
	static constexpr float USUAL_SECONDS{ 3.0f };    // for a gun whose reload wasn't seen yet
	static constexpr float RETRY_SECONDS{ 0.25f };   // the game can refuse a reload right after the gun is up
	static constexpr float PATIENCE_SECONDS{ 3.0f }; // for a gun that doesn't go down, come up or reload

	bool Active() const { return phase != Phase::kIdle; }

	// The gun is down or about to be, so the reload key has nothing to do.
	bool Lowered() const { return phase == Phase::kAsked || phase == Phase::kDown; }

	void Stop() { phase = Phase::kIdle; }

	// Keep completed timing samples, never a measurement spanning two saves.
	void Reset()
	{
		Stop();
		watched.reset();
	}

	// a_times: how many times as long as usual it should take from here until the gun is loaded.
	void Start(ID a_weapon, bool a_empty, float a_times, bool a_thirdPerson = false)
	{
		view = a_thirdPerson;
		weapon = a_weapon;
		phase = Phase::kAsked;
		pause = std::max((a_times - 1.0f) * Usual(a_weapon, a_empty), raise[view]);
		waited = 0.0f;
		wasDown = false;
	}

	float Pause() const { return pause; }

	// Once per frame that isn't paused.
	Do Update(std::optional<ID> a_weapon, Hands a_hands, bool a_reloading, float a_seconds)
	{
		if (phase == Phase::kIdle) {
			return Do::kNothing;
		}
		if (a_weapon != weapon) {
			Stop();
			return Do::kNothing;
		}
		waited += a_seconds;
		switch (phase) {
		case Phase::kAsked:
			phase = Phase::kDown;
			return Do::kLower;
		case Phase::kDown:
			if (a_hands == Hands::kDown) {
				wasDown = true;
			} else if (wasDown) {
				Stop();  // the player drew it, to shoot what is left or to do something else
				return Do::kNothing;
			}
			if (waited >= pause - raise[view] && (wasDown || waited >= PATIENCE_SECONDS)) {
				phase = Phase::kUp;
				waited = 0.0f;
				retry = 0.0f;
				return Do::kRaise;
			}
			return Do::kNothing;
		default:
			if (a_reloading || waited > PATIENCE_SECONDS) {
				if (a_reloading) {
					raise[view] = std::clamp(waited, 0.3f, PATIENCE_SECONDS);  // better known for the next time
				}
				Stop();
				return Do::kNothing;
			}
			retry -= a_seconds;
			if (a_hands == Hands::kUp && retry <= 0.0f) {
				retry = RETRY_SECONDS;
				return Do::kReload;
			}
			return Do::kNothing;
		}
	}

	// How long reloads usually take until the gun is loaded, which depends on the gun, its parts and the player's stats.
	// The reload animation runs on for a while after that, and not equally long every time, so that part doesn't count.
	void Watch(std::optional<ID> a_weapon, bool a_empty, bool a_reloading, float a_seconds)
	{
		if (a_reloading && a_weapon) {
			if (!watched || watched->weapon != *a_weapon) {
				watched = Watched{ *a_weapon, a_empty };
			}
			if (!watched->finished) {
				watched->seconds += a_seconds;
			}
			return;
		}
		if (watched && watched->finished && a_weapon == watched->weapon) {
			usual[watched->weapon][watched->empty] = std::clamp(watched->seconds, 0.5f, 10.0f);
		}
		watched.reset();
	}

	// The gun was filled, so this reload wasn't broken off.
	void Finished()
	{
		if (watched) {
			watched->finished = true;
		}
	}

private:
	enum class Phase
	{
		kIdle,
		kAsked,
		kDown,
		kUp
	};

	struct Watched
	{
		ID    weapon{ 0 };
		bool  empty{ false };
		bool  finished{ false };
		float seconds{ 0.0f };
	};

	float Usual(ID a_weapon, bool a_empty) const
	{
		const auto it = usual.find(a_weapon);
		if (it == usual.end()) {
			return USUAL_SECONDS;
		}
		const auto seconds = it->second[a_empty];
		return seconds > 0.0f ? seconds : it->second[!a_empty];
	}

	std::map<ID, std::array<float, 2>> usual;  // with rounds left and from empty, 0 if not seen
	std::optional<Watched>             watched;
	Phase                              phase{ Phase::kIdle };
	ID                                 weapon{ 0 };
	bool                               wasDown{ false };
	float                              pause{ 0.0f };
	float                              raise[2]{ RAISE_FIRST_PERSON_SECONDS, RAISE_THIRD_PERSON_SECONDS };
	bool                               view{ false };  // in third person
	float                              waited{ 0.0f };
	float                              retry{ 0.0f };
};
