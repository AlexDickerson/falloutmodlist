#include "Pose.h"

#include <cstdio>

namespace
{
	bool Same(const Parts::Transform& a_place) { return a_place.move == std::array<float, 3>{} && a_place.turn == Parts::Transform{}.turn && a_place.scale == 1; }

	struct File
	{
		std::vector<std::uint8_t> bytes;

		template <class T>
		File& Put(const T& a_value)
		{
			const auto at = reinterpret_cast<const std::uint8_t*>(&a_value);
			bytes.insert(bytes.end(), at, at + sizeof(T));
			return *this;
		}

		File& Text(std::string_view a_text)
		{
			bytes.insert(bytes.end(), a_text.begin(), a_text.end());
			return *this;
		}

		// A name, no extra data, no controller, flags, a position, no turn, no collision.
		File& Object(float a_z)
		{
			Put(-1).Put(0).Put(-1).Put(14);
			return Put(std::array<float, 3>{ 0, 0, a_z }).Turn().Put(1.0f).Put(-1);
		}

		File& Turn() { return Put(std::array<float, 9>{ 1, 0, 0, 0, 1, 0, 0, 0, 1 }); }
	};

	constexpr std::array<std::string_view, 4> KINDS{ "NiNode", "BSTriShape", "BSSkin::Instance", "BSSkin::BoneData" };

	// One point at 1, 2, 3, held by a bone at a height of 10 that has the point 5 above itself.
	std::vector<std::uint8_t> Model()
	{
		std::array<File, 5> blocks;
		blocks[0].Object(100).Put(2).Put(1).Put(2);  // the position of the first node doesn't count
		blocks[1].Object(10).Put(0);
		const std::uint64_t points = 0x6 | 0x2ull << 16 | 0x3ull << 28 | 1ull << 44 | 1ull << 47 | 1ull << 50;
		blocks[2].Object(-7).Put(std::array<float, 4>{}).Put(3).Put(-1).Put(-1).Put(points).Put(1u).Put(std::uint16_t{ 1 }).Put(30u);
		blocks[2].Put(std::array{ Pose::ToHalf(1), Pose::ToHalf(2), Pose::ToHalf(3), std::uint16_t{ 0 } });
		blocks[2].Put(std::array<std::uint8_t, 4>{ 255, 128, 128, 0 });
		blocks[2].Put(std::array{ Pose::ToHalf(1), std::uint16_t{}, std::uint16_t{}, std::uint16_t{} }).Put(std::array<std::uint8_t, 4>{});
		blocks[2].Put(std::array<std::uint16_t, 3>{});  // its triangle
		blocks[3].Put(0).Put(4).Put(1).Put(1).Put(0);
		blocks[4].Put(1).Put(std::array<float, 4>{}).Turn().Put(std::array<float, 3>{ 0, 0, 5 }).Put(1.0f);

		File out;
		out.Text("Gamebryo File Format, Version 20.2.0.7\n").Put(0x14020007).Put(std::uint8_t{ 1 }).Put(12).Put(5).Put(130);
		out.Put(std::array<std::uint8_t, 8>{ 1, 0, 1, 0, 1, 0, 1, 0 });
		out.Put(std::uint16_t{ 4 });
		for (const auto kind : KINDS) {
			out.Put(static_cast<std::uint32_t>(kind.size())).Text(kind);
		}
		out.Put(std::array<std::uint16_t, 5>{ 0, 0, 1, 2, 3 });
		for (const auto& block : blocks) {
			out.Put(static_cast<std::uint32_t>(block.bytes.size()));
		}
		out.Put(0).Put(0).Put(0);
		for (const auto& block : blocks) {
			out.bytes.insert(out.bytes.end(), block.bytes.begin(), block.bytes.end());
		}
		return out.bytes;
	}

	struct Spot
	{
		std::string_view name;
		float            z;
	};

	// A robot's part without a shape: a first node, one below it, the places it offers there, and its plug.
	std::vector<std::uint8_t> Part(Spot a_node, const std::vector<Spot>& a_offers, std::string_view a_plug)
	{
		std::array<File, 4> blocks;
		const auto          text = [](File& a_file, std::string_view a_text) { a_file.Put(static_cast<std::uint32_t>(a_text.size())).Text(a_text); };
		blocks[0].Object(100).Put(1).Put(1);
		blocks[1].Put(0).Put(0).Put(-1).Put(14).Put(std::array<float, 3>{ 0, 0, a_node.z }).Turn().Put(1.0f).Put(-1).Put(0);
		blocks[2].Put(0).Put(static_cast<std::uint32_t>(a_offers.size()));
		for (const auto& offer : a_offers) {
			text(blocks[2], a_node.name);
			text(blocks[2], offer.name);
			blocks[2].Put(std::array<float, 4>{ 1, 0, 0, 0 }).Put(std::array<float, 3>{ 0, 0, offer.z }).Put(1.0f);
		}
		blocks[3].Put(0).Put(std::uint8_t{ 1 }).Put(a_plug.empty() ? 0 : 1);
		if (!a_plug.empty()) {
			text(blocks[3], a_plug);
		}

		File out;
		out.Text("Gamebryo File Format, Version 20.2.0.7\n").Put(0x14020007).Put(std::uint8_t{ 1 }).Put(12).Put(4).Put(130);
		out.Put(std::array<std::uint8_t, 8>{ 1, 0, 1, 0, 1, 0, 1, 0 });
		out.Put(std::uint16_t{ 3 });
		for (const std::string_view kind : { "NiNode", "BSConnectPoint::Parents", "BSConnectPoint::Children" }) {
			text(out, kind);
		}
		out.Put(std::array<std::uint16_t, 4>{ 0, 0, 1, 2 });
		for (const auto& block : blocks) {
			out.Put(static_cast<std::uint32_t>(block.bytes.size()));
		}
		out.Put(1).Put(static_cast<std::uint32_t>(a_node.name.size()));
		text(out, a_node.name);
		out.Put(0);
		for (const auto& block : blocks) {
			out.bytes.insert(out.bytes.end(), block.bytes.begin(), block.bytes.end());
		}
		return out.bytes;
	}
}

int PoseTests()
{
	int        failures = 0;
	const auto check = [&](bool a_ok, const char* a_what) {
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	};

	for (int i = 0; i < 0x7C00; ++i) {
		const auto half = static_cast<std::uint16_t>(i);
		if (Pose::ToHalf(Parts::FromHalf(half)) != half || Pose::ToHalf(-Parts::FromHalf(half)) != (half | 0x8000)) {
			check(false, "half numbers");
			break;
		}
	}

	check(Pose::Gore("Actors\\Deathclaw\\Deathclaw.nif", "DeathclawCrippleCaps:0", ""), "creature's cap");
	check(Pose::Gore("Armor\\Suit.nif", "Neck", "Materials\\Gore\\ExplodedMeatTile.BGSM"), "raw flesh by its material");
	check(!Pose::Gore("Clothes\\Hat.nif", "BaseballCap:0", "Materials\\Clothes\\Cap.BGSM"), "a hat stays");
	check(!Pose::Gore("Actors\\Deathclaw\\Deathclaw.nif", "Cape", "") && !Pose::Gore("Actors\\a.nif", "", ""), "no cap");

	constexpr Parts::Transform turned{ { { { -1, 0, 0 }, { 0, -1, 0 }, { 0, 0, 1 } } } };
	const auto                 file = Model();
	auto                       posed = file;
	check(Pose::Apply(posed, turned), "posed");
	const auto model = Parts::ReadModel(posed);
	check(model && model->shapes.size() == 1, "still a model");
	if (model && !model->shapes.empty()) {
		// The shape keeps its place, so its own points count from there.
		const auto at = Parts::Join(model->shapes[0].place, { Parts::Transform{}.turn, model->shapes[0].box.low }).move;
		check(std::abs(at[0] + 1) < 0.01f && std::abs(at[1] + 2) < 0.01f && std::abs(at[2] - 18) < 0.02f, "point held by its bone");
		if (failures) {
			std::printf("point at %.2f %.2f %.2f\n", at[0], at[1], at[2]);
		}
	}
	// A skeleton, a body, three arms for two places, a hand for each arm, and a part that goes nowhere.
	const std::vector<std::vector<std::uint8_t>> robot{ Part({ "COM", 50 }, { { "P-BotCore", 5 } }, ""),
		Part({ "C-BotCore", 10 }, { { "P-Arms|0", 1 }, { "P-Arms|1", 2 }, { "P-Lamp", 6 } }, "C-BotCore"),
		Part({ "C-Arms|0", 7 }, { { "P-Hand", 3 } }, "C-Arms|0"), Part({ "C-Arms|0", 7 }, { { "P-Hand", 3 } }, "C-Arms|0"), Part({ "C-Arms|0", 7 }, { { "P-Hand", 3 } }, "C-Arms|0"),
		Part({ "C-Hand|0", 1 }, {}, "C-Hand|0"), Part({ "C-Hand|0", 1 }, {}, "C-Hand|0"), Part({ "C-Tail", 1 }, {}, "C-Tail"),
		Part({ "Antenna", 1 }, {}, "C-Lamp") };
	const auto places = Pose::Build(robot);
	const auto at = [&](std::size_t a_part, float a_z) { return places[a_part] && std::abs(places[a_part]->move[2] - a_z) < 0.001f; };
	check(places.size() == robot.size() && at(1, 45), "a body on its skeleton");
	check(!places[2] && at(3, 49) && at(4, 50), "arms take turns, and the last ones count");
	check(at(5, 58) && at(6, 59), "a hand on each arm");
	check(!places[0] && !places[7], "nothing to show or nowhere to go");
	check(at(8, 61), "a part without a node for its plug starts at the place");
	auto unplugged = robot[1];
	check(Pose::Apply(unplugged, {}) && Parts::ReadModel(unplugged)->needs.front() == "_-botcore" && Same(Parts::ReadModel(unplugged)->own), "PrismaUI doesn't move it again");

	for (std::size_t size = 0; size < file.size(); ++size) {
		auto cut = file;
		cut.resize(size);
		const auto before = cut;
		check(!Pose::Apply(cut, turned) && cut == before, "a file that is cut off stays as it is");
		auto broken = file;
		broken[size] ^= 0xFF;
		Pose::Apply(broken, turned);  // must not read or write past the end
	}
	return failures;
}
