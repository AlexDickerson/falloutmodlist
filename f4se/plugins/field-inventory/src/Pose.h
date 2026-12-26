#pragma once

// Puts people, creatures and what they wear in the pose of their model file, for the encyclopedia. Each shape of such a
// model hangs on bones and has its points in a space of its own: a body lies 120 units under its own feet, and some
// armor lies somewhere else again. PrismaUI ignores bones, so here the points themselves move to where the bones hold
// them. The models also turn around, because they are made to face away from PrismaUI's camera. No game dependency, so it is
// tested without the game.

#include "Parts.h"

#include <cctype>
#include <cmath>

namespace Pose
{
	// The other way round, for a point that must be stored with half precision. Too large becomes the largest there is.
	inline std::uint16_t ToHalf(float a_value)
	{
		const std::uint16_t sign = std::signbit(a_value) ? 0x8000 : 0;
		const float         size = std::fabs(a_value);
		if (!(size > 0)) {
			return sign;
		}
		if (size >= 65504) {
			return sign | 0x7BFF;
		}
		const int exponent = (std::max)(std::ilogb(size), -14);
		auto      digits = static_cast<int>(std::lround(std::ldexp(size, 10 - exponent)));  // 1024 to 2048, less if tiny
		return static_cast<std::uint16_t>(sign | (((exponent + 14) << 10) + digits));
	}

	inline std::array<float, 3> Move(const Parts::Transform& a_by, const std::array<float, 3>& a_point)
	{
		std::array<float, 3> out = a_by.move;
		for (std::size_t i = 0; i < 3; ++i) {
			for (std::size_t j = 0; j < 3; ++j) {
				out[i] += a_by.scale * a_by.turn[i][j] * a_point[j];
			}
		}
		return out;
	}

	namespace detail
	{
		struct Block
		{
			std::string_view kind;
			std::size_t      start{ 0 };
			std::size_t      size{ 0 };
		};

		struct Node
		{
			Parts::Transform          place;  // in its parent, later in the model
			std::vector<std::int32_t> children;
			bool                      node{ false };
		};

		struct Shape
		{
			Parts::Transform place;
			std::int32_t     skin{ -1 };
			std::uint64_t    points{ 0 };  // what is stored for each point
			std::uint32_t    triangles{ 0 };
			std::uint32_t    count{ 0 };
			std::size_t      at{ 0 };       // the first point
			std::size_t      moving{ 0 };   // faces keep their positions apart, four numbers each; 0 if there are none
			std::size_t      own{ 0 };      // where its own position is
		};

		inline std::size_t Offset(std::uint64_t a_points, int a_part) { return static_cast<std::size_t>(a_points >> (4 * a_part) & 15) * 4; }

		template <class T>
		void Put(std::vector<std::uint8_t>& a_file, std::size_t a_at, const T& a_value)
		{
			std::memcpy(a_file.data() + a_at, &a_value, sizeof(T));
		}

		// Normals are bytes from -1 to 1.
		inline void TurnBytes(std::uint8_t* a_bytes, const Parts::Transform& a_by)
		{
			Parts::Transform turn = a_by;
			turn.move = {};
			auto        way = Move(turn, { a_bytes[0] / 127.5f - 1, a_bytes[1] / 127.5f - 1, a_bytes[2] / 127.5f - 1 });
			const float length = std::hypot(way[0], way[1], way[2]);
			for (std::size_t i = 0; i < 3 && length > 1e-4f; ++i) {
				a_bytes[i] = static_cast<std::uint8_t>(std::lround((std::clamp(way[i] / length, -1.0f, 1.0f) + 1) * 127.5f));
			}
		}
	}

	// The raw flesh that the game shows only where a limb has come off. Some hats are called caps too, so the name counts
	// only in a file of a creature.
	inline bool Gore(const std::string& a_file, const std::string& a_name, const std::string& a_material)
	{
		const auto has = [](const std::string& a_text, std::string_view a_word) {
			return std::search(a_text.begin(), a_text.end(), a_word.begin(), a_word.end(), [](char a_left, char a_right) { return std::tolower(static_cast<unsigned char>(a_left)) == a_right; }) != a_text.end();
		};
		auto       name = a_name.substr(0, a_name.find(':'));
		const bool cap = name.size() >= 4 && (has(name.substr(name.size() - 3), "cap") || has(name.substr(name.size() - 4), "caps"));
		return has(a_material, "gore\\") || has(a_material, "gore/") || has(name, "meatcap") || (cap && has(a_file, "actors"));
	}

	// False, and nothing is changed, if the file can't be read. a_turn is applied to the finished model.
	inline bool Apply(std::vector<std::uint8_t>& a_file, const Parts::Transform& a_turn)
	{
		using namespace detail;
		using Parts::Reader;

		const Parts::Bytes     bytes{ a_file };
		const std::string_view text{ reinterpret_cast<const char*>(a_file.data()), a_file.size() };
		const auto             line = text.substr(0, 100).find('\n');
		if (!text.starts_with("Gamebryo File Format") || line == std::string_view::npos) {
			return false;
		}
		Reader in{ bytes, line + 1 };
		in.take(4 + 1 + 4);
		const auto count = in.get<std::uint32_t>();
		const auto stream = in.get<std::uint32_t>();
		for (int i = 0; i < (stream >= 130 ? 4 : 3); ++i) {
			in.take(in.get<std::uint8_t>());
		}
		const auto kinds = in.texts(in.get<std::uint16_t>());
		if (!in.ok || stream != 130 || count > a_file.size() / 6) {
			return false;
		}
		std::vector<Block> blocks(count);
		for (auto& block : blocks) {
			const auto kind = in.get<std::uint16_t>();
			block.kind = kind < kinds.size() ? std::string_view{ kinds[kind] } : std::string_view{};
		}
		for (auto& block : blocks) {
			block.size = in.get<std::uint32_t>();
		}
		const auto strings = in.get<std::uint32_t>();
		in.take(4);
		in.texts(strings);
		in.take(std::size_t{ 4 } * in.get<std::uint32_t>());
		std::size_t start = in.position();
		for (auto& block : blocks) {
			block.start = start;
			start += block.size;
		}
		if (!in.ok || start > a_file.size()) {
			return false;
		}

		std::vector<Node>              nodes(count);
		std::map<std::uint32_t, Shape> shapes;
		for (std::uint32_t i = 0; i < count; ++i) {
			const auto& kind = blocks[i].kind;
			const bool  dynamic = kind == "BSDynamicTriShape";
			const bool  shape = dynamic || kind == "BSTriShape" || kind == "BSSubIndexTriShape" || kind == "BSMeshLODTriShape";
			if (!shape && !kind.ends_with("Node")) {
				continue;
			}
			Reader block{ bytes, blocks[i].start };
			block.take(4);
			block.take(std::size_t{ 4 } * block.get<std::uint32_t>() + 4 + 4);  // extra data, controller, flags
			const auto own = block.position();
			nodes[i].place = block.transform();
			block.take(4);  // collision
			if (!shape) {
				nodes[i].node = true;
				for (auto left = block.get<std::uint32_t>(); left && block.ok; --left) {
					nodes[i].children.push_back(block.get<std::int32_t>());
				}
				if (!block.ok) {
					return false;
				}
				continue;
			}
			Shape out{ nodes[i].place };
			out.own = own;
			block.take(16);
			out.skin = block.get<std::int32_t>();
			block.take(8);
			out.points = block.get<std::uint64_t>();
			out.triangles = block.get<std::uint32_t>();
			out.count = block.get<std::uint16_t>();
			const auto size = block.get<std::uint32_t>();
			out.at = block.position();
			const auto stride = Offset(out.points, 0);
			if (!block.ok || !size) {
				continue;  // its points are in another file
			}
			if (size != out.count * stride + std::size_t{ 6 } * out.triangles) {
				return false;
			}
			block.take(size);
			if (dynamic) {
				const auto moving = block.get<std::uint32_t>();
				out.moving = block.position();
				block.take(moving);
				if (moving != std::size_t{ 16 } * out.count) {
					return false;
				}
			}
			if (!block.ok) {
				return false;
			}
			shapes.emplace(i, out);
		}

		// The first node's position is not the model's: the game drops it, and PrismaUI adds it by itself.
		if (count && nodes[0].node) {
			nodes[0].place = {};
			std::vector<std::uint32_t> open{ 0 };
			std::vector<bool>          seen(count);
			while (!open.empty()) {
				const auto at = open.back();
				open.pop_back();
				if (seen[at]) {
					continue;
				}
				seen[at] = true;
				for (const auto child : nodes[at].children) {
					if (child > 0 && static_cast<std::uint32_t>(child) < count && !seen[static_cast<std::size_t>(child)]) {
						nodes[static_cast<std::size_t>(child)].place = Parts::Join(nodes[at].place, nodes[static_cast<std::size_t>(child)].place);
						open.push_back(static_cast<std::uint32_t>(child));
					}
				}
			}
		}

		auto done = a_file;
		for (const auto& [index, shape] : shapes) {
			const auto& place = nodes[index].place;
			if (!(place.scale > 0)) {
				return false;
			}
			const auto back = Parts::Inverse(place);  // PrismaUI puts the shape in its place again

			std::vector<Parts::Transform> bones;
			const bool                    skinned = shape.skin >= 0 && static_cast<std::uint32_t>(shape.skin) < count && shape.points >> 50 & 1;
			if (skinned) {
				Reader skin{ bytes, blocks[static_cast<std::size_t>(shape.skin)].start };
				skin.take(4);
				const auto data = skin.get<std::uint32_t>();
				const auto many = skin.get<std::uint32_t>();
				if (!skin.ok || data >= count || many > 256) {
					return false;
				}
				Reader bind{ bytes, blocks[data].start };
				if (bind.get<std::uint32_t>() != many) {
					return false;
				}
				for (std::uint32_t i = 0; i < many; ++i) {
					const auto       link = skin.get<std::int32_t>();
					Parts::Transform own;
					bind.take(16);  // a sphere around its points
					own.turn = bind.get<decltype(own.turn)>();
					own.move = bind.get<decltype(own.move)>();
					own.scale = bind.get<float>();
					const bool here = link >= 0 && static_cast<std::uint32_t>(link) < count;
					bones.push_back(Parts::Join(back, Parts::Join(a_turn, here ? Parts::Join(nodes[static_cast<std::size_t>(link)].place, own) : own)));
				}
				if (!skin.ok || !bind.ok) {
					return false;
				}
			}
			const auto whole = Parts::Join(back, Parts::Join(a_turn, place));

			const auto stride = Offset(shape.points, 0);
			const bool stored = shape.points >> 44 & 1, exact = shape.points >> 54 & 1;
			const bool normals = shape.points >> 47 & 1, tangents = shape.points >> 48 & 1;
			const auto normal = Offset(shape.points, 4), tangent = Offset(shape.points, 5), weight = Offset(shape.points, 7);
			if ((stored && stride < (exact ? 12u : 6u)) || (normals && normal + 4 > stride) || (tangents && tangent + 4 > stride) || (skinned && weight + 12 > stride)) {
				return false;
			}
			for (std::uint32_t i = 0; i < shape.count; ++i) {
				const auto       at = shape.at + i * stride;
				Parts::Transform by = whole;
				if (skinned) {
					float total = 0;
					by.turn = {};
					by.move = {};
					by.scale = 1;
					Reader weights{ bytes, at + weight };
					const auto shares = weights.get<std::array<std::uint16_t, 4>>();
					const auto which = weights.get<std::array<std::uint8_t, 4>>();
					for (std::size_t k = 0; k < 4; ++k) {
						const float share = Parts::FromHalf(shares[k]);
						if (!(share > 0) || which[k] >= bones.size()) {
							continue;
						}
						const auto& bone = bones[which[k]];
						total += share;
						for (std::size_t r = 0; r < 3; ++r) {
							by.move[r] += share * bone.move[r];
							for (std::size_t c = 0; c < 3; ++c) {
								by.turn[r][c] += share * bone.scale * bone.turn[r][c];
							}
						}
					}
					if (total > 0) {
						by.scale = 1 / total;
						for (auto& value : by.move) {
							value /= total;
						}
					} else {
						by = whole;
					}
				}
				if (shape.moving) {
					Reader from{ bytes, shape.moving + i * 16 };
					Put(done, shape.moving + i * 16, Move(by, from.get<std::array<float, 3>>()));
				}
				if (stored && exact) {
					Reader from{ bytes, at };
					Put(done, at, Move(by, from.get<std::array<float, 3>>()));
				} else if (stored) {
					Reader     from{ bytes, at };
					const auto old = from.get<std::array<std::uint16_t, 3>>();
					const auto now = Move(by, { Parts::FromHalf(old[0]), Parts::FromHalf(old[1]), Parts::FromHalf(old[2]) });
					Put(done, at, std::array{ ToHalf(now[0]), ToHalf(now[1]), ToHalf(now[2]) });
				}
				if (normals) {
					TurnBytes(done.data() + at + normal, by);
				}
				if (tangents) {
					TurnBytes(done.data() + at + tangent, by);
				}
			}
			// The sphere around the shape, which PrismaUI may use to fit it into the picture.
			const auto           sphere = shape.own + 52 + 4;
			std::array<float, 3> low{ 1e30f, 1e30f, 1e30f }, high{ -1e30f, -1e30f, -1e30f };
			for (std::uint32_t i = 0; i < shape.count && (stored || shape.moving); ++i) {
				Reader               now{ done, shape.moving ? shape.moving + i * 16 : shape.at + i * stride };
				std::array<float, 3> point{};
				if (shape.moving || exact) {
					point = now.get<std::array<float, 3>>();
				} else {
					const auto half = now.get<std::array<std::uint16_t, 3>>();
					point = { Parts::FromHalf(half[0]), Parts::FromHalf(half[1]), Parts::FromHalf(half[2]) };
				}
				for (std::size_t k = 0; k < 3; ++k) {
					low[k] = (std::min)(low[k], point[k]);
					high[k] = (std::max)(high[k], point[k]);
				}
			}
			if (low[0] <= high[0]) {
				Put(done, sphere, std::array{ (low[0] + high[0]) / 2, (low[1] + high[1]) / 2, (low[2] + high[2]) / 2, std::hypot(high[0] - low[0], high[1] - low[1], high[2] - low[2]) / 2 });
			}
		}
		a_file = std::move(done);
		return true;
	}
}
