#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <numbers>
#include <span>

// Fits an animation made for one gun to another one: moves the gun's parts to where the other gun has them, and the left
// arm with them. Knows nothing about the game, so it can be tested without it. Lengths are in game units (1.43 cm).
namespace Fit
{
	struct Vec
	{
		float x{ 0.0f };
		float y{ 0.0f };
		float z{ 0.0f };

		Vec   operator+(const Vec& a_v) const { return { x + a_v.x, y + a_v.y, z + a_v.z }; }
		Vec   operator-(const Vec& a_v) const { return { x - a_v.x, y - a_v.y, z - a_v.z }; }
		Vec   operator*(float a_by) const { return { x * a_by, y * a_by, z * a_by }; }
		float Dot(const Vec& a_v) const { return x * a_v.x + y * a_v.y + z * a_v.z; }
		Vec   Cross(const Vec& a_v) const { return { y * a_v.z - z * a_v.y, z * a_v.x - x * a_v.z, x * a_v.y - y * a_v.x }; }
		float Length() const { return std::sqrt(Dot(*this)); }
	};

	struct Quat
	{
		float x{ 0.0f };
		float y{ 0.0f };
		float z{ 0.0f };
		float w{ 1.0f };

		Quat Inverse() const { return { -x, -y, -z, w }; }

		Quat operator*(const Quat& a_q) const
		{
			return { w * a_q.x + x * a_q.w + y * a_q.z - z * a_q.y,
				w * a_q.y - x * a_q.z + y * a_q.w + z * a_q.x,
				w * a_q.z + x * a_q.y - y * a_q.x + z * a_q.w,
				w * a_q.w - x * a_q.x - y * a_q.y - z * a_q.z };
		}

		Vec operator*(const Vec& a_v) const
		{
			const Vec axis{ x, y, z };
			const Vec twice = axis.Cross(a_v) * 2.0f;
			return a_v + twice * w + axis.Cross(twice);
		}

		Quat Unit() const
		{
			const float size = std::sqrt(x * x + y * y + z * z + w * w);
			return size > 0.0f ? Quat{ x / size, y / size, z / size, w / size } : Quat{};
		}

		// The turn around a_axis (of length 1), in radians.
		static Quat Around(const Vec& a_axis, float a_angle)
		{
			const Vec part = a_axis * std::sin(a_angle * 0.5f);
			return { part.x, part.y, part.z, std::cos(a_angle * 0.5f) };
		}

		// The turn around the direction of a_degrees, by its length in degrees.
		static Quat Degrees(const Vec& a_degrees)
		{
			const float size = a_degrees.Length();
			return size > 1e-6f ? Around(a_degrees * (1.0f / size), size * std::numbers::pi_v<float> / 180.0f) : Quat{};
		}

		// The shortest turn from one direction to another.
		static Quat Between(const Vec& a_from, const Vec& a_to)
		{
			const float size = a_from.Length() * a_to.Length();
			const Vec   axis = a_from.Cross(a_to);
			const float w = size + a_from.Dot(a_to);
			return size > 0.0f && w > size * 1e-5f ? Quat{ axis.x, axis.y, axis.z, w }.Unit() : Quat{};
		}
	};

	// One bone: its place in the space of its parent. The layout is the game's.
	struct Bone
	{
		Vec   place;
		float unused{ 0.0f };
		Quat  turn;
		float scale[4]{ 1.0f, 1.0f, 1.0f, 0.0f };
	};
	static_assert(sizeof(Bone) == 0x30);

	struct Spot
	{
		Vec  place;
		Quat turn;
	};

	// Where a bone is in the space of the whole body.
	inline Spot Find(std::span<const Bone> a_pose, std::span<const std::int16_t> a_parents, int a_bone)
	{
		Spot spot;
		for (int bone = a_bone; bone >= 0; bone = a_parents[bone]) {
			spot.place = a_pose[bone].place + a_pose[bone].turn * spot.place;
			spot.turn = a_pose[bone].turn * spot.turn;
		}
		return spot;
	}

	// How much of a part's move a hand follows: all of it closer than a_close, nothing beyond a_beyond.
	inline float Follow(float a_distance, float a_close, float a_beyond)
	{
		if (a_beyond <= a_close) {
			return a_distance <= a_close ? 1.0f : 0.0f;
		}
		const float t = std::clamp((a_beyond - a_distance) / (a_beyond - a_close), 0.0f, 1.0f);
		return t * t * (3.0f - 2.0f * t);
	}

	struct Arm
	{
		int upper{ -1 };
		int fore{ -1 };
		int hand{ -1 };
	};

	// Bends the shoulder and the elbow so that the hand moves by a_move (in body space). The hand keeps its direction and
	// the elbow its side. A place out of reach gets the arm stretched toward it. Returns how far off the hand ends up.
	inline float Reach(std::span<Bone> a_pose, std::span<const std::int16_t> a_parents, const Arm& a_arm, const Vec& a_move)
	{
		const Spot  shoulder = Find(a_pose, a_parents, a_arm.upper);
		const Spot  elbow = Find(a_pose, a_parents, a_arm.fore);
		const Spot  hand = Find(a_pose, a_parents, a_arm.hand);
		const Vec   goal = hand.place + a_move;
		const Vec   upper = elbow.place - shoulder.place;
		const Vec   fore = hand.place - elbow.place;
		const float a = upper.Length();
		const float b = fore.Length();
		Vec         side = upper.Cross(fore);
		if (a < 1e-3f || b < 1e-3f || side.Length() < a * b * 1e-3f) {
			return a_move.Length();  // no arm, or a straight one, which could bend to any side
		}
		side = side * (1.0f / side.Length());

		const float reach = std::clamp((goal - shoulder.place).Length(), std::abs(a - b) * 1.001f, (a + b) * 0.999f);
		const auto  bend = [&](float a_reach) { return std::acos(std::clamp((a_reach * a_reach - a * a - b * b) / (2.0f * a * b), -1.0f, 1.0f)); };
		const Quat  atElbow = Quat::Around(side, bend(reach) - bend((hand.place - shoulder.place).Length()));
		const Quat  atShoulder = Quat::Between(upper + atElbow * fore, goal - shoulder.place);

		const auto put = [&](int a_bone, const Quat& a_turn) {
			const auto parent = a_parents[a_bone];
			const Quat under = parent >= 0 ? Find(a_pose, a_parents, parent).turn : Quat{};
			a_pose[a_bone].turn = (under.Inverse() * a_turn).Unit();
		};
		put(a_arm.upper, atShoulder * shoulder.turn);
		put(a_arm.fore, atShoulder * atElbow * elbow.turn);
		put(a_arm.hand, hand.turn);
		return (Find(a_pose, a_parents, a_arm.hand).place - goal).Length();
	}

	// Where the hand is on a part while it holds it, in the part's space.
	struct Hold
	{
		Vec   place;
		float close{ 0.0f };
		float beyond{ 0.0f };
	};

	struct Part
	{
		int                   bone{ -1 };
		Vec                   move;   // in the gun's space
		Vec                   pivot;  // in the part's own space, so it turns with the part; the hand never goes with it
		std::span<const Hold> holds;  // none: the hand never goes with this part
	};

	// a_grip moves the gun in the right hand and a_turn turns it there, with all its parts; the left arm doesn't hang on the
	// gun and stays. a_rest is the left hand's move while it's at none of the parts, such as on the handguard. Moves are in the gun's space.
	inline float Apply(std::span<Bone> a_pose, std::span<const std::int16_t> a_parents, int a_gun, const Arm& a_arm, std::span<const Part> a_parts, const Vec& a_grip, const Quat& a_turn, const Vec& a_rest)
	{
		float most = 0.0f;
		Vec   sum;
		float total = 0.0f;
		const Vec hand = Find(a_pose, a_parents, a_arm.hand).place;
		for (const auto& part : a_parts) {
			if (part.holds.empty()) {
				continue;
			}
			const Spot spot = Find(a_pose, a_parents, part.bone);
			float      follow = 0.0f;
			for (const auto& hold : part.holds) {
				follow = std::max(follow, Follow((spot.place + spot.turn * hold.place - hand).Length(), hold.close, hold.beyond));
			}
			sum = sum + part.move * follow;
			total += follow;
			most = std::max(most, follow);
		}
		for (const auto& part : a_parts) {
			auto& bone = a_pose[part.bone];
			bone.place = bone.place + part.move + bone.turn * part.pivot;  // parts hang on the gun itself
		}
		a_pose[a_gun].place = a_pose[a_gun].place + a_pose[a_gun].turn * a_grip;
		a_pose[a_gun].turn = (a_pose[a_gun].turn * a_turn).Unit();
		const Vec move = (total > 0.0f ? sum * (most / total) : Vec{}) + a_rest * (1.0f - most);
		return move.Length() > 1e-4f ? Reach(a_pose, a_parents, a_arm, Find(a_pose, a_parents, a_gun).turn * move) : 0.0f;
	}
}
