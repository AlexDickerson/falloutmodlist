#pragma once

// Reads which plugins a Fallout 4 save was made with, from the start of the .fos file.

#include <cstdint>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <istream>
#include <optional>
#include <string>
#include <vector>

namespace SaveFile
{
	namespace Detail
	{
		template <class T>
		bool Read(std::istream& a_file, T& a_value)
		{
			return static_cast<bool>(a_file.read(reinterpret_cast<char*>(&a_value), sizeof(T)));
		}

		inline bool Read(std::istream& a_file, std::string& a_text)
		{
			std::uint16_t length = 0;
			if (!Read(a_file, length) || length > 512) {
				return false;
			}
			a_text.resize(length);
			return static_cast<bool>(a_file.read(a_text.data(), length));
		}

		template <class Count>
		bool ReadNames(std::istream& a_file, std::vector<std::string>& a_names)
		{
			Count count = 0;
			if (!Read(a_file, count)) {
				return false;
			}
			for (Count i = 0; i < count; ++i) {
				if (!Read(a_file, a_names.emplace_back())) {
					return false;
				}
			}
			return true;
		}
	}

	// Nothing if the file isn't a save, is cut off or is laid out in another way.
	inline std::optional<std::vector<std::string>> Plugins(std::istream& a_file)
	{
		constexpr std::uint8_t LIGHT_PLUGINS{ 68 };  // saves know of light plugins from this version on

		char          magic[12]{};
		std::uint32_t header = 0, width = 0, height = 0, length = 0;
		std::uint8_t  version = 0;
		std::string   game;
		if (!a_file.read(magic, sizeof(magic)) || std::memcmp(magic, "FO4_SAVEGAME", sizeof(magic)) != 0 ||
			!Detail::Read(a_file, header) || header < 8 || header > 4096) {
			return std::nullopt;
		}
		// The size of the screenshot ends the header, and the screenshot follows.
		a_file.seekg(header - 8, std::ios::cur);
		if (!Detail::Read(a_file, width) || !Detail::Read(a_file, height) || width > 8192 || height > 8192) {
			return std::nullopt;
		}
		a_file.seekg(static_cast<std::streamoff>(width) * height * 4, std::ios::cur);

		std::vector<std::string> names;
		if (!Detail::Read(a_file, version) || !Detail::Read(a_file, game) || !Detail::Read(a_file, length) ||
			!Detail::ReadNames<std::uint8_t>(a_file, names) || names.empty()) {
			return std::nullopt;
		}
		if (version >= LIGHT_PLUGINS && !Detail::ReadNames<std::uint16_t>(a_file, names)) {
			return std::nullopt;
		}
		return names;
	}

	// Copy both halves before replacing the registration save. Publish the .fos last.
	inline bool PlaceScene(const std::filesystem::path& a_from, const std::filesystem::path& a_to)
	{
		namespace fs = std::filesystem;
		auto source = a_from, target = a_to;
		source.replace_extension(".f4se");
		target.replace_extension(".f4se");
		auto main = a_to, companion = target;
		main += ".new";
		companion += ".new";

		std::error_code error;
		const bool both = fs::exists(source, error);
		if (error) {
			return false;
		}
		const auto copy = fs::copy_options::overwrite_existing;
		if (fs::copy_file(a_from, main, copy, error) && (!both || fs::copy_file(source, companion, copy, error))) {
			if (both) {
				fs::rename(companion, target, error);
			} else {
				fs::remove(target, error);  // or the half of another save would go with it
			}
			if (!error) {
				fs::rename(main, a_to, error);
				if (!error) {
					return true;
				}
			}
		}
		fs::remove(main, error);
		fs::remove(companion, error);
		return false;  // the journey removes the destination pair on failure
	}

	// Only the watcher polls. F4SE and the game finish their files at different times.
	class Poll
	{
	public:
		bool Complete(const std::filesystem::path& a_save, const std::filesystem::path& a_companion)
		{
			std::error_code error;
			const auto main = std::filesystem::file_size(a_save, error);
			if (error || !main) {
				last.clear();
				return false;
			}
			const auto companion = std::filesystem::file_size(a_companion, error);
			if (error || !companion) {
				last.clear();
				return false;
			}
			const bool same = last == a_save && size == main && other == companion;
			last = a_save;
			size = main;
			other = companion;
			if (!same) {
				return false;
			}
			std::ifstream file(a_save, std::ios::binary);
			return Plugins(file).has_value() && file.peek() != std::char_traits<char>::eof();
		}

	private:
		std::filesystem::path last;
		std::uintmax_t size{}, other{};
	};
}
