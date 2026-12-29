#pragma once

// Makes one gun's shot out of a seed recording: the powder charge, the barrel and the muzzle device shape the
// recording, then the moving action and the crack of the bullet are laid over it. No game code here, so the tests
// can run it. The sound page (Gun sounds by caliber) does the same sums in JavaScript; change both together.

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <numbers>
#include <optional>
#include <span>
#include <utility>
#include <vector>

namespace Shot
{
	// One vector per channel, all of the same length.
	struct Sound
	{
		int                             rate{ 48000 };
		std::vector<std::vector<float>> channels;

		std::size_t Length() const { return channels.empty() ? 0 : channels.front().size(); }

		float Peak() const
		{
			float peak = 0.0f;
			for (const auto& channel : channels) {
				for (const auto sample : channel) {
					peak = std::max(peak, std::abs(sample));
				}
			}
			return peak;
		}
	};

	enum class Muzzle
	{
		kBare,  // also a flash hider, which doesn't change the sound
		kCompensator,
		kBrake,
		kSuppressor
	};

	struct Round
	{
		float grains{ 5.5f };  // typical powder charge
		float mach{ 1.05f };   // bullet speed over the speed of sound; 1 or less doesn't crack
		float width{ 9.0f };   // of the bullet, in mm
		float length{ 15.0f };
	};

	struct Settings
	{
		float suppressor{ 16.0f };    // how many dB(A) quieter
		float action{ 0.0f };          // dB, against the loudest point of the plain shot
		float actionClose{ 75.0f };   // ms after the shot
		float crack{ 0.0f };          // dB, against the loudest point of the plain shot
		float crackLength{ 300.0f };  // ms
		bool  actionOn{ true };
		bool  crackOn{ true };
	};

	struct Gun
	{
		Round  round{};
		float  barrel{ 1.0f };  // length against the usual one for the round; 0.5 is half as long
		Muzzle muzzle{ Muzzle::kBare };
	};

	inline float Gain(float a_decibels) { return std::pow(10.0f, a_decibels / 20.0f); }

	// The second-order filters of the Web Audio specification.
	class Filter
	{
	public:
		enum class Type
		{
			kLowPass,
			kHighPass,
			kLowShelf,
			kPeaking,
			kHighShelf
		};

		Filter(Type a_type, double a_frequency, double a_rate, double a_q = 1.0, double a_decibels = 0.0)
		{
			const double w = 2.0 * std::numbers::pi * a_frequency / a_rate;
			const double cosine = std::cos(w);
			const double alpha = std::sin(w) / (2.0 * a_q);
			const double a = std::pow(10.0, a_decibels / 40.0);
			double       a0 = 1.0;
			switch (a_type) {
			case Type::kLowPass:
				b = { (1.0 - cosine) / 2.0, 1.0 - cosine, (1.0 - cosine) / 2.0 };
				a0 = 1.0 + alpha;
				back = { -2.0 * cosine, 1.0 - alpha };
				break;
			case Type::kHighPass:
				b = { (1.0 + cosine) / 2.0, -(1.0 + cosine), (1.0 + cosine) / 2.0 };
				a0 = 1.0 + alpha;
				back = { -2.0 * cosine, 1.0 - alpha };
				break;
			case Type::kLowShelf:
				{
					const double slope = std::sin(w) / 2.0 * std::numbers::sqrt2 * 2.0 * std::sqrt(a);
					b = { a * ((a + 1.0) - (a - 1.0) * cosine + slope), 2.0 * a * ((a - 1.0) - (a + 1.0) * cosine), a * ((a + 1.0) - (a - 1.0) * cosine - slope) };
					a0 = (a + 1.0) + (a - 1.0) * cosine + slope;
					back = { -2.0 * ((a - 1.0) + (a + 1.0) * cosine), (a + 1.0) + (a - 1.0) * cosine - slope };
					break;
				}
			case Type::kHighShelf:
				{
					const double slope = std::sin(w) / 2.0 * std::numbers::sqrt2 * 2.0 * std::sqrt(a);
					b = { a * ((a + 1.0) + (a - 1.0) * cosine + slope), -2.0 * a * ((a - 1.0) + (a + 1.0) * cosine), a * ((a + 1.0) + (a - 1.0) * cosine - slope) };
					a0 = (a + 1.0) - (a - 1.0) * cosine + slope;
					back = { 2.0 * ((a - 1.0) - (a + 1.0) * cosine), (a + 1.0) - (a - 1.0) * cosine - slope };
					break;
				}
			case Type::kPeaking:
				b = { 1.0 + alpha * a, -2.0 * cosine, 1.0 - alpha * a };
				a0 = 1.0 + alpha / a;
				back = { -2.0 * cosine, 1.0 - alpha / a };
				break;
			}
			for (auto& value : b) {
				value /= a0;
			}
			for (auto& value : back) {
				value /= a0;
			}
		}

		std::vector<float> Run(const std::vector<float>& a_in) const
		{
			std::vector<float> out(a_in.size());
			double             x1 = 0.0, x2 = 0.0, y1 = 0.0, y2 = 0.0;
			for (std::size_t i = 0; i < a_in.size(); ++i) {
				const double x = a_in[i];
				const double y = b[0] * x + b[1] * x1 + b[2] * x2 - back[0] * y1 - back[1] * y2;
				x2 = std::exchange(x1, x);
				y2 = std::exchange(y1, y);
				out[i] = static_cast<float>(y);
			}
			return out;
		}

	private:
		std::array<double, 3> b{};
		std::array<double, 2> back{};
	};

	// Plays a sound faster or slower, and brings it to another sample rate.
	inline Sound Resample(const Sound& a_in, double a_speed, int a_rate)
	{
		const double step = a_speed * a_in.rate / a_rate;
		Sound        out{ a_rate, {} };
		const auto   length = static_cast<std::size_t>(static_cast<double>(a_in.Length()) / step);
		for (const auto& channel : a_in.channels) {
			auto& result = out.channels.emplace_back(length);
			for (std::size_t i = 0; i < length; ++i) {
				const double place = static_cast<double>(i) * step;
				const auto   left = static_cast<std::size_t>(place);
				const float  share = static_cast<float>(place - static_cast<double>(left));
				const float  next = left + 1 < channel.size() ? channel[left + 1] : 0.0f;
				result[i] = channel[left] * (1.0f - share) + next * share;
			}
		}
		return out;
	}

	// One part of a recording: 1 ms fade in, the last third fades out, its loudest point 1.
	inline Sound Cut(const Sound& a_in, float a_from, float a_to)
	{
		const auto place = [&](float a_milliseconds) {
			return std::min(a_in.Length(), static_cast<std::size_t>(std::lround(a_milliseconds / 1000.0f * static_cast<float>(a_in.rate))));
		};
		const auto start = place(a_from);
		const auto end = place(a_to);
		if (end <= start + 2) {
			return {};
		}
		const auto  length = end - start;
		const float rise = 0.001f * static_cast<float>(a_in.rate);
		const float fall = static_cast<float>(length / 3);
		Sound       out{ a_in.rate, {} };
		for (const auto& channel : a_in.channels) {
			auto& result = out.channels.emplace_back(length);
			for (std::size_t i = 0; i < length; ++i) {
				result[i] = channel[start + i] * std::min({ 1.0f, static_cast<float>(i) / rise, static_cast<float>(length - i) / fall });
			}
		}
		const float peak = out.Peak();
		if (peak == 0.0f) {
			return {};
		}
		for (auto& channel : out.channels) {
			for (auto& sample : channel) {
				sample /= peak;
			}
		}
		return out;
	}

	// Steel hitting steel, made from nothing: a short scrape and a set of ringing notes that die away. Peak 1. The sound
	// page's "Computed" action.
	inline Sound Bolt(bool a_close, int a_rate)
	{
		std::uint32_t seed = a_close ? 11 : 5;
		const auto    random = [&] {
            seed = seed * 1664525u + 1013904223u;
            return seed / 4294967296.0;
		};
		const double       rate = a_rate;
		const auto         length = static_cast<std::size_t>(std::llround(0.12 * rate));
		std::vector<float> out(length);
		const auto         add = [&](std::size_t a_at, double a_value) { out[a_at] = static_cast<float>(out[a_at] + a_value); };

		struct Hit
		{
			double at, level;
		};
		const std::array<Hit, 2> hits{ a_close ? Hit{ 0.0, 1.0 } : Hit{ 0.0, 0.7 }, a_close ? Hit{ 0.009, 0.35 } : Hit{ 0.014, 0.3 } };
		for (const auto& [at, level] : hits) {
			const auto first = static_cast<std::size_t>(std::llround(at * rate));
			for (int k = 0; k < 18; ++k) {
				const double frequency = (a_close ? 700.0 : 900.0) * std::pow(2.0, random() * 3.4);
				const double spread = random();
				const double decay = 0.003 + 0.014 * spread * std::sqrt(1500.0 / frequency);
				const double size = level * (0.3 + random()) * std::sqrt(1200.0 / frequency);
				const double step = 2.0 * std::numbers::pi * frequency / rate;
				for (std::size_t i = 0; first + i < length; ++i) {
					add(first + i, size * std::sin(step * static_cast<double>(i)) * std::exp(-static_cast<double>(i) / (decay * rate)));
				}
			}
			double scrape = 0.0;
			for (std::size_t i = 0; static_cast<double>(i) < 0.012 * rate && first + i < length; ++i) {
				scrape = scrape * 0.55 + (random() * 2.0 - 1.0) * 0.45;
				add(first + i, level * 3.0 * scrape * std::exp(-static_cast<double>(i) / (0.0025 * rate)));
			}
			for (std::size_t i = 0; first + i < length; ++i) {
				add(first + i, level * (a_close ? 1.6 : 1.0) * std::sin(2.0 * std::numbers::pi * (a_close ? 210.0 : 260.0) * static_cast<double>(i) / rate) *
								   std::exp(-static_cast<double>(i) / (0.01 * rate)));
			}
		}
		float peak = 0.0f;
		for (const auto sample : out) {
			peak = std::max(peak, std::abs(sample));
		}
		for (auto& sample : out) {
			sample /= peak;
		}
		return { a_rate, { std::move(out) } };
	}

	// The bullet's shock wave, an N shape, as it comes back to the shooter from the ground, trees and walls beside its
	// path. The shooter is behind the shock wave, so there is no direct one. Width of the N after Whitham. Peak 1.
	inline Sound Crack(const Round& a_round, float a_milliseconds, int a_rate)
	{
		if (a_round.mach <= 1.0f) {
			return {};
		}
		constexpr double C{ 343.0 };
		const double     rate = a_rate;
		const double     m = a_round.mach;
		const double     mm = m * m - 1.0;
		const double     seconds = a_milliseconds / 1000.0;
		const double     reach = seconds / (1.0 / (m * C) + 1.0 / C);
		const auto       length = static_cast<std::size_t>(std::llround((seconds + 0.05) * rate));

		std::uint32_t seed = 7;  // always the same scatter, so that a gun always sounds the same
		const auto    random = [&] {
            seed = seed * 1664525u + 1013904223u;
            return seed / 4294967296.0;
		};

		std::array<std::vector<double>, 2> sides{ std::vector<double>(length), std::vector<double>(length) };
		const auto                         count = std::llround(reach * 12.0);
		for (long long k = 0; k < count; ++k) {
			const double x = 1.5 + random() * reach;  // m along the path
			const double spread = random();
			const double y = 0.8 + spread * random() * 14.0;  // m beside it
			const double back = std::hypot(x, y);
			const double time = x / (m * C) + y * std::sqrt(1.0 - 1.0 / (m * m)) / C + back / C;
			const double width = std::max(3.0 / rate, 1.82 * a_round.width / 1000.0 * m * std::pow(y, 0.25) / (C * std::pow(mm, 0.375) * std::pow(a_round.length / 1000.0, 0.25)));
			const double sign = random() < 0.5 ? -1.0 : 1.0;
			const double level = sign * (0.3 + random()) * std::pow(y, -0.75) / back * std::exp(-4.0 * x / reach);
			const double pan = random();
			const auto   first = static_cast<std::size_t>(time * rate);
			const auto   last = first + static_cast<std::size_t>(std::ceil(width * rate));
			for (std::size_t i = first; i <= last && i < length; ++i) {
				const double u = (static_cast<double>(i) - time * rate) / (width * rate);
				if (u >= 0.0 && u <= 1.0) {
					const double value = level * (1.0 - 2.0 * u);
					sides[0][i] += value * std::sqrt(1.0 - pan);
					sides[1][i] += value * std::sqrt(pan);
				}
			}
		}

		// Rough surfaces and air take the top off.
		const double keep = std::exp(-2.0 * std::numbers::pi * 7000.0 / rate);
		double       peak = 0.0;
		for (auto& side : sides) {
			double value = 0.0;
			for (auto& sample : side) {
				value = value * keep + sample * (1.0 - keep);
				sample = value;
				peak = std::max(peak, std::abs(value));
			}
		}
		Sound out{ a_rate, {} };
		for (const auto& side : sides) {
			auto& result = out.channels.emplace_back(length);
			for (std::size_t i = 0; peak > 0.0 && i < length; ++i) {
				result[i] = static_cast<float>(side[i] / peak);
			}
		}
		return out;
	}

	inline void Add(Sound& a_to, const Sound& a_sound, float a_seconds, float a_gain)
	{
		if (a_sound.channels.empty()) {
			return;
		}
		const auto start = static_cast<std::size_t>(std::lround(a_seconds * static_cast<float>(a_to.rate)));
		for (std::size_t c = 0; c < a_to.channels.size(); ++c) {
			const auto& from = a_sound.channels[std::min(c, a_sound.channels.size() - 1)];
			auto&       to = a_to.channels[c];
			for (std::size_t i = 0; i < from.size() && start + i < to.size(); ++i) {
				to[start + i] += from[i] * a_gain;
			}
		}
	}

	// The sound page's EQ: a shelf at each end and six bells between them, each in dB.
	inline constexpr std::array<double, 8> EQ_HZ{ 80.0, 125.0, 250.0, 500.0, 1000.0, 2000.0, 4000.0, 8000.0 };
	using Eq = std::array<float, EQ_HZ.size()>;

	inline void Equalize(Sound& a_sound, const Eq& a_eq)
	{
		for (std::size_t band = 0; band < EQ_HZ.size(); ++band) {
			if (a_eq[band] == 0.0f) {
				continue;
			}
			const auto type = band == 0 ? Filter::Type::kLowShelf : band + 1 == EQ_HZ.size() ? Filter::Type::kHighShelf : Filter::Type::kPeaking;
			const Filter filter{ type, EQ_HZ[band], static_cast<double>(a_sound.rate), 1.4, a_eq[band] };
			for (auto& channel : a_sound.channels) {
				channel = filter.Run(channel);
			}
		}
	}

	// The layers of one shot, played together. All at the same rate.
	inline Sound Mix(const std::vector<Sound>& a_layers)
	{
		Sound       out;
		std::size_t channels = 0, length = 0;
		for (const auto& layer : a_layers) {
			out.rate = layer.rate;
			channels = std::max(channels, layer.channels.size());
			length = std::max(length, layer.Length());
		}
		out.channels.assign(channels, std::vector<float>(length));
		for (const auto& layer : a_layers) {
			Add(out, layer, 0.0f, 1.0f);
		}
		return out;
	}

	// Takes off the silence before the shot, all but 10 ms.
	inline void TrimLead(Sound& a_sound)
	{
		const float loud = a_sound.Peak() * 0.03f;
		std::size_t first = a_sound.Length();
		for (const auto& channel : a_sound.channels) {
			for (std::size_t i = 0; i < first; ++i) {
				if (std::abs(channel[i]) > loud) {
					first = i;
				}
			}
		}
		const auto lead = static_cast<std::size_t>(a_sound.rate / 100);
		if (first > lead && first < a_sound.Length()) {
			for (auto& channel : a_sound.channels) {
				channel.erase(channel.begin(), channel.begin() + static_cast<std::ptrdiff_t>(first - lead));
			}
		}
	}

	// How loud a shot is: the RMS of its loudest 100 ms, both sides together.
	inline float Loudness(const Sound& a_sound)
	{
		std::vector<double> sum(a_sound.Length() + 1);
		for (std::size_t i = 0; i < a_sound.Length(); ++i) {
			double value = 0.0;
			for (const auto& channel : a_sound.channels) {
				value += channel[i];
			}
			value /= static_cast<double>(a_sound.channels.size());
			sum[i + 1] = sum[i] + value * value;
		}
		const auto window = static_cast<std::size_t>(a_sound.rate / 10);
		double     most = 0.0;
		for (std::size_t i = 0; i < a_sound.Length(); i += static_cast<std::size_t>(a_sound.rate / 100)) {
			const auto end = std::min(a_sound.Length(), i + window);
			most = std::max(most, (sum[end] - sum[i]) / static_cast<double>(window));
		}
		return static_cast<float>(std::sqrt(most));
	}

	// The seed and the action's two hits are already at a_seed.rate, and the seed at the pitch of its round. a_seedGrains is the
	// charge the seed was recorded with. The result is on the seed's scale, where the plain shot's loudest point is
	// a_seed.Peak(), and can go above 1.
	inline Sound Make(const Sound& a_seed, float a_seedGrains, const Sound& a_open, const Sound& a_close, const Gun& a_gun, const Settings& a_settings)
	{
		using Type = Filter::Type;
		constexpr float MOST_GAIN{ 6.0f };

		const auto   rate = a_seed.rate;
		const double hz = rate;
		const float  load = std::clamp(std::log2(a_gun.round.grains / a_seedGrains), -6.0f, 6.0f);

		// 4 dB for each halving of the barrel.
		const float barrel = std::clamp(-4.0f * std::log2(std::max(a_gun.barrel, 0.05f)), -5.0f, 5.0f);
		const float thump = std::clamp(0.18f * barrel, 0.0f, 0.75f);

		struct Device
		{
			float gain;
			float edge;  // a copy of only the highs, against the shot
			float edgeHz;
			float body;  // a copy of only the lows
		};
		const Device device = a_gun.muzzle == Muzzle::kCompensator ? Device{ 1.5f, 0.4f, 2000.0f, 0.0f } :
		                      a_gun.muzzle == Muzzle::kBrake       ? Device{ 3.5f, 0.7f, 1600.0f, 0.0f } :
		                      a_gun.muzzle == Muzzle::kSuppressor  ? Device{ -(a_settings.suppressor - 6.0f) - 8.0f, 1.0f, 2500.0f, 2.5f } :
		                                                             Device{ 0.0f, 0.0f, 1000.0f, 0.0f };
		const float  gain = Gain(0.6f * load + std::min(MOST_GAIN, device.gain + barrel * (device.gain > 3.0f && barrel > 0.0f ? 0.4f : 1.0f)));

		Sound      out{ rate, {} };
		const auto extra = static_cast<std::size_t>(std::lround((std::max(a_settings.crackLength, a_settings.actionClose) / 1000.0f + 0.2f) * static_cast<float>(rate)));
		const auto length = std::max(a_seed.Length(), extra);
		for (const auto& channel : a_seed.channels) {
			auto shot = channel;
			if (load != 0.0f) {
				shot = Filter(Type::kLowShelf, 350.0, hz, 1.0, 2.7 * load).Run(shot);
				shot = Filter(Type::kPeaking, 1000.0, hz, 0.9, -1.4 * load).Run(shot);
			}
			auto&      result = out.channels.emplace_back(length);
			const auto mix = [&](const std::vector<float>& a_part, float a_share) {
				for (std::size_t i = 0; i < a_part.size(); ++i) {
					result[i] += a_part[i] * a_share * gain;
				}
			};
			mix(shot, 1.0f);
			if (device.edge > 0.0f) {
				mix(Filter(Type::kHighPass, device.edgeHz, hz).Run(shot), device.edge);
			}
			if (thump > 0.0f) {
				mix(Filter(Type::kLowPass, 220.0, hz).Run(shot), thump);
			}
			if (device.body > 0.0f) {
				mix(Filter(Type::kLowPass, 220.0, hz).Run(shot), device.body);
			}
		}

		const float peak = a_seed.Peak();
		if (a_settings.actionOn) {
			Add(out, a_open, 0.025f, peak * Gain(a_settings.action));
			Add(out, a_close, a_settings.actionClose / 1000.0f, peak * Gain(a_settings.action));
		}
		if (a_settings.crackOn) {
			Add(out, Crack(a_gun.round, a_settings.crackLength, rate), 0.0f, peak * Gain(a_settings.crack));
		}
		return out;
	}

	// Turns the sound up or down, and rounds off what would go above the top of a file. A louder gun then sounds denser
	// instead of distorting.
	inline void Fit(Sound& a_sound, float a_gain)
	{
		constexpr float KNEE{ 0.7f };
		for (auto& channel : a_sound.channels) {
			for (auto& sample : channel) {
				const float value = std::abs(sample * a_gain);
				sample = std::copysign(value <= KNEE ? value : KNEE + (1.0f - KNEE) * std::tanh((value - KNEE) / (1.0f - KNEE)), sample);
			}
		}
	}

	// Reads PCM of 8 to 32 bits and 32-bit float. Nothing for anything else, such as a compressed file.
	inline std::optional<Sound> ReadWav(std::span<const std::uint8_t> a_file)
	{
		const auto number = [&]<class T>(std::size_t a_at, T) {
			T value{};
			std::memcpy(&value, a_file.data() + a_at, sizeof(T));
			return value;
		};
		const auto name = [&](std::size_t a_at, const char* a_name) { return std::memcmp(a_file.data() + a_at, a_name, 4) == 0; };
		if (a_file.size() < 12 || !name(0, "RIFF") || !name(8, "WAVE")) {
			return std::nullopt;
		}
		std::uint16_t format = 0, channels = 0, bits = 0;
		std::uint32_t rate = 0;
		for (std::size_t at = 12; at + 8 <= a_file.size();) {
			const std::size_t body = at + 8;
			const std::size_t size = std::min<std::size_t>(number(at + 4, std::uint32_t{}), a_file.size() - body);
			if (name(at, "fmt ") && size >= 16) {
				format = number(body, std::uint16_t{});
				channels = number(body + 2, std::uint16_t{});
				rate = number(body + 4, std::uint32_t{});
				bits = number(body + 14, std::uint16_t{});
				if (format == 0xFFFE && size >= 26) {
					format = number(body + 24, std::uint16_t{});
				}
			} else if (name(at, "data")) {
				const bool isFloat = format == 3 && bits == 32;
				const bool isWhole = format == 1 && (bits == 8 || bits == 16 || bits == 24 || bits == 32);
				if ((!isFloat && !isWhole) || channels == 0 || rate == 0) {
					return std::nullopt;
				}
				const std::size_t width = bits / 8;
				const std::size_t length = size / (width * channels);
				Sound             out{ static_cast<int>(rate), std::vector(channels, std::vector<float>(length)) };
				for (std::size_t i = 0; i < length * channels; ++i) {
					const std::size_t place = body + i * width;
					float             value = 0.0f;
					if (isFloat) {
						value = number(place, float{});
					} else if (width == 1) {
						value = (static_cast<float>(a_file[place]) - 128.0f) / 128.0f;
					} else {
						std::uint32_t raw = 0;
						for (std::size_t b = 0; b < width; ++b) {
							raw |= static_cast<std::uint32_t>(a_file[place + b]) << (8 * (4 - width + b));
						}
						value = static_cast<float>(static_cast<std::int32_t>(raw)) / 2147483648.0f;
					}
					out.channels[i % channels][i / channels] = value;
				}
				return out;
			}
			at = body + size + (size & 1);
		}
		return std::nullopt;
	}

	inline std::vector<std::uint8_t> WriteWav(const Sound& a_sound)
	{
		const auto                channels = static_cast<std::uint32_t>(a_sound.channels.size());
		const auto                size = static_cast<std::uint32_t>(a_sound.Length() * channels * 2);
		const auto                rate = static_cast<std::uint32_t>(a_sound.rate);
		std::vector<std::uint8_t> file;
		file.reserve(44 + size);
		const auto text = [&](const char* a_text) { file.insert(file.end(), a_text, a_text + 4); };
		const auto number = [&](std::uint32_t a_value, int a_bytes) {
			for (int i = 0; i < a_bytes; ++i) {
				file.push_back(static_cast<std::uint8_t>(a_value >> (8 * i)));
			}
		};
		text("RIFF"), number(36 + size, 4), text("WAVE"), text("fmt "), number(16, 4), number(1, 2), number(channels, 2);
		number(rate, 4), number(rate * channels * 2, 4), number(channels * 2, 2), number(16, 2), text("data"), number(size, 4);
		for (std::size_t i = 0; i < a_sound.Length(); ++i) {
			for (const auto& channel : a_sound.channels) {
				const auto value = static_cast<std::int16_t>(std::lround(std::clamp(channel[i], -1.0f, 1.0f) * 32767.0f));
				number(static_cast<std::uint16_t>(value), 2);
			}
		}
		return file;
	}
}
