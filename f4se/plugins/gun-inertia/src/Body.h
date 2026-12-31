#pragma once

#include "Motion.h"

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

	// Turns a bone around its own root and moves it, both in the directions of the whole body. What hangs on it goes along.
	inline void Nudge(std::span<Bone> a_pose, std::span<const std::int16_t> a_parents, int a_bone, const Motion::Offset& a_offset)
	{
		const Spot bone = Find(a_pose, a_parents, a_bone);
		const Spot under = Find(a_pose, a_parents, a_parents[a_bone]);
		const Quat back = under.turn.Inverse();
		a_pose[a_bone].place = a_pose[a_bone].place + back * Vec{ a_offset.moveX, a_offset.moveY, a_offset.moveZ };
		a_pose[a_bone].turn = back * (Quat::Degrees({ a_offset.turnX, a_offset.turnY, a_offset.turnZ }) * bone.turn);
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
