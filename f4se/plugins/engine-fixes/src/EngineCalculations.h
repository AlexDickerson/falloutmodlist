#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <numbers>
#include <string>
#include <string_view>

namespace EngineCalculations
{
	// Sights below the first zoom take all of it, scopes from the second on take `share`. In between it changes
	// smoothly, so nothing jumps while the view zooms in or out.
	constexpr float SIGHT_ZOOM{ 1.5f };
	constexpr float SCOPE_ZOOM{ 4.0f };

	inline float HalfTangent(float a_degrees)
	{
		return std::tan(a_degrees * std::numbers::pi_v<float> / 360.0f);
	}

	inline float GunView(float gun, float room, float zoom, float animation, float share)
	{
		if (zoom >= 0.0f || room + zoom <= 0.0f || room <= 0.0f) {
			return gun + animation + zoom;
		}
		const auto narrowed = HalfTangent(room + zoom) / HalfTangent(room);  // one over the zoom
		const auto scope = std::clamp(std::log(1.0f / (narrowed * SIGHT_ZOOM)) / std::log(SCOPE_ZOOM / SIGHT_ZOOM), 0.0f, 1.0f);
		const auto factor = std::pow(narrowed, 1.0f + scope * (share - 1.0f));
		return std::atan(HalfTangent(gun) * factor) * 360.0f / std::numbers::pi_v<float> + animation;
	}

	inline bool Faces(float x, float y, float direction, float angle)
	{
		constexpr float TURN{ 6.2831853f };
		const float heading = std::atan2(x, y);
		return std::abs(std::remainder(heading - direction, TURN)) < angle;
	}

	inline bool HasRoom(std::uint32_t used, std::uint32_t numbered, std::uint32_t freeBlocks, std::uint32_t spare, std::uint32_t units)
	{
		const auto pending = used > numbered ? used - numbered : 0;
		return freeBlocks >= (pending + spare) * units;
	}

	inline bool Lower(float& left, float delta, bool allowed, bool idle, float delay)
	{
		if (!allowed || !idle) {
			left = delay;
			return false;
		}
		return (left -= delta) <= 0.0f;
	}

	inline float ClipLength(float whole, float start, float end)
	{
		return whole - start - end;
	}

	inline std::string_view Weight(std::string_view shown)
	{
		const auto slash = shown.rfind('/');
		if (slash == std::string_view::npos) {
			return {};
		}
		auto number = shown.substr(slash + 1);
		while (!number.empty() && (number.back() == '\r' || number.back() == '\n' || number.back() == ' ')) {
			number.remove_suffix(1);
		}
		while (!number.empty() && number.front() == ' ') {
			number.remove_prefix(1);
		}
		return number;
	}

	inline bool ReplaceWeight(std::string& page, std::string_view number, const std::string& a_most)
	{
		const auto  place = page.rfind(std::string(number) + "<");
		if (place == std::string::npos) {
			return false;
		}
		page.replace(place, number.size(), a_most);
		return true;
	}
}
