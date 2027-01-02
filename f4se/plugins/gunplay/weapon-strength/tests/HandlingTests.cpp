#include "Handling.h"
#include "Sights.h"

#include <cstdio>

int main()
{
	int        failures = 0;
	const auto check = [&](bool a_ok, const char* a_what) {
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	};
	const auto near = [](float a_left, float a_right) { return std::abs(a_left - a_right) < 0.0005f; };

	const Penalties rules;
	{
		check(rules.For(4, 4) == Handling{}, "exactly enough Strength changes nothing");
		check(rules.For(1, 0) == Handling{}, "a gun without a requirement changes nothing");

		const auto one = rules.For(3, 4);
		check(near(one.recoil, 1.35f) && near(one.spread, 1.2f) && near(one.recoilAimed, 1.6f) && near(one.driftDegrees, 0.4f), "one point missing");
		check(near(rules.For(1, 4).recoil, 2.575f), "three points missing");
		check(near(rules.For(1, 6).recoil, 4.5f), "five points missing");
		check(rules.For(1, 8) == rules.For(3, 8), "no worse than five points");
		check(one.scopeSway == 1.0f, "the game's own sway isn't raised, because it can't go above its maximum");
	}
	{
		const auto one = rules.For(5, 4);
		check(near(one.recoil, 0.94f) && near(one.recoilAimed, 0.94f) && near(one.scopeSway, 0.94f), "one spare point");
		check(one.spread == 1.0f && one.driftDegrees == 0.0f, "spare points leave spread alone");
		const float first = 1.0f - one.recoil;
		const float second = one.recoil - rules.For(6, 4).recoil;
		check(second > 0.0f && second < first, "each spare point is worth less");
		check(rules.For(100, 1).recoil >= 0.85f - 0.0005f, "never more than the maximum");
	}
	{
		Drift drift;
		float pitch = 0.0f;
		float yaw = 0.0f;
		float furthest = 0.0f;
		const auto run = [&](float a_degrees, int a_frames) {
			for (int i = 0; i < a_frames; ++i) {
				const auto turn = drift.Update(a_degrees, 1.0f / 60.0f);
				pitch += turn.pitch;
				yaw += turn.yaw;
				furthest = std::max({ furthest, std::abs(pitch), std::abs(yaw) });
			}
		};
		const float degree = std::numbers::pi_v<float> / 180.0f;
		run(1.0f, 60 * 60);
		check(furthest > 0.5f * degree && furthest <= 1.001f * degree, "wanders up to its size");
		run(0.0f, 60 * 5);
		check(std::abs(pitch) < 0.0001f && std::abs(yaw) < 0.0001f, "ends where it started");

		const auto paused = drift.Update(1.0f, 0.0f);
		check(paused.pitch == 0.0f && paused.yaw == 0.0f, "no time, no turn");
	}
	{
		// The same path at any frame rate.
		Drift slow;
		Drift fast;
		float slowYaw = 0.0f;
		float fastYaw = 0.0f;
		for (int i = 0; i < 300; ++i) {
			slowYaw += slow.Update(1.0f, 1.0f / 30.0f).yaw;
			for (int j = 0; j < 4; ++j) {
				fastYaw += fast.Update(1.0f, 1.0f / 120.0f).yaw;
			}
		}
		check(std::abs(slowYaw - fastYaw) < 0.0002f, "doesn't depend on the frame rate");
	}
	{
		check(Sights::IsAimedIdle("Animations\\44Pistol\\WPNIdleSighted.hkt"), "the clip in the game's files");
		check(Sights::IsAimedIdle("animations/m16/wpnidlesighted.hkx") && Sights::IsAimedIdle("WPNIdleSighted"), "other spellings");
		check(!Sights::IsAimedIdle("Animations\\1HM\\WPNIdleSightedWobble.hkt"), "not the sway of scopes");
		check(!Sights::IsAimedIdle("Animations\\44Pistol\\WPNIdleReady.hkt") && !Sights::IsAimedIdle(""), "not from the hip");
		check(Sights::IsFirstPerson("RootBehavior.hkb") && Sights::IsFirstPerson("PowerArmorFirstRoot.hkb"), "the player's own view");
		check(!Sights::IsFirstPerson("RaiderRootBehavior.hkb") && !Sights::IsFirstPerson(""), "not third person");
	}
	return failures;
}
