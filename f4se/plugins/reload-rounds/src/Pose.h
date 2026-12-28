#pragma once

#include <array>
#include <cmath>
#include <cstddef>
#include <span>
#include <vector>

// Carries the pose over a jump in an animation. No game dependency.
namespace Pose
{
	struct Bone  // hkQsTransform: where it is, how it's turned and its size, each four floats
	{
		std::array<float, 4> place{};
		std::array<float, 4> turn{ 0.0f, 0.0f, 0.0f, 1.0f };
		std::array<float, 4> scale{ 1.0f, 1.0f, 1.0f, 0.0f };
	};
	static_assert(sizeof(Bone) == 0x30);

	inline void Mix(Bone& a_to, const Bone& a_from, float a_weight)
	{
		float same = 0.0f;
		for (int i = 0; i < 4; ++i) {
			same += a_from.turn[i] * a_to.turn[i];
		}
		float size = 0.0f;
		for (int i = 0; i < 4; ++i) {
			a_to.place[i] = a_from.place[i] + (a_to.place[i] - a_from.place[i]) * a_weight;
			const float from = same < 0.0f ? -a_from.turn[i] : a_from.turn[i];
			a_to.turn[i] = from + (a_to.turn[i] - from) * a_weight;
			size += a_to.turn[i] * a_to.turn[i];
		}
		if (size > 0.0f) {
			for (auto& part : a_to.turn) {
				part /= std::sqrt(size);
			}
		}
	}

	class Carry
	{
	public:
		void Clear()
		{
			before.clear();
			shown.clear();
			seen = 0;
		}

		// Changes a_pose in place. a_isRound tells for each bone whether it is one of the rounds; a_jumps, how often the
		// animation has jumped so far.
		void Apply(std::span<Bone> a_pose, const std::vector<bool>& a_isRound, int a_jumps, float a_weight)
		{
			if (a_jumps != seen) {
				seen = a_jumps;
				before = shown;  // the last pose before the jump
			}
			if (a_jumps > 0 && a_weight < 1.0f && before.size() == a_pose.size() && a_isRound.size() >= a_pose.size()) {
				for (std::size_t bone = 0; bone < a_pose.size(); ++bone) {
					if (!a_isRound[bone]) {
						Mix(a_pose[bone], before[bone], a_weight);
					}
				}
			}
			shown.assign(a_pose.begin(), a_pose.end());
		}

	private:
		std::vector<Bone> before;
		std::vector<Bone> shown;
		int               seen{ 0 };
	};
}
