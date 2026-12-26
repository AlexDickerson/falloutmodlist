#include "Pose.h"

#include <cstdio>

namespace
{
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
