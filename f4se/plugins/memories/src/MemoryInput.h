#pragma once

#include "Scene.h"

#include <cstdint>
#include <cstdlib>
#include <format>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

namespace MemoryInput
{
	inline std::optional<double> Number(const std::string& text)
	{
		char*      end = nullptr;
		const auto value = std::strtod(text.c_str(), &end);
		if (text.empty() || *end != '\0') {
			return std::nullopt;
		}
		return value;
	}

	// Read as strictly as the quests in the same file, so that a typo gives no other item.
	inline std::optional<std::uint32_t> RewardID(std::string_view text)
	{
		return Scene::Number<std::uint32_t>(Scene::Trim(text), 16);
	}

	inline bool ValidLength(std::uint32_t length)
	{
		return length != 0 && length <= 256;
	}

	inline std::string Missing(const std::vector<std::string>& missing)
	{
		if (missing.empty()) {
			return {};
		}
		return std::format("This memory needs {}{}, which is not in the load order.", missing.front(),
			missing.size() > 1 ? std::format(" and {} more", missing.size() - 1) : "");
	}
}
