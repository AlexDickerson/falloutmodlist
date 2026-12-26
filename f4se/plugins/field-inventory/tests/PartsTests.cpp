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
