#pragma once

// Where the parts of a gun go. PrismaUI joins the parts itself, but not quite as the game does: it keeps the
// position a part's model file has of its own, which the game drops when it attaches the part, and it leaves out
// models without a shape, which many guns use as the base that everything plugs into. So this reads the
// attachment points from the model files, works out where the game puts each part, and writes a small model that
// offers PrismaUI exactly those places. No game dependency, so it is tested without the game.

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <map>
#include <optional>
#include <span>
#include <string>
#include <string_view>
#include <vector>

namespace Parts
{
	using Bytes = std::span<const std::uint8_t>;

	// Turn, then scale, then move.
	struct Transform
	{
		std::array<std::array<float, 3>, 3> turn{ { { 1, 0, 0 }, { 0, 1, 0 }, { 0, 0, 1 } } };
		std::array<float, 3>                move{};
		float                               scale{ 1 };
	};

	// a_inner first, then a_outer.
	inline Transform Join(const Transform& a_outer, const Transform& a_inner)
	{
		Transform out;
		for (std::size_t i = 0; i < 3; ++i) {
			out.move[i] = a_outer.move[i];
			for (std::size_t j = 0; j < 3; ++j) {
				out.move[i] += a_outer.scale * a_outer.turn[i][j] * a_inner.move[j];
				out.turn[i][j] = 0;
				for (std::size_t k = 0; k < 3; ++k) {
					out.turn[i][j] += a_outer.turn[i][k] * a_inner.turn[k][j];
				}
			}
		}
		out.scale = a_outer.scale * a_inner.scale;
		return out;
	}

	inline Transform Inverse(const Transform& a_in)
	{
		Transform out;
		out.scale = 1 / a_in.scale;
		for (std::size_t i = 0; i < 3; ++i) {
			out.move[i] = 0;
			for (std::size_t j = 0; j < 3; ++j) {
				out.turn[i][j] = a_in.turn[j][i];
				out.move[i] -= out.scale * a_in.turn[j][i] * a_in.move[j];
			}
		}
		return out;
	}

	inline Transform FromQuaternion(float w, float x, float y, float z)
	{
		Transform   out;
		const float length = w * w + x * x + y * y + z * z;
		const float s = length > 1e-8f ? 2 / length : 0;
		out.turn = { { { 1 - s * (y * y + z * z), s * (x * y - w * z), s * (x * z + w * y) },
			{ s * (x * y + w * z), 1 - s * (x * x + z * z), s * (y * z - w * x) },
			{ s * (x * z - w * y), s * (y * z + w * x), 1 - s * (x * x + y * y) } } };
		return out;
	}

	inline std::array<float, 4> ToQuaternion(const Transform& a_in)
	{
		const auto& m = a_in.turn;
		const auto  root = [](float a_value) { return std::sqrt((std::max)(0.0f, a_value)) / 2; };
		// Start from the largest part, so that nothing is divided by a number close to zero.
		const std::array<float, 4> size{ root(1 + m[0][0] + m[1][1] + m[2][2]), root(1 + m[0][0] - m[1][1] - m[2][2]),
			root(1 - m[0][0] + m[1][1] - m[2][2]), root(1 - m[0][0] - m[1][1] + m[2][2]) };
		const auto  largest = std::max_element(size.begin(), size.end()) - size.begin();
		const float s = 1 / (4 * size[largest]);
		const float x = m[2][1] - m[1][2], y = m[0][2] - m[2][0], z = m[1][0] - m[0][1];
		const float xy = m[0][1] + m[1][0], xz = m[0][2] + m[2][0], yz = m[1][2] + m[2][1];
		switch (largest) {
		case 0:
			return { size[0], x * s, y * s, z * s };
		case 1:
			return { x * s, size[1], xy * s, xz * s };
		case 2:
			return { y * s, xy * s, size[2], yz * s };
		default:
			return { z * s, xz * s, yz * s, size[3] };
		}
	}

	// Reads numbers and text in order. After the end of the data everything is zero and ok is false.
	class Reader
	{
	public:
		explicit Reader(Bytes a_data, std::size_t a_at = 0) :
			data(a_data), at(a_at)
		{}

		template <class T>
		T get()
		{
			T value{};
			if (const auto from = take(sizeof(T))) {
				std::memcpy(&value, from, sizeof(T));
			}
			return value;
		}

		const std::uint8_t* take(std::size_t a_size)
		{
			ok = ok && at <= data.size() && a_size <= data.size() - at;
			if (!ok) {
				return nullptr;
			}
			at += a_size;
			return data.data() + at - a_size;
		}

		std::string text(std::size_t a_size)
		{
			const auto  from = take(a_size);
			std::string out(from ? reinterpret_cast<const char*>(from) : "", from ? a_size : 0);
			while (!out.empty() && out.back() == '\0') {
				out.pop_back();
			}
			return out;
		}
		std::string text() { return text(get<std::uint32_t>()); }

		std::vector<std::string> texts(std::size_t a_count)
		{
			std::vector<std::string> out;
			while (ok && out.size() < a_count) {
				out.push_back(text());
			}
			return out;
		}

		Transform transform()  // as in the nodes of a model
		{
			Transform out;
			out.move = get<std::array<float, 3>>();
			out.turn = get<std::array<std::array<float, 3>, 3>>();
			out.scale = get<float>();
			return out;
		}

		std::size_t position() const { return at; }
		bool        ok{ true };

	private:
		Bytes       data;
		std::size_t at;
	};

	// Attachment points are called P-Mag on the gun and C-Mag on the magazine.
	inline std::string PointName(std::string_view a_name)
	{
		if (a_name.size() > 2 && a_name[1] == '-' && std::string_view{ "PpCc" }.contains(a_name[0])) {
			a_name.remove_prefix(2);
		}
		std::string out{ a_name };
		for (char& c : out) {
			c = c >= 'A' && c <= 'Z' ? static_cast<char>(c + 32) : c;
		}
		return out;
	}

	struct Point
	{
		std::string name;
		Transform   place;
	};

	struct Box
	{
		std::array<float, 3> low{ 1e30f, 1e30f, 1e30f };
		std::array<float, 3> high{ -1e30f, -1e30f, -1e30f };

		void Add(const std::array<float, 3>& a_point)
		{
			for (std::size_t i = 0; i < 3; ++i) {
				low[i] = (std::min)(low[i], a_point[i]);
				high[i] = (std::max)(high[i], a_point[i]);
			}
		}
		bool  Empty() const { return low[0] > high[0]; }
		float Size(std::size_t a_axis) const { return high[a_axis] - low[a_axis]; }
		float Radius() const { return std::hypot(Size(0), Size(1), Size(2)) / 2; }
	};

	struct Shape
	{
		Transform   place;  // seen from the model's first node
		Box         box{};
		std::string material{};
		std::size_t flags{ 0 };  // where in the file its flags are; the lowest bit hides it
		std::vector<std::array<float, 3>> points{};  // the corners of its triangles
		std::vector<std::array<std::uint16_t, 3>> triangles{};  // by the numbers of their corners
	};

	// Every shape in the file, also those that can't be seen.
	struct Piece
	{
		std::string name;
		std::size_t flags{ 0 };
	};

	// What is worn hangs on bones, and its file says where they hold it. This is that place for one shape.
	struct Held
	{
		std::size_t at{ 0 };  // where in the file the shape's own position is
		Transform   place;    // what that position would have to be
	};

	struct Model
	{
		Transform                own;     // the position of the whole model, which the game drops for attached parts
		std::vector<Point>       offers;  // where other parts plug in
		std::vector<std::string> needs;   // what this part plugs into
		std::vector<std::string> materials;
		std::vector<Shape>       shapes;  // what can be seen, in PrismaUI's order
		bool                     shape{ false };
		std::vector<Piece>       pieces;
		std::size_t              ownAt{ 0 };  // where in the file the position of the whole model is
		std::vector<Held>        held{};
		std::vector<std::size_t> needsAt{};  // where in the file the names in "needs" begin
		std::string              hangs{};    // the skeleton's bone that the whole model is worn on, if it isn't skinned
		std::map<std::string, Transform> nodes{};  // where the nodes are, seen from the first one
		std::size_t              namesAt{ 0 };  // where in the file the list of its names begins, with their number
		// How the model says it lies in an inventory, as turns about x, y and z.
		std::optional<std::array<float, 3>> marker{};
		std::vector<std::size_t> glowAt{};  // where in the file each material's glow is: a color and how strong
	};

	// Positions are half precision numbers in most models.
	inline float FromHalf(std::uint16_t a_half)
	{
		const int   exponent = (a_half >> 10) & 31;
		const float digits = static_cast<float>(a_half & 1023);
		const float value = exponent ? std::ldexp(1024 + digits, exponent - 25) : std::ldexp(digits, -24);
		return a_half & 0x8000 ? -value : value;
	}

	// The rest of a shape, after its position. Empty for a shape without points of its own.
	inline Box ReadPoints(Reader& a_block, std::vector<std::array<float, 3>>& a_points, std::vector<std::array<std::uint16_t, 3>>& a_triangles)
	{
		const auto points = a_block.get<std::uint64_t>();  // what is stored for each point
		const auto triangles = a_block.get<std::uint32_t>();
		const auto count = a_block.get<std::uint16_t>();
		const auto bytes = a_block.get<std::uint32_t>();
		const auto stride = static_cast<std::size_t>(points & 15) * 4;
		const bool exact = points >> 54 & 1;
		Box        out;
		if (!(points >> 44 & 1) || stride < (exact ? 12u : 6u) || !triangles || bytes != count * stride + std::size_t{ 6 } * triangles) {
			return out;
		}
		for (std::size_t i = 0; i < count; ++i) {
			Reader point{ { a_block.take(stride), a_block.ok ? stride : 0 } };
			if (!a_block.ok) {
				return {};
			}
			std::array<float, 3> at{};
			if (exact) {
				at = point.get<std::array<float, 3>>();
			} else {
				const auto half = point.get<std::array<std::uint16_t, 3>>();
				at = { FromHalf(half[0]), FromHalf(half[1]), FromHalf(half[2]) };
			}
			out.Add(at);
			a_points.push_back(at);
		}
		for (std::uint32_t i = 0; i < triangles; ++i) {
			const auto corners = a_block.get<std::array<std::uint16_t, 3>>();
			if (a_block.ok && corners[0] < count && corners[1] < count && corners[2] < count) {
				a_triangles.push_back(corners);
			}
		}
		return out;
	}

	inline std::optional<Model> ReadModel(Bytes a_file)
	{
		const std::string_view text{ reinterpret_cast<const char*>(a_file.data()), a_file.size() };
		const auto             line = text.substr(0, 100).find('\n');
		if (!text.starts_with("Gamebryo File Format") || line == std::string_view::npos) {
			return std::nullopt;
		}
		Reader in{ a_file, line + 1 };
		in.take(4 + 1 + 4);  // version, byte order, user version
		const auto count = in.get<std::uint32_t>();
		const auto stream = in.get<std::uint32_t>();
		for (int i = 0; i < (stream >= 130 ? 4 : 3); ++i) {
			in.take(in.get<std::uint8_t>());  // who exported it, and how
		}
		const auto types = in.texts(in.get<std::uint16_t>());
		if (!in.ok || stream != 130 || count > a_file.size() / 6) {
			return std::nullopt;
		}
		std::vector<std::uint16_t> type(count);
		std::vector<std::uint32_t> size(count);
		for (auto& value : type) {
			value = in.get<std::uint16_t>();
		}
		for (auto& value : size) {
			value = in.get<std::uint32_t>();
		}
		const auto namesAt = in.position();
		const auto strings = in.get<std::uint32_t>();
		in.take(4);
		const auto names = in.texts(strings);
		in.take(std::size_t{ 4 } * in.get<std::uint32_t>());
		if (!in.ok) {
			return std::nullopt;
		}

		struct Node
		{
			std::string               name;
			Transform                 place;
			std::vector<std::int32_t> children;
			bool                      hidden{ false };
			Box                       box{};  // of a shape
			std::vector<std::array<float, 3>> points{};
			std::vector<std::array<std::uint16_t, 3>> triangles{};
			std::uint32_t             shader{ 0 };
			std::size_t               flags{ 0 };
			std::int32_t              skin{ -1 };  // of a shape
			std::size_t               at{ 0 };     // where in the file its position is
		};
		struct Skin
		{
			std::int32_t data{ -1 };
			std::int32_t bone{ -1 };  // the first one. All of them hold the shape in the same place while it isn't animated
		};
		std::map<std::int32_t, Skin>                 skins;
		std::map<std::int32_t, Transform>            holds;      // where the first bone has the shape, by skin data
		std::map<std::uint32_t, std::string>         materials;  // by shader
		std::map<std::int32_t, Node>                 nodes;
		std::vector<std::pair<std::string, Point>> offers;  // with the node they are relative to
		Model                                        out;
		out.namesAt = namesAt;

		std::size_t start = in.position();
		for (std::uint32_t i = 0; i < count; start += size[i++]) {
			const std::string_view kind = type[i] < types.size() ? std::string_view{ types[type[i]] } : std::string_view{};
			Reader                 block{ a_file, start };
			if (kind.ends_with("Node")) {
				const auto name = block.get<std::uint32_t>();
				block.take(std::size_t{ 4 } * block.get<std::uint32_t>() + 4);  // extra data, controller
				const bool hidden = block.get<std::uint32_t>() & 1;
				if (i == 0) {
					out.ownAt = block.position();
				}
				Node       node{ name < names.size() ? names[name] : "", block.transform(), {}, hidden };
				block.take(4);
				for (auto left = block.get<std::uint32_t>(); left && block.ok; --left) {
					node.children.push_back(block.get<std::int32_t>());
				}
				if (block.ok) {
					nodes.emplace(i, std::move(node));
				}
			} else if (kind == "BSTriShape" || kind == "BSSubIndexTriShape" || kind == "BSMeshLODTriShape") {
				out.shape = true;
				const auto name = block.get<std::uint32_t>();
				block.take(std::size_t{ 4 } * block.get<std::uint32_t>() + 4);
				const auto flags = block.position();
				const bool hidden = block.get<std::uint32_t>() & 1;
				const auto at = block.position();
				Node       node{ "", block.transform(), {}, hidden };
				node.at = at;
				block.take(4 + 16);  // collision, size
				node.skin = block.get<std::int32_t>();
				if (block.ok) {
					out.pieces.push_back({ name < names.size() ? names[name] : "", flags });
				}
				const auto shader = block.get<std::uint32_t>();
				node.shader = shader;
				node.flags = flags;
				block.take(4);
				const bool glow = shader < count && type[shader] < types.size() && types[type[shader]] == "BSEffectShaderProperty";
				if (!glow) {  // glass and flames don't count for the size
					node.box = ReadPoints(block, node.points, node.triangles);
				}
				if (!node.box.Empty()) {
					nodes.emplace(i, std::move(node));
				}
			} else if (kind == "NiStringExtraData") {
				const auto name = block.get<std::uint32_t>();
				const auto value = block.get<std::uint32_t>();
				if (block.ok && name < names.size() && value < names.size() && names[name] == "Prn") {
					out.hangs = names[value];
				}
			} else if (kind == "BSInvMarker") {
				block.take(4);
				const auto turns = block.get<std::array<std::uint16_t, 3>>();
				if (block.ok) {
					out.marker = { turns[0] / 1000.0f, turns[1] / 1000.0f, turns[2] / 1000.0f };
				}
			} else if (kind == "BSSkin::Instance") {
				block.take(4);
				Skin skin{ block.get<std::int32_t>() };
				if (block.get<std::uint32_t>()) {
					skin.bone = block.get<std::int32_t>();
				}
				if (block.ok) {
					skins.emplace(i, skin);
				}
			} else if (kind == "BSSkin::BoneData") {
				if (block.get<std::uint32_t>()) {
					block.take(16);  // size
					Transform hold;
					hold.turn = block.get<decltype(hold.turn)>();
					hold.move = block.get<decltype(hold.move)>();
					hold.scale = block.get<float>();
					if (block.ok) {
						holds.emplace(i, hold);
					}
				}
			} else if (kind == "BSLightingShaderProperty") {
				block.take(4);
				if (const auto name = block.get<std::uint32_t>(); block.ok && name < names.size()) {
					materials.emplace(i, names[name]);
					block.take(std::size_t{ 4 } * block.get<std::uint32_t>() + 4);  // extra data, controller
					block.take(8 + 16 + 4);                                          // flags, where its textures lie, texture set
					if (block.ok && block.position() + 16 <= start + size[i] && block.position() + 16 <= a_file.size()) {
						out.glowAt.push_back(block.position());
					}
				}
			} else if (kind == "BSConnectPoint::Parents") {
				block.take(4);
				for (auto left = block.get<std::uint32_t>(); left && block.ok; --left) {
					const auto parent = block.text();
					Point      point{ PointName(block.text()), {} };
					const auto q = block.get<std::array<float, 4>>();
					point.place = FromQuaternion(q[0], q[1], q[2], q[3]);
					point.place.move = block.get<std::array<float, 3>>();
					const auto scale = block.get<float>();
					point.place.scale = scale > 0 ? scale : 1;
					if (block.ok) {
						offers.emplace_back(parent, std::move(point));
					}
				}
			} else if (kind == "BSConnectPoint::Children") {
				block.take(4 + 1);
				for (auto left = block.get<std::uint32_t>(); left && block.ok; --left) {
					out.needsAt.push_back(block.position() + 4);
					out.needs.push_back(PointName(block.text()));
				}
			}
		}

		// Where the nodes are inside the model, seen from its first node.
		std::map<std::string, Transform>                places;
		std::map<std::int32_t, Transform>               bones;  // the same by number
		struct Hung
		{
			std::int32_t skin;
			std::size_t  at;
			Transform    parent;
		};
		std::vector<Hung> hung;
		struct Open
		{
			std::int32_t index;
			Transform    place;
			bool         hidden;
			Transform    parent{};
		};
		std::vector<Open> open;
		if (const auto first = nodes.find(0); first != nodes.end()) {
			out.own = first->second.place;
			if (!(out.own.scale > 0)) {
				return std::nullopt;
			}
			open.push_back({ 0, {}, first->second.hidden });
		}
		while (!open.empty()) {
			const auto [index, place, hidden, parent] = open.back();
			open.pop_back();
			const auto node = nodes.extract(index);  // each node once, even if the file links it twice
			if (node.empty()) {
				continue;
			}
			if (!node.mapped().box.Empty()) {
				if (node.mapped().skin >= 0) {
					hung.push_back({ node.mapped().skin, node.mapped().at, parent });
				}
				if (!hidden) {
					const auto material = materials.find(node.mapped().shader);
					out.shapes.push_back({ place, node.mapped().box, material != materials.end() ? material->second : "", node.mapped().flags, std::move(node.mapped().points), std::move(node.mapped().triangles) });
				}
				continue;
			}
			places.emplace(node.mapped().name, place);
			bones.emplace(index, place);
			for (const auto child : node.mapped().children) {
				if (const auto found = nodes.find(child); found != nodes.end()) {
					open.push_back({ child, Join(place, found->second.place), hidden || found->second.hidden, place });
				}
			}
		}
		for (const auto& [index, at, parent] : hung) {
			const auto skin = skins.find(index);
			const auto bone = skin == skins.end() ? bones.end() : bones.find(skin->second.bone);
			const auto hold = skin == skins.end() ? holds.end() : holds.find(skin->second.data);
			if (bone != bones.end() && hold != holds.end() && parent.scale > 0) {
				out.held.push_back({ at, Join(Inverse(parent), Join(bone->second, hold->second)) });
			}
		}
		for (auto& [parent, point] : offers) {
			if (const auto found = places.find(parent); found != places.end()) {
				point.place = Join(found->second, point.place);
			}
			out.offers.push_back(std::move(point));
		}

		out.nodes = std::move(places);

		for (const auto& name : names) {
			if (const auto lower = PointName(name); lower.ends_with(".bgsm")) {
				out.materials.push_back(name);
			}
		}
		return out;
	}

	// Where the game puts each part, seen from the first one. A part plugs into the part that offers its point;
	// if several do, into the one furthest down the chain. Parts with nothing to plug into have no place.
	inline std::vector<std::optional<Transform>> Assemble(const std::vector<Model>& a_parts)
	{
		struct Link
		{
			std::size_t      parent{ 0 };
			const Transform* place{ nullptr };
			int              depth{ -1 };
		};
		std::vector<Link> links(a_parts.size());
		if (!links.empty()) {
			links[0].depth = 0;
		}
		const auto under = [&](std::size_t a_part, std::size_t a_other) {
			for (std::size_t steps = 0; steps <= links.size(); ++steps) {
				if (a_part == a_other) {
					return true;
				}
				if (!links[a_part].place) {
					return false;
				}
				a_part = links[a_part].parent;
			}
			return true;
		};

		bool changed = true;
		for (std::size_t round = 0; changed && round <= a_parts.size(); ++round) {
			changed = false;
			for (std::size_t i = 1; i < a_parts.size(); ++i) {
				Link best;
				for (const auto& need : a_parts[i].needs) {
					for (std::size_t j = 0; j < a_parts.size(); ++j) {
						if (links[j].depth < 0 || links[j].depth + 1 <= best.depth || under(j, i)) {
							continue;
						}
						// A model may list a name twice; the last one counts.
						const auto& offers = a_parts[j].offers;
						const auto  found = std::find_if(offers.rbegin(), offers.rend(), [&](const Point& a_point) { return a_point.name == need; });
						if (found != offers.rend()) {
							best = { j, &found->place, links[j].depth + 1 };
						}
					}
					if (best.place) {
						break;
					}
				}
				if (best.place && (best.place != links[i].place || best.depth != links[i].depth)) {
					links[i] = best;
					changed = true;
				}
			}
		}

		std::vector<std::optional<Transform>> out(a_parts.size());
		for (std::size_t i = 0; i < a_parts.size(); ++i) {
			if (i != 0 && !links[i].place) {
				continue;
			}
			Transform   place;
			std::size_t steps = 0;
			for (auto part = i; links[part].place && steps <= links.size(); part = links[part].parent, ++steps) {
				place = Join(*links[part].place, place);
			}
			if (steps <= links.size()) {
				out[i] = place;
			}
		}
		return out;
	}

	// The points to offer PrismaUI so that every part ends up in its place. PrismaUI applies a model's own position
	// on top of the point, so that is taken off here.
	inline std::vector<Point> Places(const std::vector<Model>& a_parts)
	{
		const auto         places = Assemble(a_parts);
		std::vector<Point> out;
		for (std::size_t i = 0; i < a_parts.size(); ++i) {
			if (!a_parts[i].shape || a_parts[i].needs.empty() || !places[i]) {
				continue;
			}
			const auto& name = a_parts[i].needs.front();
			if (std::none_of(out.begin(), out.end(), [&](const Point& a_point) { return a_point.name == name; })) {
				out.push_back({ name, Join(*places[i], Inverse(a_parts[i].own)) });
			}
		}
		return out;
	}

	// The box around one shape of a part that starts at this place.
	inline Box Around(const Transform& a_start, const Shape& a_shape)
	{
		const auto place = Join(a_start, a_shape.place);
		Box        out;
		for (int corner = 0; corner < 8; ++corner) {
			Transform at;
			for (std::size_t axis = 0; axis < 3; ++axis) {
				at.move[axis] = corner >> axis & 1 ? a_shape.box.high[axis] : a_shape.box.low[axis];
			}
			out.Add(Join(place, at).move);
		}
		return out;
	}

	// Where a part starts. One that plugs into nothing keeps the position of its own.
	inline const Transform& Start(const Model& a_part, const std::optional<Transform>& a_place)
	{
		return a_part.needs.empty() || !a_place ? a_part.own : *a_place;
	}

	// How PrismaUI looks at an assembled weapon.
	struct Frame
	{
		std::array<float, 3>                middle{};
		float                               radius{ 0 };
		std::array<float, 3>                size{};
		std::array<std::array<float, 3>, 3> orient{};  // to the right, away, and up
	};

	// PrismaUI fits a sphere around the model into the picture, with 12% to spare. It grows the sphere shape by
	// shape, so its size depends on their order and can't be told from the outer box alone. It turns the model to the
	// middle of the outer box, as the model's inventory marker says, or else with its longest side across.
	inline std::optional<Frame> Framed(const std::vector<Model>& a_parts)
	{
		const auto           places = Assemble(a_parts);
		Box                  all;
		std::array<float, 3> center{};
		float                radius = 0;
		for (std::size_t i = 0; i < a_parts.size(); ++i) {
			const auto& part = a_parts[i];
			for (const auto& shape : part.shapes) {
				const auto box = Around(Start(part, places[i]), shape);
				all.Add(box.low);
				all.Add(box.high);

				std::array<float, 3> middle{}, step{};
				for (std::size_t axis = 0; axis < 3; ++axis) {
					middle[axis] = (box.low[axis] + box.high[axis]) / 2;
					step[axis] = middle[axis] - center[axis];
				}
				const float away = std::hypot(step[0], step[1], step[2]), size = box.Radius();
				if (radius <= 0 || size >= away + radius) {
					center = middle;
					radius = size;
				} else if (radius < away + size) {
					const float grown = (away + radius + size) / 2;
					for (std::size_t axis = 0; axis < 3; ++axis) {
						center[axis] += step[axis] * (grown - radius) / away;
					}
					radius = grown;
				}
			}
		}
		if (all.Empty() || !(radius > 0.001f)) {
			return std::nullopt;
		}
		Frame out;
		if (const auto outer = all.Radius(); outer > 0.001f && (radius < outer / 4 || radius > outer * 4)) {
			radius = outer;
		}
		out.radius = radius;
		for (std::size_t axis = 0; axis < 3; ++axis) {
			out.middle[axis] = (all.low[axis] + all.high[axis]) / 2;
			out.size[axis] = all.Size(axis);
		}

		const auto marked = std::ranges::find_if(a_parts, [](const Model& a_part) { return a_part.marker.has_value(); });
		if (marked != a_parts.end()) {
			const auto& turns = *marked->marker;
			for (std::size_t from = 0; from < 3; ++from) {
				std::array<float, 3> v{};
				v[from] = 1;
				for (std::size_t axis = 3; axis-- > 0;) {  // about z first, then y, then x
					const float c = std::cos(-turns[axis]), s = std::sin(-turns[axis]);
					const auto  one = (axis + 1) % 3, other = (axis + 2) % 3;
					const float a = v[one], b = v[other];
					v[one] = a * c - b * s;
					v[other] = a * s + b * c;
				}
				for (std::size_t to = 0; to < 3; ++to) {
					out.orient[to][from] = v[to];
				}
			}
			return out;
		}
		const auto&       e = out.size;
		const std::size_t longest = e[0] >= e[1] && e[0] >= e[2] ? 0 : (e[1] >= e[2] ? 1 : 2);
		std::size_t       thinnest = e[0] <= e[1] && e[0] <= e[2] ? 0 : (e[1] <= e[2] ? 1 : 2);
		if (thinnest == longest) {
			thinnest = (longest + 1) % 3;
		}
		const std::size_t high = 3 - longest - thinnest;
		out.orient[0][longest] = 1;
		out.orient[1][thinnest] = (thinnest + 3 - longest) % 3 == 1 ? 1.0f : -1.0f;  // never mirrored
		out.orient[2][high] = 1;
		return out;
	}

	// A place in PrismaUI's square picture: from its middle, in parts of its side. Down is positive.
	struct Rect
	{
		float left{ 1e30f }, top{ 1e30f }, right{ -1e30f }, bottom{ -1e30f };
		std::array<float, 2> high{}, low{};  // a point of the part's own outline, above and below its middle
	};

	// Where a point of the assembled gun shows.
	inline std::array<float, 2> Seen(const Frame& a_frame, const std::array<float, 3>& a_point)
	{
		const float          camera = a_frame.radius * 1.12f / 0.26794919f;  // over the tangent of half its 30 degrees
		std::array<float, 3> seen{};
		for (std::size_t axis = 0; axis < 3; ++axis) {
			for (std::size_t to = 0; to < 3; ++to) {
				seen[to] += a_frame.orient[to][axis] * (a_point[axis] - a_frame.middle[axis]);
			}
		}
		const float scale = camera / (std::max)(camera + seen[1], a_frame.radius) / (2.24f * a_frame.radius);
		return { seen[0] * scale, -seen[2] * scale };
	}

	// A side of a triangle as it shows.
	using Edge = std::array<std::array<float, 2>, 2>;

	inline void AddEdges(const Frame& a_frame, const Model& a_part, const Transform& a_start, std::vector<Edge>& a_edges)
	{
		std::vector<std::array<float, 2>> seen;
		for (const auto& shape : a_part.shapes) {
			const auto place = Join(a_start, shape.place);
			seen.clear();
			for (const auto& point : shape.points) {
				Transform at;
				at.move = point;
				seen.push_back(Seen(a_frame, Join(place, at).move));
			}
			for (const auto& triangle : shape.triangles) {
				for (std::size_t i = 0; i < 3; ++i) {
					const std::size_t from = triangle[i], to = triangle[(i + 1) % 3];
					if (from < seen.size() && to < seen.size()) {
						a_edges.push_back({ seen[from], seen[to] });
					}
				}
			}
		}
	}

	// The highest and the lowest place where these cross a line straight down. Nothing if none does.
	inline std::optional<std::array<float, 2>> Cross(const std::vector<Edge>& a_edges, float a_across)
	{
		std::optional<std::array<float, 2>> out;
		for (const auto& [from, to] : a_edges) {
			if ((std::min)(from[0], to[0]) > a_across || (std::max)(from[0], to[0]) < a_across) {
				continue;
			}
			const float along = to[0] == from[0] ? 0 : (a_across - from[0]) / (to[0] - from[0]);
			const float down = from[1] + along * (to[1] - from[1]);
			if (!out) {
				out = { down, down };
			}
			(*out)[0] = (std::min)({ (*out)[0], down, to[0] == from[0] ? to[1] : down });
			(*out)[1] = (std::max)({ (*out)[1], down, to[0] == from[0] ? to[1] : down });
		}
		return out;
	}

	// The sides of every triangle of the gun, to find its outline.
	inline std::vector<Edge> Outline(const Frame& a_frame, const std::vector<Model>& a_parts)
	{
		const auto        places = Assemble(a_parts);
		std::vector<Edge> out;
		for (std::size_t i = 0; i < a_parts.size(); ++i) {
			AddEdges(a_frame, a_parts[i], Start(a_parts[i], places[i]), out);
		}
		return out;
	}

	// Where a part that starts at this place shows. Nothing for a part without a shape. Its lines end at a_across if
	// that is within it, or else in its middle.
	inline std::optional<Rect> OnScreen(const Frame& a_frame, const Model& a_part, const Transform& a_start)
	{
		Rect out;
		for (const auto& shape : a_part.shapes) {
			const auto box = Around(a_start, shape);
			const auto add = [&](const std::array<float, 3>& a_point) {
				const auto at = Seen(a_frame, a_point);
				out.left = (std::min)(out.left, at[0]);
				out.right = (std::max)(out.right, at[0]);
				out.top = (std::min)(out.top, at[1]);
				out.bottom = (std::max)(out.bottom, at[1]);
			};
			const auto place = Join(a_start, shape.place);
			for (const auto& point : shape.points) {
				Transform at;
				at.move = point;
				add(Join(place, at).move);
			}
			for (int corner = 0; shape.points.empty() && corner < 8; ++corner) {
				std::array<float, 3> at{};
				for (std::size_t axis = 0; axis < 3; ++axis) {
					at[axis] = corner >> axis & 1 ? box.high[axis] : box.low[axis];
				}
				add(at);
			}
		}
		if (a_part.shapes.empty()) {
			return std::nullopt;
		}
		std::vector<Edge> edges;
		AddEdges(a_frame, a_part, a_start, edges);
		const float middle = (out.left + out.right) / 2;
		// Where the part has a gap in the middle, such as two sights at the ends, the line goes to its box.
		const auto cross = Cross(edges, middle);
		out.high = { middle, cross ? (*cross)[0] : out.top };
		out.low = { middle, cross ? (*cross)[1] : out.bottom };
		return out;
	}

	// Where the line to an empty slot ends. Many parts are modelled where they sit, so the shape of one that would fit
	// tells where that is: the stretch of it that lies along the gun. A long muzzle device reaches far past the gun.
	inline std::optional<Rect> Spare(const Frame& a_frame, const Model& a_part, const Transform& a_start, const std::vector<Edge>& a_gun)
	{
		auto out = OnScreen(a_frame, a_part, a_start);
		if (!out || a_gun.empty()) {
			return out;
		}
		float left = 1e30f, right = -1e30f;
		for (const auto& [from, to] : a_gun) {
			left = (std::min)({ left, from[0], to[0] });
			right = (std::max)({ right, from[0], to[0] });
		}
		const float from = std::clamp(out->left, left, right), to = std::clamp(out->right, left, right);
		const float across = (from + to) / 2;
		std::vector<Edge> edges;
		AddEdges(a_frame, a_part, a_start, edges);
		const auto cross = Cross(edges, std::clamp(across, out->left, out->right));
		out->high = { across, cross ? (*cross)[0] : out->top };
		out->low = { across, cross ? (*cross)[1] : out->bottom };
		out->left = (std::min)(from, to);
		out->right = (std::max)({ from, to, out->left + 0.04f });
		return out;
	}

	// How much of PrismaUI's square picture an assembled weapon fills, seen from the side.
	struct Fill
	{
		float along{ 0 };
		float across{ 0 };
	};

	inline Fill Filled(const std::vector<Model>& a_parts)
	{
		const auto frame = Framed(a_parts);
		if (!frame) {
			return {};
		}
		auto sizes = frame->size;
		std::sort(sizes.begin(), sizes.end());
		return { sizes[2] / (2.24f * frame->radius), sizes[1] / (2.24f * frame->radius) };
	}

	// Writes a position into a file, where one of a node or shape was.
	inline void Put(std::vector<std::uint8_t>& a_file, std::size_t a_at, const Transform& a_place)
	{
		const auto put = [&](const auto& a_value) {
			std::memcpy(a_file.data() + a_at, &a_value, sizeof(a_value));
			a_at += sizeof(a_value);
		};
		put(a_place.move);
		put(a_place.turn);
		put(a_place.scale);
	}

	// Takes single shapes out of a model, such as one pouch out of a vest, and puts them in another place.
	// PrismaUI draws whole files only, but it leaves out hidden shapes and applies the position of the whole model.
	// The file keeps its size. It is for PrismaUI only, which ignores the bones of what is worn; the game doesn't.
	// False, and nothing is changed, if one of the names isn't in the file.
	inline bool Cut(std::vector<std::uint8_t>& a_file, std::span<const std::string_view> a_names, const Transform& a_place)
	{
		const auto model = ReadModel(a_file);
		if (!model || !model->ownAt || a_names.empty() || !std::ranges::all_of(a_names, [&](auto a_name) { return std::ranges::contains(model->pieces, a_name, &Piece::name); })) {
			return false;
		}
		for (const auto& piece : model->pieces) {
			if (std::ranges::contains(a_names, std::string_view{ piece.name })) {
				a_file[piece.flags] &= 0xFE;
			} else {
				a_file[piece.flags] |= 1;
			}
		}
		Put(a_file, model->ownAt, a_place);
		return true;
	}

	// Puts what is worn where its bones hold it. PrismaUI ignores bones, and the pieces of a power armor are stored
	// around the middle of the world. They plug into nothing then, because their place is known. For PrismaUI only.
	// False if nothing had to change.
	inline bool Settle(std::vector<std::uint8_t>& a_file)
	{
		const auto model = ReadModel(a_file);
		if (!model || model->held.empty()) {
			return false;
		}
		const auto before = a_file;
		for (const auto& [at, place] : model->held) {
			Put(a_file, at, place);
		}
		for (const auto at : model->needsAt) {
			if (at < a_file.size()) {
				a_file[at] = 'x';  // no longer C-
			}
		}
		return a_file != before;
	}

	// Puts a Pip-Boy on the wrist. It isn't skinned: its file only names the bone that carries it, so this reads where
	// that bone is from the skeleton. For PrismaUI only. False, and nothing is changed, for anything else.
	inline bool Hang(std::vector<std::uint8_t>& a_file, Bytes a_skeleton)
	{
		const auto model = ReadModel(a_file);
		if (!model || !model->ownAt || model->hangs != "PipboyBone") {
			return false;
		}
		const auto skeleton = ReadModel(a_skeleton);
		if (!skeleton) {
			return false;
		}
		const auto bone = skeleton->nodes.find(model->hangs);
		if (bone == skeleton->nodes.end()) {
			return false;
		}
		Put(a_file, model->ownAt, Join(bone->second, model->own));
		return true;
	}

	// Writes another name where one of the file's names was, such as the path of another material. This moves what
	// comes after it, so it goes last. False, and nothing is changed, if the file doesn't have the name.
	inline bool Rename(std::vector<std::uint8_t>& a_file, std::string_view a_from, std::string_view a_to)
	{
		const auto model = ReadModel(a_file);
		if (!model || !model->namesAt) {
			return false;
		}
		Reader     in{ a_file, model->namesAt };
		const auto count = in.get<std::uint32_t>();
		const auto longestAt = in.position();
		const auto longest = in.get<std::uint32_t>();
		for (std::uint32_t i = 0; i < count && in.ok; ++i) {
			const auto at = in.position();
			if (in.text() != a_from || !in.ok) {
				continue;
			}
			const auto                length = static_cast<std::uint32_t>(a_to.size());
			std::vector<std::uint8_t> out(a_file.begin(), a_file.begin() + static_cast<std::ptrdiff_t>(at));
			out.resize(at + sizeof(length));
			std::memcpy(out.data() + at, &length, sizeof(length));
			out.insert(out.end(), a_to.begin(), a_to.end());
			out.insert(out.end(), a_file.begin() + static_cast<std::ptrdiff_t>(in.position()), a_file.end());
			const auto most = (std::max)(longest, length);
			std::memcpy(out.data() + longestAt, &most, sizeof(most));
			a_file = std::move(out);
			return true;
		}
		return false;
	}

	// Makes every part of the model give off this color. PrismaUI takes the glow from the model, not from its
	// material files, and adds it to what it draws.
	inline bool Glow(std::vector<std::uint8_t>& a_file, const std::array<float, 3>& a_color)
	{
		const auto model = ReadModel(a_file);
		if (!model || model->glowAt.empty()) {
			return false;
		}
		const std::array<float, 4> glow{ a_color[0], a_color[1], a_color[2], 1.0f };
		for (const auto at : model->glowAt) {
			std::memcpy(a_file.data() + at, glow.data(), sizeof(glow));
		}
		return true;
	}

	// A model file with nothing to see that offers these points.
	inline std::vector<std::uint8_t> WriteModel(const std::vector<Point>& a_points)
	{
		std::vector<std::uint8_t> out;
		const auto                put = [](std::vector<std::uint8_t>& a_to, const auto& a_value) {
			const auto from = reinterpret_cast<const std::uint8_t*>(&a_value);
			a_to.insert(a_to.end(), from, from + sizeof(a_value));
		};
		const auto text = [&](std::vector<std::uint8_t>& a_to, std::string_view a_text) {
			put(a_to, static_cast<std::uint32_t>(a_text.size()));
			a_to.insert(a_to.end(), a_text.begin(), a_text.end());
		};
		const auto object = [&](std::vector<std::uint8_t>& a_to, std::uint32_t a_extra) {  // what nodes and shapes begin with
			put(a_to, std::uint32_t{ 0 });                                                 // name
			put(a_to, a_extra);
			if (a_extra) {
				put(a_to, std::uint32_t{ 2 });
			}
			put(a_to, std::int32_t{ -1 });   // controller
			put(a_to, std::uint32_t{ 14 });  // flags
			const Transform none;
			put(a_to, none.move);
			put(a_to, none.turn);
			put(a_to, none.scale);
			put(a_to, std::int32_t{ -1 });  // collision
		};

		std::array<std::vector<std::uint8_t>, 3> blocks;
		object(blocks[0], 1);
		put(blocks[0], std::uint32_t{ 1 });
		put(blocks[0], std::uint32_t{ 1 });

		// PrismaUI leaves out models without a shape. It reads this one and then doesn't draw it, because its
		// format flags (the upper bits) don't say that it has vertices.
		object(blocks[1], 0);
		put(blocks[1], std::array<float, 4>{});
		put(blocks[1], std::array<std::int32_t, 3>{ -1, -1, -1 });
		put(blocks[1], std::uint64_t{ 2 });
		put(blocks[1], std::uint32_t{ 1 });
		put(blocks[1], std::uint16_t{ 3 });
		put(blocks[1], std::uint32_t{ 3 * 8 + 6 });
		put(blocks[1], std::array<std::uint8_t, 3 * 8>{});
		put(blocks[1], std::array<std::uint16_t, 3>{ 0, 1, 2 });

		put(blocks[2], std::uint32_t{ 1 });
		put(blocks[2], static_cast<std::uint32_t>(a_points.size()));
		for (const auto& point : a_points) {
			text(blocks[2], "");
			text(blocks[2], "P-" + point.name);
			put(blocks[2], ToQuaternion(point.place));
			put(blocks[2], point.place.move);
			put(blocks[2], point.place.scale);
		}

		constexpr std::string_view first{ "Gamebryo File Format, Version 20.2.0.7\n" };
		out.assign(first.begin(), first.end());
		put(out, std::uint32_t{ 0x14020007 });
		put(out, std::uint8_t{ 1 });
		put(out, std::uint32_t{ 12 });
		put(out, static_cast<std::uint32_t>(blocks.size()));
		put(out, std::uint32_t{ 130 });
		put(out, std::array<std::uint8_t, 8>{ 1, 0, 1, 0, 1, 0, 1, 0 });  // four empty notes
		put(out, static_cast<std::uint16_t>(blocks.size()));
		for (const auto type : { "NiNode", "BSTriShape", "BSConnectPoint::Parents" }) {
			text(out, type);
		}
		for (std::uint16_t i = 0; i < blocks.size(); ++i) {
			put(out, i);
		}
		for (const auto& block : blocks) {
			put(out, static_cast<std::uint32_t>(block.size()));
		}
		put(out, std::uint32_t{ 1 });
		put(out, std::uint32_t{ 3 });
		text(out, "CPA");
		put(out, std::uint32_t{ 0 });
		for (const auto& block : blocks) {
			out.insert(out.end(), block.begin(), block.end());
		}
		put(out, std::uint32_t{ 1 });
		put(out, std::uint32_t{ 0 });
		return out;
	}

	// How see-through the color texture must be for the game to leave a spot out, from 1 to 255. Zero if it never does.
	inline std::uint8_t CutOut(Bytes a_material)
	{
		Reader in{ a_material };
		if (in.text(4) != "BGSM") {
			return 0;
		}
		in.take(4 + 4 + 16 + 4 + 9);  // version, tiling, place, opacity, blending
		const auto limit = in.get<std::uint8_t>();
		const auto on = in.get<std::uint8_t>();
		return in.ok && on ? limit : std::uint8_t{ 0 };
	}

	enum class Material
	{
		kPlain,
		kPalette,    // the game colors it from a palette, which PrismaUI doesn't, so it comes out nearly white
		kUnreadable  // not in the format that PrismaUI reads
	};

	inline Material ReadMaterial(Bytes a_file)
	{
		Reader in{ a_file };
		if (in.text(4) != "BGSM") {
			return Material::kUnreadable;
		}
		const auto version = in.get<std::uint32_t>();
		in.take(std::size_t{ 57 - 8 } + (version < 10 ? 5 : 1));
		const auto on = in.get<std::uint8_t>();
		in.take(version >= 6 ? 1 : 0);
		in.texts(3);  // color, normal, specular
		const auto palette = in.text();
		return !in.ok ? Material::kUnreadable : !on || palette.empty() ? Material::kPlain : Material::kPalette;
	}
}
