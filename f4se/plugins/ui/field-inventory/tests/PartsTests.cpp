#include "Parts.h"

#include <cstdio>

namespace
{
	Parts::Transform At(float a_x, float a_y, float a_z)
	{
		Parts::Transform out;
		out.move = { a_x, a_y, a_z };
		return out;
	}

	bool Same(const Parts::Transform& a_left, const Parts::Transform& a_right)
	{
		bool same = std::abs(a_left.scale - a_right.scale) < 0.001f;
		for (std::size_t i = 0; i < 3; ++i) {
			same &= std::abs(a_left.move[i] - a_right.move[i]) < 0.001f;
			for (std::size_t j = 0; j < 3; ++j) {
				same &= std::abs(a_left.turn[i][j] - a_right.turn[i][j]) < 0.001f;
			}
		}
		return same;
	}

	template <class T>
	void Put(std::vector<std::uint8_t>& a_to, const T& a_value)
	{
		const auto from = reinterpret_cast<const std::uint8_t*>(&a_value);
		a_to.insert(a_to.end(), from, from + sizeof(a_value));
	}

	void Put(std::vector<std::uint8_t>& a_to, std::string_view a_text)
	{
		Put(a_to, static_cast<std::uint32_t>(a_text.size()));
		a_to.insert(a_to.end(), a_text.begin(), a_text.end());
	}

	// A sleeve on one bone: the file has it around the middle, and the bone holds it at a_hold.
	std::vector<std::uint8_t> Sleeve(const Parts::Transform& a_bone, const Parts::Transform& a_hold)
	{
		const auto object = [](std::vector<std::uint8_t>& a_to, const Parts::Transform& a_place) {
			Put(a_to, std::array<std::int32_t, 4>{ 0, 0, -1, 14 });  // name, extra data, controller, flags
			Put(a_to, a_place.move);
			Put(a_to, a_place.turn);
			Put(a_to, a_place.scale);
			Put(a_to, std::int32_t{ -1 });
		};
		std::array<std::vector<std::uint8_t>, 6> blocks;
		object(blocks[0], {});
		Put(blocks[0], std::array<std::uint32_t, 3>{ 2, 1, 2 });
		object(blocks[1], a_bone);
		Put(blocks[1], std::uint32_t{ 0 });
		object(blocks[2], {});
		Put(blocks[2], std::array<float, 4>{});
		Put(blocks[2], std::array<std::int32_t, 3>{ 3, -1, -1 });
		Put(blocks[2], std::uint64_t{ 1 } << 44 | 2);
		Put(blocks[2], std::uint32_t{ 1 });
		Put(blocks[2], std::uint16_t{ 3 });
		Put(blocks[2], std::uint32_t{ 3 * 8 + 6 });
		Put(blocks[2], std::array<std::uint16_t, 15>{ 0x3C00, 0, 0, 0, 0, 0x3C00, 0, 0, 0, 0, 0x3C00, 0, 0, 1, 2 });
		Put(blocks[3], std::array<std::int32_t, 5>{ 0, 4, 1, 1, 0 });
		Put(blocks[4], std::uint32_t{ 1 });
		Put(blocks[4], std::array<float, 4>{});
		Put(blocks[4], a_hold.turn);
		Put(blocks[4], a_hold.move);
		Put(blocks[4], a_hold.scale);
		Put(blocks[5], std::uint32_t{ 0 });
		Put(blocks[5], std::uint8_t{ 1 });
		Put(blocks[5], std::uint32_t{ 1 });
		Put(blocks[5], std::string_view{ "C-Arm" });

		constexpr std::string_view first{ "Gamebryo File Format, Version 20.2.0.7\n" };
		std::vector<std::uint8_t>  out(first.begin(), first.end());
		Put(out, std::uint32_t{ 0x14020007 });
		Put(out, std::uint8_t{ 1 });
		Put(out, std::array<std::uint32_t, 3>{ 12, static_cast<std::uint32_t>(blocks.size()), 130 });
		Put(out, std::array<std::uint8_t, 8>{ 1, 0, 1, 0, 1, 0, 1, 0 });
		Put(out, std::uint16_t{ 5 });
		for (const std::string_view type : { "NiNode", "BSTriShape", "BSSkin::Instance", "BSSkin::BoneData", "BSConnectPoint::Children" }) {
			Put(out, type);
		}
		Put(out, std::array<std::uint16_t, 6>{ 0, 0, 1, 2, 3, 4 });
		for (const auto& block : blocks) {
			Put(out, static_cast<std::uint32_t>(block.size()));
		}
		Put(out, std::array<std::uint32_t, 2>{ 1, 4 });
		Put(out, std::string_view{ "Bone" });
		Put(out, std::uint32_t{ 0 });
		for (const auto& block : blocks) {
			out.insert(out.end(), block.begin(), block.end());
		}
		return out;
	}
}

namespace
{
	// A first node with a bone under it, saying that it is worn on that bone.
	std::vector<std::uint8_t> Worn(const Parts::Transform& a_bone)
	{
		const auto object = [](std::vector<std::uint8_t>& a_to, std::int32_t a_name, const Parts::Transform& a_place) {
			Put(a_to, std::array<std::int32_t, 4>{ a_name, 0, -1, 14 });
			Put(a_to, a_place.move);
			Put(a_to, a_place.turn);
			Put(a_to, a_place.scale);
			Put(a_to, std::int32_t{ -1 });
		};
		std::array<std::vector<std::uint8_t>, 3> blocks;
		object(blocks[0], 0, {});
		Put(blocks[0], std::array<std::uint32_t, 2>{ 1, 1 });
		object(blocks[1], 1, a_bone);
		Put(blocks[1], std::uint32_t{ 0 });
		Put(blocks[2], std::array<std::uint32_t, 2>{ 2, 1 });

		constexpr std::string_view first{ "Gamebryo File Format, Version 20.2.0.7\n" };
		std::vector<std::uint8_t>  out(first.begin(), first.end());
		Put(out, std::uint32_t{ 0x14020007 });
		Put(out, std::uint8_t{ 1 });
		Put(out, std::array<std::uint32_t, 3>{ 12, static_cast<std::uint32_t>(blocks.size()), 130 });
		Put(out, std::array<std::uint8_t, 8>{ 1, 0, 1, 0, 1, 0, 1, 0 });
		Put(out, std::uint16_t{ 2 });
		for (const std::string_view type : { "NiNode", "NiStringExtraData" }) {
			Put(out, type);
		}
		Put(out, std::array<std::uint16_t, 3>{ 0, 0, 1 });
		for (const auto& block : blocks) {
			Put(out, static_cast<std::uint32_t>(block.size()));
		}
		Put(out, std::array<std::uint32_t, 2>{ 3, 10 });
		for (const std::string_view name : { "Root", "PipboyBone", "Prn" }) {
			Put(out, name);
		}
		Put(out, std::uint32_t{ 0 });
		for (const auto& block : blocks) {
			out.insert(out.end(), block.begin(), block.end());
		}
		return out;
	}
}

namespace
{
	// One material and nothing else, with a second number after the glow that must be left alone.
	std::vector<std::uint8_t> Shiny()
	{
		std::vector<std::uint8_t> block;
		Put(block, std::array<std::int32_t, 4>{ 0, 0, 0, -1 });  // kind, name, no extra data, no controller
		block.resize(block.size() + 8 + 16 + 4);
		Put(block, std::array<float, 4>{ 0, 0, 0, 1 });
		Put(block, 0.5f);

		constexpr std::string_view first{ "Gamebryo File Format, Version 20.2.0.7\n" };
		std::vector<std::uint8_t>  out(first.begin(), first.end());
		Put(out, std::uint32_t{ 0x14020007 });
		Put(out, std::uint8_t{ 1 });
		Put(out, std::array<std::uint32_t, 3>{ 12, 1, 130 });
		Put(out, std::array<std::uint8_t, 8>{ 1, 0, 1, 0, 1, 0, 1, 0 });
		Put(out, std::uint16_t{ 1 });
		Put(out, std::string_view{ "BSLightingShaderProperty" });
		Put(out, std::uint16_t{ 0 });
		Put(out, static_cast<std::uint32_t>(block.size()));
		Put(out, std::array<std::uint32_t, 2>{ 1, 4 });
		Put(out, std::string_view{ "Skin" });
		Put(out, std::uint32_t{ 0 });
		out.insert(out.end(), block.begin(), block.end());
		return out;
	}
}

int PartsTests()
{
	using namespace Parts;

	int        failures = 0;
	const auto check = [&](bool a_ok, const char* a_what) {
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	};

	Transform tilted = FromQuaternion(0.5f, -0.5f, 0.1f, 0.7f);
	tilted.move = { 1, -2, 3 };
	tilted.scale = 1.5f;
	check(Same(Join(tilted, Inverse(tilted)), {}), "inverse");
	for (const auto& q : { std::array{ 1.0f, 0.0f, 0.0f, 0.0f }, std::array{ 0.0f, 1.0f, 0.0f, 0.0f }, std::array{ 0.0f, 0.0f, 1.0f, 0.0f }, std::array{ 0.0f, 0.1f, 0.0f, 1.0f } }) {
		const auto turned = FromQuaternion(q[0], q[1], q[2], q[3]);
		const auto back = ToQuaternion(turned);
		check(Same(FromQuaternion(back[0], back[1], back[2], back[3]), turned), "quaternion");
	}

	// Like the G3: a base without a shape, a receiver, and a magazine whose file has a position of its own.
	// The receiver and the barrel both offer a muzzle; the one on the barrel counts.
	std::vector<Model> gun(6);
	gun[0].offers = { { "receiver", {} } };
	gun[1] = { {}, { { "mag", At(0, 21, 0) }, { "barrel", At(0, 30, 4) }, { "muzzle", At(0, 9, 9) } }, { "receiver" }, {}, {}, true };
	gun[2] = { At(0, 21, 0), {}, { "mag" }, {}, {}, true };
	gun[3] = { {}, {}, { "muzzle" }, {}, {}, true };
	gun[4] = { {}, { { "muzzle", At(0, 27, 0) } }, { "barrel" }, {}, {}, true };
	gun[5] = { {}, {}, { "bayonet" }, {}, {}, true };
	const auto places = Assemble(gun);
	check(places[2] && Same(*places[2], At(0, 21, 0)), "magazine");
	check(places[3] && Same(*places[3], At(0, 57, 4)), "muzzle on the barrel");
	check(!places[5], "nothing to plug into");

	const auto points = Places(gun);
	const auto offer = [&](std::string_view a_name) {
		const auto found = std::find_if(points.begin(), points.end(), [&](const Point& a_point) { return a_point.name == a_name; });
		return found == points.end() ? std::optional<Transform>{} : found->place;
	};
	check(points.size() == 4 && offer("mag") && Same(*offer("mag"), {}), "own position taken off");

	// Two boxes in a row: 40 long, 10 high and 2 thick once they are put together.
	std::vector<Model> pair(2);
	pair[0].offers = { { "barrel", At(0, 20, 0) } };
	pair[0].shapes = { { {}, { { -1, 0, -5 }, { 1, 20, 5 } } } };
	pair[1] = { At(9, 9, 9), {}, { "barrel" }, {}, { { {}, { { -1, 0, -5 }, { 1, 20, 5 } } } }, true };
	const auto fill = Filled(pair);
	check(std::abs(fill.across / fill.along - 0.25f) < 0.001f && fill.along < 0.9f && fill.along > 0.8f, "size in the picture");
	check(Filled({}).along == 0, "size of nothing");
	// The long side goes across, so the muzzle end at high y is on the right, and what is high is at the top.
	const auto frame = Framed(pair);
	const auto first = frame ? OnScreen(*frame, pair[0], {}) : std::nullopt;
	const auto second = frame ? OnScreen(*frame, pair[1], *Assemble(pair)[1]) : std::nullopt;
	check(first && second && first->left < second->left && first->right < second->right && first->top < 0 && first->bottom > 0, "where parts show");
	check(first && second && std::abs((second->right - first->left) - fill.along) < 0.02f, "parts fill the picture");
	// A line to a part ends on its outline near the middle, not on the edge of the box around it.
	auto wedge = pair[0];
	wedge.shapes[0].points = { { 0, 0, 5 }, { 0, 20, -5 }, { 0, 0, -5 } };
	wedge.shapes[0].triangles = { { 0, 1, 2 } };
	const auto slope = frame ? OnScreen(*frame, wedge, {}) : std::nullopt;
	// No corner is near the middle here: the long side of the triangle is what the line has to meet.
	check(slope && slope->high[1] < slope->bottom - 0.01f && slope->high[1] > slope->top + 0.01f && std::abs((slope->left + slope->right) / 2 - slope->high[0]) < 0.02f, "the line ends on the part");
	check(!Framed({}) && frame && !OnScreen(*frame, Model{}, {}), "nothing shows nowhere");
	auto marked = pair;
	marked[0].marker = { 0, 0, 1.5708f };  // turned a quarter about z
	const auto turned = Framed(marked);
	check(turned && std::abs(std::abs(turned->orient[0][1]) - 1) < 0.001f && std::abs(turned->orient[2][2] - 1) < 0.001f, "inventory marker turns the model");
	check(FromHalf(0x3C00) == 1 && FromHalf(0xC100) == -2.5f && FromHalf(0x0001) > 0, "half precision");

	// Two parts that plug into each other must not loop.
	std::vector<Model> loop(3);
	loop[1] = { {}, { { "a", {} } }, { "b" }, {}, {}, true };
	loop[2] = { {}, { { "b", {} } }, { "a" }, {}, {}, true };
	check(!Assemble(loop)[1] && !Assemble(loop)[2], "loop");

	auto       file = WriteModel({ { "mag", tilted } });
	const auto model = ReadModel(file);
	check(model && model->shape && model->needs.empty() && model->offers.size() == 1 && model->offers[0].name == "mag" && Same(model->offers[0].place, tilted), "written model");
	for (std::size_t size = 0; size < file.size(); ++size) {
		ReadModel(Bytes{ file }.first(size));  // cut off anywhere: must not read past the end
	}

	const auto                       pieces = model ? model->pieces : std::vector<Piece>{};
	auto                             cut = file;
	std::vector<std::string_view>    wanted{ "no such shape" };
	check(pieces.size() == 1 && !Cut(cut, wanted, tilted) && cut == file, "unknown piece changes nothing");
	wanted = { pieces.empty() ? "" : std::string_view{ pieces[0].name } };
	check(Cut(cut, wanted, tilted) && cut.size() == file.size() && Same(ReadModel(cut)->own, tilted) && !(cut[pieces[0].flags] & 1), "piece moved");

	auto       sleeve = Sleeve(tilted, At(5, 0, -4));
	const auto loose = sleeve;
	check(ReadModel(sleeve) && ReadModel(sleeve)->needs == std::vector<std::string>{ "arm" }, "sleeve read");
	check(Settle(sleeve) && sleeve.size() == loose.size(), "sleeve settled");
	const auto settled = ReadModel(sleeve);
	check(settled && settled->shapes.size() == 1 && Same(settled->shapes[0].place, Join(tilted, At(5, 0, -4))), "sleeve where its bone holds it");
	check(settled && settled->needs != std::vector<std::string>{ "arm" }, "sleeve plugs into nothing");
	check(!Settle(file), "nothing to settle without bones");
	for (std::size_t size = 0; size < loose.size(); ++size) {
		auto part = std::vector<std::uint8_t>(loose.begin(), loose.begin() + static_cast<std::ptrdiff_t>(size));
		Settle(part);
	}

	const auto skeleton = Worn(tilted);
	auto       pipboy = skeleton;
	check(ReadModel(pipboy) && ReadModel(pipboy)->hangs == "PipboyBone", "worn on a bone");
	check(Hang(pipboy, skeleton) && Same(ReadModel(pipboy)->own, tilted), "hung on the bone");
	check(!Hang(file, skeleton), "only what names the bone hangs");
	for (std::size_t size = 0; size < skeleton.size(); ++size) {
		auto part = skeleton;
		Hang(part, Bytes{ skeleton }.first(size));
	}

	auto renamed = Worn(tilted);
	check(Rename(renamed, "Root", "Materials\\a\\much\\longer.bgsm") && ReadModel(renamed)->hangs == "PipboyBone" &&
		ReadModel(renamed)->materials == std::vector<std::string>{ "Materials\\a\\much\\longer.bgsm" }, "renamed");
	check(!Rename(renamed, "no such name", "x"), "unknown name");

	const auto dull = Shiny();
	auto       bright = dull;
	check(Glow(bright, { 0.25f, 0.5f, 0.75f }) && bright.size() == dull.size(), "glow set");
	std::array<float, 5> glow{};
	std::memcpy(glow.data(), bright.data() + bright.size() - sizeof(glow), sizeof(glow));
	check(glow == std::array{ 0.25f, 0.5f, 0.75f, 1.0f, 0.5f }, "glow where the material keeps it");
	auto plain = Worn(tilted);
	check(!Glow(plain, { 1, 1, 1 }) && plain == Worn(tilted), "nothing to make glow");
	for (std::size_t size = 0; size < dull.size(); ++size) {
		auto part = std::vector<std::uint8_t>(dull.begin(), dull.begin() + static_cast<std::ptrdiff_t>(size));
		Glow(part, { 1, 1, 1 });
	}

	const auto material = [](std::uint32_t a_version, const char* a_palette) {
		std::vector<std::uint8_t> out{ 'B', 'G', 'S', 'M', static_cast<std::uint8_t>(a_version), 0, 0, 0 };
		out.resize(57 + (a_version < 10 ? 5 : 1) + 1 + (a_version >= 6 ? 1 : 0));
		out[57 + (a_version < 10 ? 5 : 1)] = 1;  // colored from the palette, if there is one
		for (const std::string_view name : { "a.dds", "b.dds", "", a_palette }) {
			out.insert(out.end(), { static_cast<std::uint8_t>(name.size() + 1), 0, 0, 0 });
			out.insert(out.end(), name.begin(), name.end());
			out.push_back(0);
		}
		return ReadMaterial(out);
	};
	std::vector<std::uint8_t> cutOut{ 'B', 'G', 'S', 'M', 2, 0, 0, 0 };
	cutOut.resize(57);
	cutOut[41] = 128;
	check(CutOut(cutOut) == 0, "nothing left out");
	cutOut[42] = 1;
	check(CutOut(cutOut) == 128 && CutOut(Bytes{ cutOut }.first(42)) == 0, "see-through spots left out");
	check(material(2, "") == Material::kPlain, "plain material");
	check(material(2, "p.dds") == Material::kPalette, "palette material");
	check(ReadMaterial({}) == Material::kUnreadable, "empty material");
	constexpr std::string_view json{ "{\"sDiffuseTexture\": \"a.dds\"}" };
	check(ReadMaterial({ reinterpret_cast<const std::uint8_t*>(json.data()), json.size() }) == Material::kUnreadable, "text material");
	return failures;
}
