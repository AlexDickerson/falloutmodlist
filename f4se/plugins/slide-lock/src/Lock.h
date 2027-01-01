#pragma once

#include <algorithm>
#include <array>
#include <charconv>
#include <cmath>
#include <cstdint>
#include <istream>
#include <optional>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

// Where an empty gun's slide or bolt stays, and when. Written for a slide that stays back. An open bolt gun is the same
// with "back" pointing forward: its bolt rests back and stays forward after the last shot. Knows nothing about the game, so it can be tested without it.
// Lengths are in game units (1.43 cm).
namespace Lock
{
	struct Vec
	{
		float x{ 0.0f };
		float y{ 0.0f };
		float z{ 0.0f };

		Vec   operator+(const Vec& a_v) const { return { x + a_v.x, y + a_v.y, z + a_v.z }; }
		Vec   operator-(const Vec& a_v) const { return { x - a_v.x, y - a_v.y, z - a_v.z }; }
		Vec   operator*(float a_by) const { return { x * a_by, y * a_by, z * a_by }; }
		float Dot(const Vec& a_v) const { return x * a_v.x + y * a_v.y + z * a_v.z; }
		float Length() const { return std::sqrt(Dot(*this)); }
	};

	// The bones that can hold the slide, the bolt or a charging handle that moves with it.
	inline constexpr std::array<std::string_view, 4> BONES{ "WeaponBolt", "WeaponExtra1", "WeaponExtra2", "WeaponExtra3" };

	struct Part
	{
		std::size_t bone{ 0 };  // in BONES
		Vec         rest;       // closed, in the gun's space
		Vec         back;       // from there to where it locks
	};

	struct Attachment
	{
		std::string plugin;
		std::uint32_t id;  // local on disk, resolved once on loading
	};

	struct Hammer
	{
		std::size_t bone;
		std::array<float, 4> forward;  // local quaternion, XYZW
		std::optional<Vec> position{};  // for a pivot offset from the bone origin
	};

	struct Gun
	{
		std::string       plugin;
		std::uint32_t     id{ 0 };
		float             taken{ 0.0f };  // seconds into the empty reload until its own animation has the slide back
		std::optional<Hammer> hammer;
		std::vector<Attachment> magazines;
		std::vector<Attachment> selectors;
		std::vector<Part> parts;          // the slide or bolt first, then what moves with it
		std::vector<std::string> hidden;  // parts of the model that an open slide would show, such as the magazine's top round
	};

	// Alternatives within a group. Both groups must pass on the same equipped stack.
	template <class HasPart>
	bool Matches(const Gun& a_gun, HasPart a_has)
	{
		const auto passes = [&](const auto& group) {
			return group.empty() || std::ranges::any_of(group, [&](const Attachment& part) {
				return part.id && a_has(part.id);
			});
		};
		return passes(a_gun.magazines) && passes(a_gun.selectors);
	}

	// How far back a part is: 0 closed, 1 locked. Nothing if it isn't on its usual path, such as in an animation that
	// only adds a movement to another one. A slide goes a bit further back than where it locks,
	// and an open bolt goes further back than where it rests.
	inline std::optional<float> Share(const Part& a_part, const Vec& a_place)
	{
		constexpr float ASIDE{ 0.6f };
		constexpr float BEFORE{ -0.5f };
		constexpr float FURTHEST{ 1.7f };

		const Vec   moved = a_place - a_part.rest;
		const float share = moved.Dot(a_part.back) / a_part.back.Dot(a_part.back);
		const float aside = (moved - a_part.back * share).Length();
		return aside <= ASIDE && share >= BEFORE && share <= FURTHEST ? std::optional{ share } : std::nullopt;
	}

	// Whether an animation shows the slide of an empty gun by itself.
	inline bool Shows(const Gun& a_gun, std::string_view a_animation, float a_time)
	{
		// A reload made for a grip or another magazine can take a moment longer than the gun's standard one.
		constexpr float SOONEST{ 0.15f };

		return a_animation.contains("reload") && a_time >= std::max(a_gun.taken, SOONEST);
	}

	// Keep outgoing idle and fire clips forward throughout the blend. Only the
	// incoming reload takes over, before its own lever or thumb cocks the hammer.
	inline bool HoldHammer(const Gun& a_gun, bool a_empty, std::string_view a_animation, float a_time)
	{
		return a_empty && a_gun.hammer && !Shows(a_gun, a_animation, a_time);
	}

	// How far back the slide of the gun in hand has to be at least. Updated once a frame.
	class Hold
	{
	public:
		// a_gun is 0 without a gun from the list. a_fired is how far back the shot's animation has the slide right now.
		float Update(std::uint32_t a_gun, bool a_empty, float a_fired, float a_seconds)
		{
			constexpr float LONGEST_WAIT{ 0.15f };  // for a shot whose animation moves the slide less than usual
			constexpr float CATCH{ 0.02f };         // seconds the slide takes from there to the lock

			const bool drawn = std::exchange(gun, a_gun) != a_gun;
			if (a_gun == 0 || !a_empty) {
				share = 0.0f;
				waited = 0.0f;
				shot = false;
				return share;
			}
			if (drawn) {
				share = 1.0f;  // taken in hand empty
			}
			if (share == 0.0f && !shot) {
				waited += a_seconds;
				shot = a_fired > 0.5f || waited > LONGEST_WAIT;
			}
			if (shot) {
				share = std::min(share + a_seconds / CATCH, 1.0f);
			}
			return share;
		}

	private:
		std::uint32_t gun{ 0 };
		float         share{ 0.0f };
		float         waited{ 0.0f };
		bool          shot{ false };  // the last shot has thrown the slide back
	};

	// One line of IronMan_SlideLock.txt: plugin|form ID in hex|closed x y z|back x y z|taken|name
	// and for each part that moves with the slide: |bone|closed x y z|back x y z
	// and for each part of the model that isn't seen while the slide is held: |hide|name
	inline std::optional<Gun> ParseLine(std::string_view a_line)
	{
		const auto field = [&a_line]() {
			const auto end = a_line.find('|');
			const auto text = a_line.substr(0, end);
			a_line.remove_prefix(end == std::string_view::npos ? a_line.size() : end + 1);
			return text;
		};
		const auto number = [](std::string_view& a_text, auto& a_value, auto... a_format) {
			a_text.remove_prefix(std::min(a_text.find_first_not_of(' '), a_text.size()));
			const auto result = std::from_chars(a_text.data(), a_text.data() + a_text.size(), a_value, a_format...);
			a_text.remove_prefix(static_cast<std::size_t>(result.ptr - a_text.data()));
			return result.ec == std::errc{} && (a_text.empty() || a_text.front() == ' ');
		};
		const auto place = [&](Vec& a_vec) {
			auto text = field();
			return number(text, a_vec.x) && number(text, a_vec.y) && number(text, a_vec.z) && text.empty();
		};

		const auto part = [&](std::string_view a_bone) -> std::optional<Part> {
			Part found;
			found.bone = static_cast<std::size_t>(std::ranges::find(BONES, a_bone) - BONES.begin());
			const bool ok = found.bone < BONES.size() && place(found.rest) && place(found.back) && found.back.Length() > 0.5f;
			return ok ? std::optional{ found } : std::nullopt;
		};

		Gun gun;
		gun.plugin = field();
		auto       id = field();
		const bool known = !gun.plugin.empty() && number(id, gun.id, 16) && id.empty();
		// plugin|form|hammer|bone|forward rotation about local X in degrees|handoff seconds|name
		if (a_line.starts_with("hammer|")) {
			field();
			const auto bone = field();
			const auto where = std::ranges::find(BONES, bone);
			auto degrees = field();
			auto taken = field();
			float angle{};
			if (!known || !gun.id || gun.id > 0xFFFFFF || where == BONES.end() ||
				!number(degrees, angle) || !degrees.empty() || !std::isfinite(angle) || std::abs(angle) > 180.0f ||
				!number(taken, gun.taken) || !taken.empty() || !std::isfinite(gun.taken) || gun.taken < 0.15f ||
				field().empty()) {
				return std::nullopt;
			}
			const float half = angle * 0.00872664626f;
			gun.hammer = Hammer{ static_cast<std::size_t>(where - BONES.begin()), { std::sin(half), 0.0f, 0.0f, std::cos(half) } };
		} else {
			const auto slide = part(BONES[0]);
			auto       taken = field();
			if (!known || !slide || !number(taken, gun.taken) || !taken.empty()) {
				return std::nullopt;
			}
			gun.parts.push_back(*slide);
			field();  // the name is for people
		}
		while (!a_line.empty()) {
			const auto what = field();
			if (gun.hammer && what == "position") {
				Vec point;
				if (gun.hammer->position || !place(point) || !std::isfinite(point.Length())) {
					return std::nullopt;
				}
				gun.hammer->position = point;
				continue;
			}
			if (gun.hammer && what != "with") {
				return std::nullopt;
			}
			if (what == "mag" || what == "with") {
				const auto plugin = field();
				auto form = field();
				std::uint32_t value{};
				if (plugin.empty() || !number(form, value, 16) || !form.empty() || !value || value > 0xFFFFFF) {
					return std::nullopt;
				}
				auto& group = what == "mag" ? gun.magazines : gun.selectors;
				group.push_back({ std::string{ plugin }, value });
				continue;
			}
			if (what == "hide") {
				gun.hidden.emplace_back(field());
				if (gun.hidden.back().empty()) {
					return std::nullopt;
				}
				continue;
			}
			const auto other = part(what);
			if (!other) {
				return std::nullopt;
			}
			gun.parts.push_back(*other);
		}
		if (!gun.hammer && !gun.selectors.empty() && gun.magazines.empty()) {
			return std::nullopt;
		}
		return gun;
	}

	// a_wrong gets the lines that make no sense; they are left out.
	inline std::vector<Gun> Read(std::istream& a_file, std::vector<std::string>& a_wrong)
	{
		std::vector<Gun> guns;
		for (std::string line; std::getline(a_file, line);) {
			if (!line.empty() && line.back() == '\r') {
				line.pop_back();
			}
			if (line.empty() || line.front() == '#') {
				continue;
			}
			if (auto gun = ParseLine(line)) {
				guns.push_back(std::move(*gun));
			} else {
				a_wrong.push_back(line);
			}
		}
		return guns;
	}
}
