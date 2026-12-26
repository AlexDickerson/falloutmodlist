#pragma once

// Reads IronMan_GunParts.txt: which muzzle device a muzzle part is, and how long each gun's barrel is.
// Made by tools/gun-parts/build.py. Shared by every plugin that treats muzzles or barrels differently.
//
//	GunParts::Table table;
//	table.Load(file, [&](std::string_view a_plugin, std::uint32_t a_id) { ...the form ID in this load order, or 0... });
//	const auto gun = table.Find(gunID, partIDs);  // gun->device, gun->cm, gun->Length()

#include <charconv>
#include <cstddef>
#include <cstdint>
#include <istream>
#include <optional>
#include <span>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>

namespace GunParts
{
	inline constexpr const char* FILE_PATH{ "Data\\F4SE\\Plugins\\IronMan_GunParts.txt" };

	enum class Device
	{
		kBare,
		kFlashHider,
		kCompensator,
		kBrake,
		kSuppressor
	};

	struct Gun
	{
		std::string ammo;           // editor ID of the gun's own round
		float       cm{ 0.0f };     // from the chamber to the end of the barrel, without the muzzle device
		float       usual{ 0.0f };  // the middle of all guns for that round
		Device      device{ Device::kBare };

		// 1 is usual for the round, 0.5 half as long.
		float Length() const { return cm > 0.0f && usual > 0.0f ? cm / usual : 1.0f; }
	};

	inline std::optional<Device> ParseDevice(std::string_view a_name)
	{
		constexpr std::pair<std::string_view, Device> NAMES[]{
			{ "bare", Device::kBare }, { "flash", Device::kFlashHider }, { "comp", Device::kCompensator },
			{ "brake", Device::kBrake }, { "supp", Device::kSuppressor }
		};
		for (const auto& [name, device] : NAMES) {
			if (name == a_name) {
				return device;
			}
		}
		return std::nullopt;
	}

	class Table
	{
	public:
		// a_resolve gives a form ID in this load order for a plugin and the ID within it, or 0 if it isn't loaded.
		// Returns how many lines were broken.
		template <class F>
		std::size_t Load(std::istream& a_file, F a_resolve)
		{
			muzzles.clear();
			guns.clear();
			barrels.clear();
			std::size_t broken = 0;
			for (std::string line; std::getline(a_file, line);) {
				if (!line.empty() && line.back() == '\r') {
					line.pop_back();
				}
				if (!line.empty() && line.front() != '#' && !Add(Split(line), a_resolve)) {
					++broken;
				}
			}
			return broken;
		}

		std::size_t Muzzles() const { return muzzles.size(); }
		std::size_t Guns() const { return guns.size(); }

		// Nothing for a gun that isn't in the list, such as a melee weapon.
		std::optional<Gun> Find(std::uint32_t a_gun, std::span<const std::uint32_t> a_parts) const
		{
			const auto it = guns.find(a_gun);
			if (it == guns.end()) {
				return std::nullopt;
			}
			Gun gun = it->second;
			for (const auto part : a_parts) {
				if (const auto barrel = barrels.find(Key(a_gun, part)); barrel != barrels.end()) {
					gun.cm = barrel->second;
				}
				// A barrel with a built-in suppressor is in the list too, and wins over what is in front of it.
				if (const auto muzzle = muzzles.find(part); muzzle != muzzles.end() && gun.device != Device::kSuppressor && muzzle->second != Device::kBare) {
					gun.device = muzzle->second;
				}
			}
			return gun;
		}

	private:
		static std::vector<std::string_view> Split(std::string_view a_line)
		{
			std::vector<std::string_view> fields;
			for (;;) {
				const auto end = a_line.find('|');
				fields.push_back(a_line.substr(0, end));
				if (end == std::string_view::npos) {
					return fields;
				}
				a_line.remove_prefix(end + 1);
			}
		}

		template <class T, class... Args>
		static std::optional<T> Number(std::string_view a_text, Args... a_format)
		{
			T          value{};
			const auto end = a_text.data() + a_text.size();
			const auto result = std::from_chars(a_text.data(), end, value, a_format...);
			return !a_text.empty() && result.ec == std::errc{} && result.ptr == end ? std::optional{ value } : std::nullopt;
		}

		static std::uint64_t Key(std::uint32_t a_gun, std::uint32_t a_part) { return static_cast<std::uint64_t>(a_gun) << 32 | a_part; }

		// False for a broken line. A line of a plugin that isn't loaded is fine and skipped.
		template <class F>
		bool Add(const std::vector<std::string_view>& a_fields, F& a_resolve)
		{
			const auto form = [&](std::size_t a_index) -> std::optional<std::uint32_t> {
				const auto id = Number<std::uint32_t>(a_fields[a_index + 1], 16);
				return id && !a_fields[a_index].empty() ? std::optional<std::uint32_t>{ a_resolve(a_fields[a_index], *id) } : std::nullopt;
			};
			if (a_fields[0] == "muzzle" && a_fields.size() == 4) {
				const auto part = form(1);
				const auto device = ParseDevice(a_fields[3]);
				if (part && device && *part != 0) {
					muzzles.insert_or_assign(*part, *device);
				}
				return part && device;
			}
			if (a_fields[0] == "gun" && a_fields.size() == 6) {
				const auto gun = form(1);
				const auto cm = Number<float>(a_fields[4]);
				const auto usual = Number<float>(a_fields[5]);
				if (gun && cm && usual && *gun != 0) {
					guns.insert_or_assign(*gun, Gun{ std::string(a_fields[3]), *cm, *usual });
				}
				return gun && cm && usual;
			}
			if (a_fields[0] == "barrel" && a_fields.size() == 6) {
				const auto gun = form(1);
				const auto part = form(3);
				const auto cm = Number<float>(a_fields[5]);
				if (gun && part && cm && *gun != 0 && *part != 0) {
					barrels.insert_or_assign(Key(*gun, *part), *cm);
				}
				return gun && part && cm;
			}
			return false;
		}

		std::unordered_map<std::uint32_t, Device> muzzles;
		std::unordered_map<std::uint32_t, Gun>    guns;
		std::unordered_map<std::uint64_t, float>  barrels;
	};
}
