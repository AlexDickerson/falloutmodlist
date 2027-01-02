#pragma once

#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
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

	inline std::array<float, 4> Times(const std::array<float, 4>& a, const std::array<float, 4>& b)  // x, y, z, w
	{
		return { a[3] * b[0] + a[0] * b[3] + a[1] * b[2] - a[2] * b[1], a[3] * b[1] - a[0] * b[2] + a[1] * b[3] + a[2] * b[0],
			a[3] * b[2] + a[0] * b[1] - a[1] * b[0] + a[2] * b[3], a[3] * b[3] - a[0] * b[0] - a[1] * b[1] - a[2] * b[2] };
	}

	inline std::array<float, 4> Back(const std::array<float, 4>& a_turn)
	{
		return { -a_turn[0], -a_turn[1], -a_turn[2], a_turn[3] };
	}

	inline std::array<float, 4> Turned(const std::array<float, 4>& a_turn, const std::array<float, 4>& a_place)
	{
		return Times(Times(a_turn, { a_place[0], a_place[1], a_place[2], 0.0f }), Back(a_turn));
	}

	// Where a bone is seen from the root, not from its parent. The bones of these skeletons aren't scaled.
	inline Bone Seen(std::span<const Bone> a_pose, std::span<const std::int16_t> a_parents, std::size_t a_bone)
	{
		auto seen = a_pose[a_bone];
		for (auto at = a_bone; at < a_parents.size() && a_parents[at] >= 0 && static_cast<std::size_t>(a_parents[at]) < at;) {
			at = static_cast<std::size_t>(a_parents[at]);
			const auto place = Turned(a_pose[at].turn, seen.place);
			for (int i = 0; i < 3; ++i) {
				seen.place[i] = a_pose[at].place[i] + place[i];
			}
			seen.turn = Times(a_pose[at].turn, seen.turn);
		}
		return seen;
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

		// Changes a_pose in place. a_isRound tells for each bone whether it is one of the rounds; a_parents, which bone each
		// hangs from; a_gun, the gun's bone; a_jumps, how often the animation has jumped so far.
		//
		// The gun hangs from the right hand, which loads it. Blended bone by bone, the hand's turn and the gun's slide in
		// it don't cancel out and the gun swings off, so the gun is blended as seen from the root.
		void Apply(std::span<Bone> a_pose, const std::vector<bool>& a_isRound, std::span<const std::int16_t> a_parents,
			std::size_t a_gun, int a_jumps, float a_weight)
		{
			if (a_jumps != seen) {
				seen = a_jumps;
				before = shown;  // the last pose before the jump
			}
			if (a_jumps > 0 && a_weight < 1.0f && before.size() == a_pose.size() && a_isRound.size() >= a_pose.size()) {
				const bool held = a_gun < a_pose.size() && a_gun < a_parents.size() && a_parents[a_gun] >= 0 &&
				                  static_cast<std::size_t>(a_parents[a_gun]) < a_gun;
				Bone gun, was;
				if (held) {
					gun = Seen(a_pose, a_parents, a_gun);
					was = Seen(before, a_parents, a_gun);
				}
				for (std::size_t bone = 0; bone < a_pose.size(); ++bone) {
					if (!a_isRound[bone]) {
						Mix(a_pose[bone], before[bone], a_weight);
					}
				}
				if (held) {
					Mix(gun, was, a_weight);
					const auto hand = Seen(a_pose, a_parents, static_cast<std::size_t>(a_parents[a_gun]));
					std::array<float, 4> off{};
					for (int i = 0; i < 3; ++i) {
						off[i] = gun.place[i] - hand.place[i];
					}
					const auto place = Turned(Back(hand.turn), off);
					for (int i = 0; i < 3; ++i) {
						a_pose[a_gun].place[i] = place[i];
					}
					a_pose[a_gun].turn = Times(Back(hand.turn), gun.turn);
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
