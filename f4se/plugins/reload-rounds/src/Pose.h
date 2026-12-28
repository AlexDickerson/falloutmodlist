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
			offset.clear();
			jumped = false;
		}

		// Changes a_pose in place. a_isRound tells for each bone whether it is one of the rounds.
		void Apply(std::span<Bone> a_pose, const std::vector<bool>& a_isRound, bool a_hasJumped, float a_weight, bool a_keepRounds)
		{
			if (!a_hasJumped) {
				before.assign(a_pose.begin(), a_pose.end());
				jumped = false;
				return;
			}
			if (before.size() != a_pose.size() || a_isRound.size() < a_pose.size()) {
				return;
			}
			if (!jumped) {
				jumped = true;
				offset.assign(a_pose.size(), {});
				for (std::size_t bone = 0; bone < a_pose.size(); ++bone) {
					for (int i = 0; i < 3; ++i) {
						offset[bone][i] = before[bone].place[i] - a_pose[bone].place[i];
					}
				}
			}
			for (std::size_t bone = 0; bone < a_pose.size(); ++bone) {
				if (!a_isRound[bone]) {
					if (a_weight < 1.0f) {
						Mix(a_pose[bone], before[bone], a_weight);
					}
				} else if (a_keepRounds) {
					for (int i = 0; i < 3; ++i) {
						a_pose[bone].place[i] += offset[bone][i];
					}
				}
			}
		}

	private:
		std::vector<Bone>                 before;  // the last pose before the jump
		std::vector<std::array<float, 3>> offset;  // from the first pose after it back to that one
		bool                              jumped{ false };
	};
}
