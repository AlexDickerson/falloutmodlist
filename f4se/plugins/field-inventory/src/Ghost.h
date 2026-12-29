#pragma once

// Draws the side or front of a model as a picture that is only a mask, for the empty places of the panel. PrismaUI
// can't show a model see-through, and it only shows a few models at once. No game dependency, so it is tested
// without the game.

#include "Parts.h"

namespace Ghost
{
	enum class View
	{
		kSide,   // of a gun, with the muzzle on the right
		kFront,  // of what is worn
		kTop     // of a blade, which lies flat, with the point on the right
	};

	struct Mask
	{
		std::uint32_t             width{ 0 };
		std::uint32_t             height{ 0 };
		std::vector<std::uint8_t> strength;  // 0 is nothing, row by row from the top
	};

	struct Corner
	{
		float across{ 0 };
		float up{ 0 };
		float near{ 0 };
		float light{ 0 };
	};

	using Triangle = std::array<Corner, 3>;

	inline std::array<float, 3> Turned(const Parts::Transform& a_place, const std::array<float, 3>& a_way)
	{
		std::array<float, 3> out{};
		for (std::size_t i = 0; i < 3; ++i) {
			for (std::size_t j = 0; j < 3; ++j) {
				out[i] += a_place.turn[i][j] * a_way[j];
			}
		}
		return out;
	}

	// a_shape is a shape of a model that ReadModel accepted, so its points are known to be complete.
	inline void Add(std::vector<Triangle>& a_to, Parts::Bytes a_file, const Parts::Shape& a_shape, const Parts::Transform& a_place, View a_view)
	{
		Parts::Reader in{ a_file, a_shape.flags };
		in.take(4 + 52 + 4 + 16 + 4 + 4 + 4);  // flags, place, collision, size, skin, shader, transparency
		const auto  points = in.get<std::uint64_t>();
		const auto  triangles = in.get<std::uint32_t>();
		const auto  count = in.get<std::uint16_t>();
		in.take(4);
		const auto  stride = static_cast<std::size_t>(points & 15) * 4;
		const auto  normalAt = static_cast<std::size_t>(points >> 16 & 15) * 4;
		const bool  exact = points >> 54 & 1;
		const bool  normals = points >> 47 & 1 && normalAt + 3 <= stride;
		const auto* data = in.take(count * stride);
		if (!data) {
			return;
		}

		std::vector<Corner> corners(count);
		for (std::size_t i = 0; i < count; ++i) {
			Parts::Reader    point{ { data + i * stride, stride } };
			Parts::Transform at;
			if (exact) {
				at.move = point.get<std::array<float, 3>>();
			} else {
				for (auto& value : at.move) {
					value = Parts::FromHalf(point.get<std::uint16_t>());
				}
			}
			const auto           spot = Parts::Join(a_place, at).move;
			std::array<float, 3> way{ 0.6f, 0.6f, 0.5f };
			if (normals) {
				for (std::size_t axis = 0; axis < 3; ++axis) {
					way[axis] = static_cast<float>(data[i * stride + normalAt + axis]) / 127.5f - 1;
				}
				way = Turned(a_place, way);
			}
			// To the right, up and towards us.
			const auto seen = [a_view](const std::array<float, 3>& a_in) -> std::array<float, 3> {
				switch (a_view) {
				case View::kSide:
					return { a_in[1], a_in[2], a_in[0] };
				case View::kTop:
					return { a_in[1], -a_in[0], a_in[2] };
				default:
					return { -a_in[0], a_in[2], a_in[1] };
				}
			};
			const auto to = seen(spot), facing = seen(way);
			corners[i] = { to[0], to[1], to[2], std::clamp(0.45f * facing[2] + 0.65f * facing[1] - 0.35f * facing[0], 0.0f, 1.0f) };
		}
		for (std::uint32_t i = 0; i < triangles; ++i) {
			const auto index = in.get<std::array<std::uint16_t, 3>>();
			if (!in.ok || std::ranges::any_of(index, [&](auto a_index) { return a_index >= count; })) {
				return;
			}
			a_to.push_back({ corners[index[0]], corners[index[1]], corners[index[2]] });
		}
	}

	// The picture fits into a_width by a_height and has no empty edges.
	inline Mask Paint(const std::vector<Triangle>& a_triangles, std::uint32_t a_width, std::uint32_t a_height)
	{
		constexpr std::uint32_t FINE{ 3 };  // drawn this much larger, then made smaller for smooth edges
		constexpr float         EMPTY{ -1e30f };
		float                   left = 1e30f, right = -1e30f, low = 1e30f, high = -1e30f;
		for (const auto& triangle : a_triangles) {
			for (const auto& corner : triangle) {
				if (!std::isfinite(corner.across + corner.up + corner.near)) {
					return {};
				}
				left = (std::min)(left, corner.across);
				right = (std::max)(right, corner.across);
				low = (std::min)(low, corner.up);
				high = (std::max)(high, corner.up);
			}
		}
		if (!(right - left > 0.001f) || !(high - low > 0.001f) || !a_width || !a_height) {
			return {};
		}
		const float size = (std::min)(a_width / (right - left), a_height / (high - low));
		Mask        out;
		out.width = std::clamp(static_cast<std::uint32_t>(std::ceil((right - left) * size)), 1u, a_width);
		out.height = std::clamp(static_cast<std::uint32_t>(std::ceil((high - low) * size)), 1u, a_height);

		const int          wide = static_cast<int>(out.width * FINE), tall = static_cast<int>(out.height * FINE);
		std::vector<float> near(static_cast<std::size_t>(wide) * tall, EMPTY), light(near.size());
		for (const auto& triangle : a_triangles) {
			std::array<float, 3> x{}, y{};
			for (std::size_t i = 0; i < 3; ++i) {
				x[i] = (triangle[i].across - left) * size * FINE;
				y[i] = (high - triangle[i].up) * size * FINE;
			}
			const float area = (x[1] - x[0]) * (y[2] - y[0]) - (x[2] - x[0]) * (y[1] - y[0]);
			if (std::abs(area) < 1e-6f) {
				continue;
			}
			const auto [x0, x1] = std::minmax({ x[0], x[1], x[2] });
			const auto [y0, y1] = std::minmax({ y[0], y[1], y[2] });
			for (int row = (std::max)(0, static_cast<int>(y0)); row <= (std::min)(tall - 1, static_cast<int>(y1)); ++row) {
				for (int column = (std::max)(0, static_cast<int>(x0)); column <= (std::min)(wide - 1, static_cast<int>(x1)); ++column) {
					const float px = column + 0.5f, py = row + 0.5f;
					const float b = ((px - x[0]) * (y[2] - y[0]) - (x[2] - x[0]) * (py - y[0])) / area;
					const float c = ((x[1] - x[0]) * (py - y[0]) - (px - x[0]) * (y[1] - y[0])) / area;
					const float a = 1 - b - c;
					if (a < 0 || b < 0 || c < 0) {
						continue;
					}
					const float depth = a * triangle[0].near + b * triangle[1].near + c * triangle[2].near;
					const auto  at = static_cast<std::size_t>(row) * wide + column;
					if (depth > near[at]) {
						near[at] = depth;
						light[at] = a * triangle[0].light + b * triangle[1].light + c * triangle[2].light;
					}
				}
			}
		}

		// Brighter lines where something ends or stands in front of something else, so the shape reads when it is faint.
		const float step = 0.012f * (std::max)(right - left, high - low);
		const auto  edge = [&](int a_column, int a_row, float a_depth) {
			for (const auto& [dx, dy] : { std::pair{ 2, 0 }, std::pair{ -2, 0 }, std::pair{ 0, 2 }, std::pair{ 0, -2 } }) {
				const int column = a_column + dx, row = a_row + dy;
				if (column < 0 || row < 0 || column >= wide || row >= tall || a_depth - near[static_cast<std::size_t>(row) * wide + column] > step) {
					return true;
				}
			}
			return false;
		};
		out.strength.resize(static_cast<std::size_t>(out.width) * out.height);
		for (int row = 0; row < tall; row += FINE) {
			for (int column = 0; column < wide; column += FINE) {
				float sum = 0;
				for (int fine = 0; fine < static_cast<int>(FINE * FINE); ++fine) {
					const int  x = column + fine % static_cast<int>(FINE), y = row + fine / static_cast<int>(FINE);
					const auto at = static_cast<std::size_t>(y) * wide + x;
					if (near[at] > EMPTY) {
						sum += edge(x, y, near[at]) ? 1.0f : 0.25f + 0.55f * light[at];
					}
				}
				out.strength[static_cast<std::size_t>(row / FINE) * out.width + column / FINE] = static_cast<std::uint8_t>(sum * 255 / (FINE * FINE) + 0.5f);
			}
		}
		return out;
	}

	// The files are the parts of one gun, or pieces that are worn together. Empty if one of them can't be read.
	inline Mask Draw(const std::vector<std::vector<std::uint8_t>>& a_files, View a_view, std::uint32_t a_width, std::uint32_t a_height)
	{
		std::vector<Parts::Model> parts;
		for (const auto& file : a_files) {
			auto part = Parts::ReadModel(file);
			if (!part) {
				return {};
			}
			parts.push_back(std::move(*part));
		}
		const auto            places = Parts::Assemble(parts);
		std::vector<Triangle> triangles;
		for (std::size_t i = 0; i < parts.size(); ++i) {
			const auto& start = parts[i].needs.empty() || !places[i] ? parts[i].own : *places[i];
			for (const auto& shape : parts[i].shapes) {
				Add(triangles, a_files[i], shape, Parts::Join(start, shape.place), a_view);
			}
		}
		return Paint(triangles, a_width, a_height);
	}
}
