#pragma once

#include <charconv>
#include <cstdint>
#include <optional>
#include <string_view>
#include <vector>

namespace ShellReload
{
	enum class Tube
	{
		kNone,
		kRack,      // all rounds go into the tube
		kPort,      // the first round goes straight into the chamber
		kByClip,    // only the standard empty clip loads through the port
		kInclusive  // the listed capacity already includes the chamber
	};

	struct TubeRow
	{
		std::string_view           plugin;
		std::uint32_t              form;
		Tube                       rule;
		std::vector<std::uint32_t> sizes;
	};

	inline std::optional<TubeRow> ParseTube(std::string_view a_line)
	{
		TubeRow row{};
		const auto field = [&]() {
			const auto end = a_line.find('|');
			const auto value = a_line.substr(0, end);
			a_line = end == a_line.npos ? std::string_view{} : a_line.substr(end + 1);
			return value;
		};
		const auto number = [](std::string_view s, std::uint32_t& n, int base) {
			if (s.empty()) {
				return false;
			}
			const auto end = s.data() + s.size();
			const auto result = std::from_chars(s.data(), end, n, base);
			return result.ec == std::errc{} && result.ptr == end;
		};
		if (a_line.empty() || a_line.front() == '#' || a_line.back() == '|') {
			return {};
		}
		row.plugin = field();
		if (row.plugin.empty() || !number(field(), row.form, 16) || !row.form || row.form > 0xFFFFFF) {
			return {};
		}
		const auto mode = field();
		if (mode == "rack") {
			row.rule = Tube::kRack;
		} else if (mode == "port") {
			row.rule = Tube::kPort;
		} else if (mode == "clip") {
			row.rule = Tube::kByClip;
		} else if (mode == "inclusive") {
			row.rule = Tube::kInclusive;
		} else {
			return {};
		}
		while (!a_line.empty()) {
			std::uint32_t size{};
			if (!number(field(), size, 10) || size < 2 || size >= UINT16_MAX) {
				return {};
			}
			row.sizes.push_back(size);
		}
		return row.sizes.empty() ? std::nullopt : std::optional{ row };
	}

	constexpr bool Extra(Tube a_rule)
	{
		return a_rule == Tube::kRack || a_rule == Tube::kPort || a_rule == Tube::kByClip;
	}
}
