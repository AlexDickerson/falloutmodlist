#pragma once

#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <cstring>

// Lowers the saturation of texture data without unpacking it. Compressed blocks hold a few end colors and mix all others from
// them. Toning down is linear, so toning down the end colors tones down the whole block. No game dependency.
namespace Saturation
{
	enum class Format
	{
		kNone,  // not a color format we handle
		kBC1,
		kBC23,  // 8 bytes of alpha, then a color block that always has four colors
		kBC7,
		kRGBA8,
		kBGRA8
	};

	constexpr Format FromDXGI(std::uint32_t a_format)
	{
		switch (a_format) {
		case 27: case 28: case 29:
			return Format::kRGBA8;
		case 70: case 71: case 72:
			return Format::kBC1;
		case 73: case 74: case 75: case 76: case 77: case 78:
			return Format::kBC23;
		case 87: case 88: case 90: case 91: case 92: case 93:
			return Format::kBGRA8;
		case 97: case 98: case 99:
			return Format::kBC7;
		default:
			return Format::kNone;
		}
	}

	constexpr std::size_t UnitSize(Format a_format)
	{
		switch (a_format) {
		case Format::kBC1:
			return 8;
		case Format::kBC23:
		case Format::kBC7:
			return 16;
		case Format::kRGBA8:
		case Format::kBGRA8:
			return 4;
		default:
			return 0;
		}
	}

	using Color = std::array<int, 3>;  // 0 to 255

	// a_keep: 256 leaves the color, 0 makes it grey
	constexpr Color Tone(const Color& a_color, int a_keep)
	{
		const int grey = 77 * a_color[0] + 150 * a_color[1] + 29 * a_color[2];  // times 256
		Color     result{};
		for (std::size_t i = 0; i < 3; ++i) {
			result[i] = std::clamp((grey * (256 - a_keep) + a_color[i] * 256 * a_keep + 32768) >> 16, 0, 255);
		}
		return result;
	}

	constexpr std::uint16_t Tone565(std::uint16_t a_color, int a_keep)
	{
		const int   r = a_color >> 11, g = (a_color >> 5) & 63, b = a_color & 31;
		const Color tone = Tone({ r << 3 | r >> 2, g << 2 | g >> 4, b << 3 | b >> 2 }, a_keep);
		return static_cast<std::uint16_t>(((tone[0] * 31 + 127) / 255) << 11 | ((tone[1] * 63 + 127) / 255) << 5 | ((tone[2] * 31 + 127) / 255));
	}

	inline void ToneBC1(std::uint8_t* a_block, int a_keep, bool a_alwaysFour)
	{
		std::uint16_t first, second;
		std::uint32_t picks;
		std::memcpy(&first, a_block, 2);
		std::memcpy(&second, a_block + 2, 2);
		std::memcpy(&picks, a_block + 4, 4);

		const bool four = first > second;
		first = Tone565(first, a_keep);
		second = Tone565(second, a_keep);
		// The order of the two tells whether the block has four colors, or three and transparent
		if (!a_alwaysFour) {
			if (four && first < second) {
				std::swap(first, second);
				picks ^= 0x55555555;  // 0 and 1, 2 and 3 trade places
			} else if (four && first == second) {
				picks = 0;
			} else if (!four && first > second) {
				std::swap(first, second);
				picks ^= ~(picks >> 1) & 0x55555555;  // only 0 and 1 trade places
			}
		}
		std::memcpy(a_block, &first, 2);
		std::memcpy(a_block + 2, &second, 2);
		std::memcpy(a_block + 4, &picks, 4);
	}

	class Bits
	{
	public:
		explicit Bits(const std::uint8_t* a_block) { std::memcpy(_half, a_block, 16); }
		Bits() = default;

		[[nodiscard]] std::uint32_t Get(int a_at, int a_count) const
		{
			if (a_count == 0) {
				return 0;
			}
			std::uint64_t value = _half[a_at >> 6] >> (a_at & 63);
			if ((a_at & 63) + a_count > 64) {
				value |= _half[1] << (64 - (a_at & 63));
			}
			return static_cast<std::uint32_t>(value & ((1ull << a_count) - 1));
		}

		void Set(int a_at, int a_count, std::uint32_t a_value)
		{
			for (int i = 0; i < a_count; ++i) {
				const auto bit = 1ull << ((a_at + i) & 63);
				auto&      half = _half[(a_at + i) >> 6];
				half = (a_value >> i & 1) ? half | bit : half & ~bit;
			}
		}

		void Store(std::uint8_t* a_block) const { std::memcpy(a_block, _half, 16); }

	private:
		std::uint64_t _half[2]{};
	};

	constexpr int Widen(int a_value, int a_bits) { return a_value << (8 - a_bits) | a_value >> (2 * a_bits - 8); }

	// The nearest value of a_bits bits, whose lowest bit is a_low if that is 0 or 1
	constexpr int Narrow(int a_value, int a_bits, int a_low)
	{
		const int last = (1 << a_bits) - 1;
		const int middle = (a_value * last + 127) / 255;
		if (a_low < 0) {
			return middle;
		}
		int best = -1;
		for (int value = std::max(0, middle - 1); value <= std::min(last, middle + 1); ++value) {
			const auto off = [&](int a_try) { const int d = Widen(a_try, a_bits) - a_value; return d < 0 ? -d : d; };
			if ((value & 1) == a_low && (best < 0 || off(value) < off(best))) {
				best = value;
			}
		}
		return best;
	}

	constexpr std::array<int, 4>  WEIGHTS2{ 0, 21, 43, 64 };
	constexpr std::array<int, 8>  WEIGHTS3{ 0, 9, 18, 27, 37, 46, 55, 64 };
	constexpr std::array<int, 16> WEIGHTS4{ 0, 4, 9, 13, 17, 21, 26, 30, 34, 38, 43, 47, 51, 55, 60, 64 };

	constexpr int Mix(int a_from, int a_to, int a_weight) { return ((64 - a_weight) * a_from + a_weight * a_to + 32) >> 6; }

	using Pixels = std::array<std::array<int, 4>, 16>;

	// One line of 16 colors through the pixels, from the darkest to the brightest. Only for blocks that can't be changed in place.
	inline void PackMode6(const Pixels& a_pixels, std::uint8_t* a_block)
	{
		// The channel that varies most gives the direction, the others follow it by regression
		std::array<int, 4> low{ 255, 255, 255, 255 }, high{ 0, 0, 0, 0 }, sum{};
		for (const auto& pixel : a_pixels) {
			for (int c = 0; c < 4; ++c) {
				low[c] = std::min(low[c], pixel[c]);
				high[c] = std::max(high[c], pixel[c]);
				sum[c] += pixel[c];
			}
		}
		int main = 0;
		for (int c = 1; c < 4; ++c) {
			if (high[c] - low[c] > high[main] - low[main]) {
				main = c;
			}
		}
		std::array<std::array<int, 4>, 2> ends{};
		double                            spread = 0;
		for (const auto& pixel : a_pixels) {
			spread += (pixel[main] - sum[main] / 16.0) * (pixel[main] - sum[main] / 16.0);
		}
		for (int c = 0; c < 4; ++c) {
			double along = 0;
			for (const auto& pixel : a_pixels) {
				along += (pixel[main] - sum[main] / 16.0) * (pixel[c] - sum[c] / 16.0);
			}
			const double slope = spread > 0 ? along / spread : 0;
			ends[0][c] = std::clamp(static_cast<int>(sum[c] / 16.0 + slope * (low[main] - sum[main] / 16.0) + 0.5), 0, 255);
			ends[1][c] = std::clamp(static_cast<int>(sum[c] / 16.0 + slope * (high[main] - sum[main] / 16.0) + 0.5), 0, 255);
		}

		std::array<int, 2>                lowBit{};
		std::array<std::array<int, 4>, 2> packed{};
		for (int e = 0; e < 2; ++e) {
			int least = 1 << 30;
			for (int p = 0; p < 2; ++p) {
				std::array<int, 4> tried{};
				int                off = 0;
				for (int c = 0; c < 4; ++c) {
					tried[c] = Narrow(ends[e][c], 8, p);
					off += (tried[c] - ends[e][c]) * (tried[c] - ends[e][c]) * (c == 3 ? 4 : 1);
				}
				if (off < least) {
					least = off;
					lowBit[e] = p;
					packed[e] = tried;
				}
			}
		}

		std::array<int, 16> picks{};
		for (int i = 0; i < 16; ++i) {
			int least = 1 << 30;
			for (int w = 0; w < 16; ++w) {
				int off = 0;
				for (int c = 0; c < 4; ++c) {
					const int d = Mix(packed[0][c], packed[1][c], WEIGHTS4[w]) - a_pixels[i][c];
					off += d * d;
				}
				if (off < least) {
					least = off;
					picks[i] = w;
				}
			}
		}
		if (picks[0] > 7) {  // the first pixel's highest bit isn't stored
			std::swap(packed[0], packed[1]);
			std::swap(lowBit[0], lowBit[1]);
			for (auto& pick : picks) {
				pick = 15 - pick;
			}
		}

		Bits bits;
		bits.Set(6, 1, 1);
		int at = 7;
		for (int c = 0; c < 4; ++c) {
			for (int e = 0; e < 2; ++e, at += 7) {
				bits.Set(at, 7, packed[e][c] >> 1);
			}
		}
		bits.Set(at++, 1, lowBit[0]);
		bits.Set(at++, 1, lowBit[1]);
		for (int i = 0; i < 16; ++i) {
			const int count = i ? 4 : 3;
			bits.Set(at, count, picks[i]);
			at += count;
		}
		bits.Store(a_block);
	}

	struct Mode
	{
		int subsets, partition, rotation, choice, color, alpha, ownLow, sharedLow;
	};
	constexpr std::array<Mode, 8> MODES{ {
		{ 3, 4, 0, 0, 4, 0, 1, 0 },
		{ 2, 6, 0, 0, 6, 0, 0, 1 },
		{ 3, 6, 0, 0, 5, 0, 0, 0 },
		{ 2, 6, 0, 0, 7, 0, 1, 0 },
		{ 1, 0, 2, 1, 5, 6, 0, 0 },
		{ 1, 0, 2, 0, 7, 8, 0, 0 },
		{ 1, 0, 0, 0, 7, 7, 1, 0 },
		{ 2, 6, 0, 0, 5, 5, 1, 0 },
	} };

	// Modes 4 and 5 can swap alpha with a color, which then is mixed by weights of its own
	inline Pixels UnpackRotated(const Bits& a_bits, int a_mode)
	{
		const auto& mode = MODES[a_mode];
		int         at = a_mode + 1;
		const int   rotation = a_bits.Get(at, 2);
		at += 2;
		const int choice = a_bits.Get(at, mode.choice);
		at += mode.choice;
		int ends[4][2];
		for (int c = 0; c < 4; ++c) {
			const int count = c < 3 ? mode.color : mode.alpha;
			for (int e = 0; e < 2; ++e, at += count) {
				ends[c][e] = Widen(a_bits.Get(at, count), count);
			}
		}
		std::array<int, 16> first{}, second{};
		for (int i = 0; i < 16; ++i) {
			const int count = i ? 2 : 1;
			first[i] = WEIGHTS2[a_bits.Get(at, count)];
			at += count;
		}
		for (int i = 0; i < 16; ++i) {
			const int count = (a_mode == 4 ? 3 : 2) - (i ? 0 : 1);
			const int pick = a_bits.Get(at, count);
			second[i] = a_mode == 4 ? WEIGHTS3[pick] : WEIGHTS2[pick];
			at += count;
		}
		Pixels pixels{};
		for (int i = 0; i < 16; ++i) {
			for (int c = 0; c < 4; ++c) {
				pixels[i][c] = Mix(ends[c][0], ends[c][1], ((c == 3) != (choice == 1)) ? second[i] : first[i]);
			}
			if (rotation) {
				std::swap(pixels[i][3], pixels[i][rotation - 1]);
			}
		}
		return pixels;
	}

	inline void ToneBC7(std::uint8_t* a_block, int a_keep)
	{
		if (a_block[0] == 0) {
			return;  // not a valid block
		}
		int number = 0;
		while (!(a_block[0] >> number & 1)) {
			++number;
		}
		const auto& mode = MODES[number];
		Bits        bits{ a_block };
		int         at = number + 1 + mode.partition;
		if (mode.rotation && bits.Get(at, 2)) {
			auto pixels = UnpackRotated(bits, number);
			for (auto& pixel : pixels) {
				const auto tone = Tone({ pixel[0], pixel[1], pixel[2] }, a_keep);
				std::copy(tone.begin(), tone.end(), pixel.begin());
			}
			PackMode6(pixels, a_block);
			return;
		}
		at += mode.rotation + mode.choice;

		const int  ends = mode.subsets * 2;
		const int  lowAt = at + ends * (3 * mode.color + mode.alpha);
		const bool low = mode.ownLow || mode.sharedLow;
		const int  full = mode.color + (low ? 1 : 0);
		const int  group = mode.sharedLow ? 2 : 1;  // ends that share their lowest bit

		for (int from = 0; from < ends; from += group) {
			const int            bitAt = lowAt + from / group;
			const int            old = low ? static_cast<int>(bits.Get(bitAt, 1)) : -1;
			std::array<Color, 2> tones{};
			for (int g = 0; g < group; ++g) {
				Color color{};
				for (int c = 0; c < 3; ++c) {
					const int value = bits.Get(at + (c * ends + from + g) * mode.color, mode.color);
					color[c] = Widen(low ? value << 1 | old : value, full);
				}
				tones[g] = Tone(color, a_keep);
			}
			int best = old;
			if (low && !mode.alpha) {  // with alpha the bit belongs to it too, so it stays
				std::array<int, 2> off{};
				for (int p = 0; p < 2; ++p) {
					for (int g = 0; g < group; ++g) {
						for (const int value : tones[g]) {
							const int d = Widen(Narrow(value, full, p), full) - value;
							off[p] += d * d;
						}
					}
				}
				best = off[1] < off[0] ? 1 : 0;
				bits.Set(bitAt, 1, best);
			}
			for (int g = 0; g < group; ++g) {
				for (int c = 0; c < 3; ++c) {
					const int value = Narrow(tones[g][c], full, best);
					bits.Set(at + (c * ends + from + g) * mode.color, mode.color, low ? value >> 1 : value);
				}
			}
		}
		bits.Store(a_block);
	}

	// Any run of whole blocks or pixels
	inline void Apply(Format a_format, std::uint8_t* a_data, std::size_t a_size, int a_keep)
	{
		const auto unit = UnitSize(a_format);
		if (unit == 0 || a_keep >= 256) {
			return;
		}
		a_keep = std::max(a_keep, 0);
		for (std::size_t at = 0; at + unit <= a_size; at += unit) {
			const auto here = a_data + at;
			switch (a_format) {
			case Format::kBC1:
				ToneBC1(here, a_keep, false);
				break;
			case Format::kBC23:
				ToneBC1(here + 8, a_keep, true);
				break;
			case Format::kBC7:
				ToneBC7(here, a_keep);
				break;
			default:
				{
					const std::size_t red = a_format == Format::kRGBA8 ? 0 : 2;
					const auto        tone = Tone({ here[red], here[1], here[2 - red] }, a_keep);
					here[red] = static_cast<std::uint8_t>(tone[0]);
					here[1] = static_cast<std::uint8_t>(tone[1]);
					here[2 - red] = static_cast<std::uint8_t>(tone[2]);
				}
			}
		}
	}
}
