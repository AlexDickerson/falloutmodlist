#pragma once

// Turns a model of something worn into a plain one that the game can draw without a skeleton: the points are moved
// to where the file's nodes put them, as PrismaUI shows them, and the shapes lose their skin, their weights and their
// parts by body segment. Every node is left in the middle. No game dependency.

#include "Parts.h"
#include "Pose.h"

#include <string>
#include <vector>

namespace Static
{
	// False, and nothing is changed, if the file can't be read.
	inline bool Apply(std::vector<std::uint8_t>& a_file)
	{
		using Parts::Reader;
		const Parts::Bytes     bytes{ a_file };
		const std::string_view text{ reinterpret_cast<const char*>(a_file.data()), a_file.size() };
		const auto             line = text.substr(0, 100).find('\n');
		if (!text.starts_with("Gamebryo File Format") || line == std::string_view::npos) {
			return false;
		}
		Reader in{ bytes, line + 1 };
		in.take(4 + 1 + 4);
		const auto countAt = in.position();
		const auto count = in.get<std::uint32_t>();
		const auto stream = in.get<std::uint32_t>();
		for (int i = 0; i < (stream >= 130 ? 4 : 3); ++i) {
			in.take(in.get<std::uint8_t>());
		}
		const auto typesAt = in.position();
		auto       types = in.texts(in.get<std::uint16_t>());
		if (!in.ok || stream != 130 || countAt + 4 > a_file.size() || count > a_file.size() / 6) {
			return false;
		}
		std::vector<std::uint16_t> type(count);
		for (auto& value : type) {
			value = in.get<std::uint16_t>();
		}
		std::vector<std::uint32_t> size(count);
		for (auto& value : size) {
			value = in.get<std::uint32_t>();
		}
		const auto stringsAt = in.position();
		const auto strings = in.get<std::uint32_t>();
		in.take(4);
		in.texts(strings);
		in.take(std::size_t{ 4 } * in.get<std::uint32_t>());
		if (!in.ok) {
			return false;
		}
		std::vector<std::vector<std::uint8_t>> blocks(count);
		auto                                   start = in.position();
		for (std::uint32_t i = 0; i < count; ++i) {
			if (type[i] >= types.size() || size[i] > a_file.size() - start) {
				return false;
			}
			blocks[i].assign(a_file.begin() + static_cast<std::ptrdiff_t>(start), a_file.begin() + static_cast<std::ptrdiff_t>(start + size[i]));
			start += size[i];
		}
		const std::vector<std::uint8_t> footer(a_file.begin() + static_cast<std::ptrdiff_t>(start), a_file.end());

		const auto kind = [&](std::uint32_t a_block) -> const std::string& { return types[type[a_block]]; };
		const auto isShape = [](const std::string& a_kind) { return a_kind == "BSTriShape" || a_kind == "BSSubIndexTriShape" || a_kind == "BSMeshLODTriShape"; };

		// Where each node and shape is in the model: a node's place joined with those above it.
		std::vector<Parts::Transform> place(count);
		std::vector<std::size_t>      at(count);  // where in its block the position is; 0 for neither
		std::vector<std::vector<std::int32_t>> children(count);
		std::vector<bool>             child(count);
		for (std::uint32_t i = 0; i < count; ++i) {
			const bool node = kind(i).ends_with("Node");
			if (!node && !isShape(kind(i))) {
				continue;
			}
			Reader block{ blocks[i] };
			block.take(4);
			block.take(std::size_t{ 4 } * block.get<std::uint32_t>() + 4 + 4);  // extra data, controller, flags
			at[i] = block.position();
			place[i] = block.transform();
			if (node) {
				block.take(4);
				for (auto left = block.get<std::uint32_t>(); left && block.ok; --left) {
					const auto link = block.get<std::int32_t>();
					if (link > 0 && static_cast<std::uint32_t>(link) < count) {
						children[i].push_back(link);
					}
				}
			}
			if (!block.ok) {
				return false;
			}
		}
		std::vector<std::uint32_t> open{ 0 };
		while (!open.empty()) {
			const auto parent = open.back();
			open.pop_back();
			for (const auto link : children[parent]) {
				const auto i = static_cast<std::uint32_t>(link);
				if (!child[i] && at[i]) {
					child[i] = true;
					place[i] = Parts::Join(place[parent], place[i]);
					open.push_back(i);
				}
			}
		}

		for (std::uint32_t i = 0; i < count; ++i) {
			auto& block = blocks[i];
			if (isShape(kind(i))) {
				Reader read{ block, at[i] + 52 };
				read.take(4 + 16);  // collision, sphere
				const auto skinAt = read.position();
				read.take(12);  // skin, shader, alpha
				const auto descAt = read.position();
				auto       desc = read.get<std::uint64_t>();
				const auto triangles = read.get<std::uint32_t>();
				const auto points = read.get<std::uint16_t>();
				const auto length = read.get<std::uint32_t>();
				const auto data = read.position();
				const auto stride = Pose::detail::Offset(desc, 0);
				if (!read.ok || !length || length != points * stride + std::size_t{ 6 } * triangles || length > block.size() - data) {
					return false;
				}
				const bool full = desc >> 54 & 1, normals = desc >> 47 & 1, tangents = desc >> 48 & 1, skinned = desc >> 50 & 1;
				const auto normal = Pose::detail::Offset(desc, 4), tangent = Pose::detail::Offset(desc, 5), weight = Pose::detail::Offset(desc, 7);
				if (stride < (full ? 16u : 8u) || (normals && normal + 4 > stride) || (tangents && tangent + 4 > stride) || (skinned && weight + 12 > stride)) {
					return false;
				}
				const auto&      by = place[i];
				Parts::Transform turn = by;
				turn.move = {};
				std::array<float, 3> low{ 1e30f, 1e30f, 1e30f }, high{ -1e30f, -1e30f, -1e30f };
				std::vector<std::uint8_t> out(block.begin(), block.begin() + static_cast<std::ptrdiff_t>(data));
				for (std::uint32_t v = 0; v < points; ++v) {
					auto* const          from = block.data() + data + v * stride;
					std::array<float, 3> point{};
					float                side = 0;  // the bitangent's first part, kept beside the point
					if (full) {
						std::memcpy(&point, from, sizeof(point));
						std::memcpy(&side, from + 12, sizeof(side));
					} else {
						std::array<std::uint16_t, 4> half;
						std::memcpy(&half, from, sizeof(half));
						point = { Parts::FromHalf(half[0]), Parts::FromHalf(half[1]), Parts::FromHalf(half[2]) };
						side = Parts::FromHalf(half[3]);
					}
					point = Pose::Move(by, point);
					for (std::size_t k = 0; k < 3; ++k) {
						low[k] = (std::min)(low[k], point[k]);
						high[k] = (std::max)(high[k], point[k]);
					}
					if (normals && tangents) {
						const auto from255 = [](std::uint8_t a_byte) { return a_byte / 127.5f - 1; };
						auto       way = Pose::Move(turn, { side, from255(from[normal + 3]), from255(from[tangent + 3]) });
						const auto scale = by.scale > 0 ? by.scale : 1;
						for (auto& value : way) {
							value = std::clamp(value / scale, -1.0f, 1.0f);
						}
						side = way[0];
						from[normal + 3] = static_cast<std::uint8_t>(std::lround((way[1] + 1) * 127.5f));
						from[tangent + 3] = static_cast<std::uint8_t>(std::lround((way[2] + 1) * 127.5f));
					}
					if (normals) {
						Pose::detail::TurnBytes(from + normal, by);
					}
					if (tangents) {
						Pose::detail::TurnBytes(from + tangent, by);
					}
					if (full) {
						std::memcpy(from, &point, sizeof(point));
						std::memcpy(from + 12, &side, sizeof(side));
					} else {
						const std::array<std::uint16_t, 4> half{ Pose::ToHalf(point[0]), Pose::ToHalf(point[1]), Pose::ToHalf(point[2]), Pose::ToHalf(side) };
						std::memcpy(from, &half, sizeof(half));
					}
					if (skinned) {
						out.insert(out.end(), from, from + weight);
						out.insert(out.end(), from + weight + 12, from + stride);
					} else {
						out.insert(out.end(), from, from + stride);
					}
				}
				const auto faces = data + points * stride;
				out.insert(out.end(), block.begin() + static_cast<std::ptrdiff_t>(faces), block.begin() + static_cast<std::ptrdiff_t>(faces + std::size_t{ 6 } * triangles));
				if (skinned) {
					// Three fours of bytes less for each point, and what came after the weights is that much earlier.
					for (int part = 1; part < 11; ++part) {
						if (Pose::detail::Offset(desc, part) > weight) {
							desc -= std::uint64_t{ 3 } << (4 * part);
						}
					}
					desc &= ~(std::uint64_t{ 15 } << 28);
					desc &= ~(std::uint64_t{ 1 } << 50);
					desc -= 3;
					Pose::detail::Put(out, descAt, desc);
					Pose::detail::Put(out, data - 4, static_cast<std::uint32_t>(length - points * 12u));
				}
				Pose::detail::Put(out, skinAt, std::int32_t{ -1 });
				if (low[0] <= high[0]) {
					Pose::detail::Put(out, skinAt - 16, std::array{ (low[0] + high[0]) / 2, (low[1] + high[1]) / 2, (low[2] + high[2]) / 2, std::hypot(high[0] - low[0], high[1] - low[1], high[2] - low[2]) / 2 });
				}
				Pose::detail::Put(out, at[i], std::array<float, 3>{});
				Pose::detail::Put(out, at[i] + 12, Parts::Transform{}.turn);
				Pose::detail::Put(out, at[i] + 48, 1.0f);
				block = std::move(out);
			} else if (at[i]) {
				Pose::detail::Put(block, at[i], std::array<float, 3>{});
				Pose::detail::Put(block, at[i] + 12, Parts::Transform{}.turn);
				Pose::detail::Put(block, at[i] + 48, 1.0f);
			} else if (kind(i) == "BSLightingShaderProperty") {
				Reader read{ block };
				read.take(8);  // shader type, name
				read.take(std::size_t{ 4 } * read.get<std::uint32_t>() + 4);
				const auto flagsAt = read.position();
				const auto flags = read.get<std::uint32_t>();
				if (read.ok) {
					Pose::detail::Put(block, flagsAt, flags & ~std::uint32_t{ 2 });  // not skinned
				}
			}
		}

		// The shapes become plain ones.
		auto plain = static_cast<std::uint16_t>(std::ranges::find(types, "BSTriShape") - types.begin());
		bool renamed = false;
		for (std::uint32_t i = 0; i < count; ++i) {
			if (kind(i) != "BSSubIndexTriShape" && kind(i) != "BSMeshLODTriShape") {
				continue;
			}
			if (plain == types.size()) {
				types.emplace_back("BSTriShape");
				renamed = true;
			}
			Reader read{ blocks[i], at[i] + 52 + 4 + 16 + 12 + 8 + 4 + 2 };
			const auto length = read.get<std::uint32_t>();
			blocks[i].resize(read.position() + length);
			type[i] = plain;
		}

		std::vector<std::uint8_t> out(a_file.begin(), a_file.begin() + static_cast<std::ptrdiff_t>(typesAt));
		const auto                put = [&](const auto& a_value) {
			const auto from = reinterpret_cast<const std::uint8_t*>(&a_value);
			out.insert(out.end(), from, from + sizeof(a_value));
		};
		if (renamed) {
			put(static_cast<std::uint16_t>(types.size()));
			for (const auto& name : types) {
				put(static_cast<std::uint32_t>(name.size()));
				out.insert(out.end(), name.begin(), name.end());
			}
		} else {
			Reader old{ bytes, typesAt };
			old.texts(old.get<std::uint16_t>());
			out.insert(out.end(), a_file.begin() + static_cast<std::ptrdiff_t>(typesAt), a_file.begin() + static_cast<std::ptrdiff_t>(old.position()));
		}
		for (const auto value : type) {
			put(value);
		}
		for (const auto& block : blocks) {
			put(static_cast<std::uint32_t>(block.size()));
		}
		{
			Reader old{ bytes, stringsAt };
			const auto many = old.get<std::uint32_t>();
			old.take(4);
			old.texts(many);
			old.take(std::size_t{ 4 } * old.get<std::uint32_t>());
			out.insert(out.end(), a_file.begin() + static_cast<std::ptrdiff_t>(stringsAt), a_file.begin() + static_cast<std::ptrdiff_t>(old.position()));
		}
		for (const auto& block : blocks) {
			out.insert(out.end(), block.begin(), block.end());
		}
		out.insert(out.end(), footer.begin(), footer.end());
		a_file = std::move(out);
		return true;
	}
}
