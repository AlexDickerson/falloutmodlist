#pragma once

#include "Motion.h"

#include <array>
#include <cstdint>
#include <numbers>
#include <span>

// Moves the chest of a pose, and with it both arms and the gun, as one stiff piece. The camera hangs on the root and stays.
// Knows nothing about the game, so it can be tested without it.
namespace Body
{
	struct Vec
	{
		float x{ 0.0f };
		float y{ 0.0f };
		float z{ 0.0f };

		Vec   operator+(const Vec& a_v) const { return { x + a_v.x, y + a_v.y, z + a_v.z }; }
		Vec   operator-(const Vec& a_v) const { return { x - a_v.x, y - a_v.y, z - a_v.z }; }
		Vec   operator*(float a_by) const { return { x * a_by, y * a_by, z * a_by }; }
		float Length() const { return std::sqrt(x * x + y * y + z * z); }
		Vec   Cross(const Vec& a_v) const { return { y * a_v.z - z * a_v.y, z * a_v.x - x * a_v.z, x * a_v.y - y * a_v.x }; }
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

		// The turn around the direction of a_degrees, by its length in degrees.
		static Quat Degrees(const Vec& a_degrees)
		{
			const float size = a_degrees.Length();
			if (size < 1e-6f) {
				return {};
			}
			const float half = size * std::numbers::pi_v<float> / 360.0f;
			const Vec   part = a_degrees * (std::sin(half) / size);
			return { part.x, part.y, part.z, std::cos(half) };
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

	inline bool HangsOn(std::span<const std::int16_t> a_parents, int a_bone, int a_on)
	{
		while (a_bone >= 0 && a_bone != a_on) {
			a_bone = a_parents[a_bone];
		}
		return a_bone == a_on;
	}

	inline float Dot(const Vec& a_a, const Vec& a_b) { return a_a.x * a_b.x + a_a.y * a_b.y + a_a.z * a_b.z; }

	inline Vec Unit(const Vec& a_v)
	{
		const float size = a_v.Length();
		return size > 1e-6f ? a_v * (1.0f / size) : Vec{};
	}

	inline Quat Normal(const Quat& a_q)
	{
		const float size = std::sqrt(a_q.x * a_q.x + a_q.y * a_q.y + a_q.z * a_q.z + a_q.w * a_q.w);
		return size > 1e-6f ? Quat{ a_q.x / size, a_q.y / size, a_q.z / size, a_q.w / size } : Quat{};
	}

	// The shortest turn that takes one direction to another.
	inline Quat Arc(const Vec& a_from, const Vec& a_to)
	{
		const Vec   from = Unit(a_from);
		const Vec   to = Unit(a_to);
		const Vec   axis = from.Cross(to);
		const float w = 1.0f + Dot(from, to);
		if (w < 1e-6f) {
			Vec side = from.Cross({ 1.0f, 0.0f, 0.0f });
			side = Unit(side.Length() > 1e-3f ? side : from.Cross({ 0.0f, 1.0f, 0.0f }));
			return { side.x, side.y, side.z, 0.0f };
		}
		return Normal({ axis.x, axis.y, axis.z, w });
	}

	// Part of the way from one turn to another.
	inline Quat Between(const Quat& a_from, const Quat& a_to, float a_part)
	{
		const float sign = a_from.x * a_to.x + a_from.y * a_to.y + a_from.z * a_to.z + a_from.w * a_to.w < 0.0f ? -1.0f : 1.0f;
		const auto  mix = [&](float a_a, float a_b) { return a_a * (1.0f - a_part) + a_b * sign * a_part; };
		return Normal({ mix(a_from.x, a_to.x), mix(a_from.y, a_to.y), mix(a_from.z, a_to.z), mix(a_from.w, a_to.w) });
	}

	// Turns a bone around its own root, in the directions of the whole body. What hangs on it goes along.
	inline void Turn(std::span<Bone> a_pose, std::span<const std::int16_t> a_parents, int a_bone, const Quat& a_turn)
	{
		const Spot bone = Find(a_pose, a_parents, a_bone);
		const Spot under = Find(a_pose, a_parents, a_parents[a_bone]);
		a_pose[a_bone].turn = under.turn.Inverse() * (a_turn * bone.turn);
	}

	// Bends an arm so that the wrist is at a_target and the elbow sticks out toward a_pole. a_part of 0 leaves it alone.
	inline void Reach(std::span<Bone> a_pose, std::span<const std::int16_t> a_parents, int a_upper, int a_fore, int a_hand, const Vec& a_target, const Vec& a_pole, float a_part)
	{
		const Vec   shoulder = Find(a_pose, a_parents, a_upper).place;
		const Vec   elbow = Find(a_pose, a_parents, a_fore).place;
		const Vec   wrist = Find(a_pose, a_parents, a_hand).place;
		const float upper = (elbow - shoulder).Length();
		const float fore = (wrist - elbow).Length();
		const Vec   to = wrist + (a_target - wrist) * a_part - shoulder;
		if (upper < 1.0f || fore < 1.0f || to.Length() < 1.0f) {
			return;
		}
		const float far = std::clamp(to.Length(), std::abs(upper - fore) + 0.1f, upper + fore - 0.1f);
		const Vec   along = Unit(to);
		const float cosine = std::clamp((upper * upper + far * far - fore * fore) / (2.0f * upper * far), -1.0f, 1.0f);
		const Vec   bend = (elbow - shoulder) - along * Dot(elbow - shoulder, along);
		const Vec   pole = a_pole - along * Dot(a_pole, along);
		const Vec   out = Unit(Unit(bend) * (1.0f - a_part) + Unit(pole) * a_part);
		const Vec   newElbow = shoulder + along * (upper * cosine) + out * (upper * std::sqrt(1.0f - cosine * cosine));
		const Vec   newWrist = shoulder + along * far;

		// The plane of the arm goes along too, or the upper arm would look wrung.
		const Vec  plane = (elbow - shoulder).Cross(wrist - elbow);
		const Vec  newPlane = (newElbow - shoulder).Cross(newWrist - newElbow);
		const auto roll = [&](const Quat& a_swing, const Vec& a_axis) {
			if (plane.Length() < 1.0f || newPlane.Length() < 1.0f) {
				return a_swing;
			}
			const Vec  axis = Unit(a_axis);
			const Vec  now = a_swing * plane;
			return Arc(now - axis * Dot(now, axis), newPlane - axis * Dot(newPlane, axis)) * a_swing;
		};
		Turn(a_pose, a_parents, a_upper, roll(Arc(elbow - shoulder, newElbow - shoulder), newElbow - shoulder));
		const Vec moved = Find(a_pose, a_parents, a_fore).place;
		Turn(a_pose, a_parents, a_fore, Arc(Find(a_pose, a_parents, a_hand).place - moved, newWrist - moved));
	}

	// Bones of a hand: five fingers of three joints each, thumb first.
	using Fingers = std::array<std::array<int, 3>, 5>;

	// Lays the left hand along a_forward with its palm down, and closes it to a fist.
	inline void LeftFist(std::span<Bone> a_pose, std::span<const std::int16_t> a_parents, int a_hand, const Fingers& a_fingers, const Vec& a_forward, float a_part)
	{
		const auto place = [&](int a_bone) { return Find(a_pose, a_parents, a_bone).place; };
		const auto partly = [&](const Quat& a_turn) { return Between({}, a_turn, a_part); };
		const Vec  down{ 0.0f, 0.0f, -1.0f };
		const Vec  forward = Unit(a_forward);

		// The palm faces the side that the knuckles' row and the hand's length leave, found from the bones themselves.
		const Vec length = Unit(place(a_fingers[2][0]) - place(a_hand));
		const Vec row = Unit(place(a_fingers[4][0]) - place(a_fingers[1][0]));
		const Vec palm = Unit(row.Cross(length));
		if (length.Length() < 0.5f || palm.Length() < 0.5f) {
			return;
		}
		const Quat lay = Arc(length, forward);
		const Vec  turned = lay * palm;
		Turn(a_pose, a_parents, a_hand, partly(Arc(turned - forward * Dot(turned, forward), down - forward * Dot(down, forward)) * lay));

		const Vec ahead = Unit(place(a_fingers[2][0]) - place(a_hand));
		const Vec face = Unit(Unit(place(a_fingers[4][0]) - place(a_fingers[1][0])).Cross(ahead));
		const Vec side = Unit(place(a_fingers[4][0]) - place(a_fingers[1][0]));
		const Vec axis = Unit(ahead.Cross(face));
		const auto point = [&](int a_bone, int a_next, const Vec& a_to) {
			Turn(a_pose, a_parents, a_bone, partly(Arc(place(a_next) - place(a_bone), a_to)));
		};
		for (std::size_t finger = 1; finger < a_fingers.size(); ++finger) {
			const auto& joints = a_fingers[finger];
			point(joints[0], joints[1], Quat::Degrees(axis * 70.0f) * ahead);
			point(joints[1], joints[2], Quat::Degrees(axis * 160.0f) * ahead);
			// The last joint has nothing after it to aim at, so it bends further by itself.
			Turn(a_pose, a_parents, joints[2], partly(Quat::Degrees(axis * 60.0f)));
		}
		const auto& thumb = a_fingers[0];
		point(thumb[0], thumb[1], Unit(ahead + face * 0.6f));
		point(thumb[1], thumb[2], Unit(ahead * 0.4f + face * 0.6f + side * 0.8f));
	}

	// Around what the gun turns, seen from the camera bone: at the hip about where the stock is. Aimed it is the place the
	// player looks from, so that the front and the rear sight stay in line.
	inline constexpr Vec HIP_PIVOT{ 4.0f, 8.0f, -8.0f };

	// a_camera is the camera bone at rest, and a_sight how far from it the player looks when aiming, which each gun and sight
	// sets. Both must be the same for every animation. Then those that blend into each other all move alike, and so does the blend.
	inline void Shift(std::span<Bone> a_pose, std::span<const std::int16_t> a_parents, int a_chest, const Vec& a_camera, const Vec& a_sight, const Motion::Offset& a_offset)
	{
		const Quat turn = Quat::Degrees({ a_offset.turnX, a_offset.turnY, a_offset.turnZ });
		const Vec  pivot = a_camera + HIP_PIVOT * (1.0f - a_offset.aimed) + a_sight * a_offset.aimed;
		const Vec  move{ a_offset.moveX, a_offset.moveY, a_offset.moveZ };

		const Spot chest = Find(a_pose, a_parents, a_chest);
		const Spot under = Find(a_pose, a_parents, a_parents[a_chest]);
		const Quat back = under.turn.Inverse();
		a_pose[a_chest].place = back * (pivot + turn * (chest.place - pivot) + move - under.place);
		a_pose[a_chest].turn = back * (turn * chest.turn);
	}
}
