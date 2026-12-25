#include "Mailbox.h"

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <iterator>
#include <stdexcept>
#include <system_error>
#include <thread>

namespace fs = std::filesystem;

namespace Mailbox
{
	namespace
	{
		std::string ToUtf8(const fs::path& a_path)
		{
			const auto text = a_path.u8string();
			return { text.begin(), text.end() };
		}

		fs::path FromUtf8(std::string_view a_text)
		{
			return std::u8string(a_text.begin(), a_text.end());
		}

		// Length of the UTF-8 sequence at the start of a_text, or 0 if it isn't valid.
		std::size_t SequenceLength(std::string_view a_text)
		{
			const auto at = [&](std::size_t i) { return static_cast<std::uint8_t>(a_text[i]); };

			const auto  lead = at(0);
			std::size_t length = 0;
			if (lead < 0x80) {
				return 1;
			} else if (lead >= 0xC2 && lead <= 0xDF) {
				length = 2;
			} else if (lead >= 0xE0 && lead <= 0xEF) {
				length = 3;
			} else if (lead >= 0xF0 && lead <= 0xF4) {
				length = 4;
			} else {
				return 0;
			}

			if (a_text.size() < length) {
				return 0;
			}
			for (std::size_t i = 1; i < length; ++i) {
				if ((at(i) & 0xC0) != 0x80) {
					return 0;
				}
			}

			const bool overlong = (lead == 0xE0 && at(1) < 0xA0) || (lead == 0xF0 && at(1) < 0x90);
			const bool surrogate = lead == 0xED && at(1) > 0x9F;
			const bool tooLarge = lead == 0xF4 && at(1) > 0x8F;
			return overlong || surrogate || tooLarge ? 0 : length;
		}

		bool IsUtf8(std::string_view a_text)
		{
			while (!a_text.empty()) {
				const auto length = SequenceLength(a_text);
				if (length == 0) {
					return false;
				}
				a_text.remove_prefix(length);
			}
			return true;
		}

		// A virus scanner or a reader can hold a new file for a moment on Windows. Tries for three seconds.
		template <class F>
		bool Patiently(F a_try)
		{
			for (int left = 30; !a_try(); --left) {
				if (left == 0) {
					return false;
				}
				std::this_thread::sleep_for(std::chrono::milliseconds(100));
			}
			return true;
		}

		void Remove(const fs::path& a_path)
		{
			std::error_code error;
			Patiently([&]() { fs::remove(a_path, error); return !error; });
		}

		// Readers never see a half-written file.
		void WriteWhole(const fs::path& a_path, std::string_view a_text)
		{
			auto temp = a_path;
			temp += ".tmp";
			{
				std::ofstream file(temp, std::ios::binary | std::ios::trunc);
				file.write(a_text.data(), static_cast<std::streamsize>(a_text.size()));
				file.close();
				if (!file) {
					throw std::runtime_error("could not write " + ToUtf8(temp));
				}
			}
			std::error_code error;
			if (!Patiently([&]() { fs::rename(temp, a_path, error); return !error; })) {
				throw std::runtime_error("could not write " + ToUtf8(a_path) + ": " + error.message());
			}
		}

		std::string ReadWhole(const fs::path& a_path)
		{
			std::ifstream file;
			if (!Patiently([&]() { file.clear(); file.open(a_path, std::ios::binary); return file.is_open(); })) {
				throw std::runtime_error("could not read " + ToUtf8(a_path));
			}
			return { std::istreambuf_iterator<char>(file), {} };
		}

		std::vector<fs::path> Requests(const fs::path& a_folder)
		{
			std::vector<std::pair<fs::file_time_type, fs::path>> found;
			for (const auto& entry : fs::directory_iterator(a_folder)) {
				std::error_code error;
				const auto      time = entry.last_write_time(error);
				if (!error && entry.path().extension() == ".txt") {
					found.emplace_back(time, entry.path());
				}
			}
			std::ranges::sort(found);

			std::vector<fs::path> paths;
			for (auto& [time, path] : found) {
				paths.push_back(std::move(path));
			}
			return paths;
		}
	}

	std::vector<std::string> ParseCommands(std::string_view a_text)
	{
		constexpr std::string_view blank = " \t\r";

		if (a_text.starts_with("\xEF\xBB\xBF")) {
			a_text.remove_prefix(3);
		}

		std::vector<std::string> commands;
		while (!a_text.empty()) {
			const auto end = a_text.find('\n');
			auto       line = a_text.substr(0, end);
			a_text.remove_prefix(end == a_text.npos ? a_text.size() : end + 1);

			const auto first = line.find_first_not_of(blank);
			if (first == line.npos || line[first] == '#') {
				continue;
			}
			line = line.substr(first, line.find_last_not_of(blank) - first + 1);
			commands.emplace_back(line);
		}
		return commands;
	}

	std::string JsonString(std::string_view a_text)
	{
		const bool  utf8 = IsUtf8(a_text);
		std::string out = "\"";
		for (const char c : a_text) {
			const auto byte = static_cast<std::uint8_t>(c);
			if (c == '"' || c == '\\') {
				out += '\\';
				out += c;
			} else if (c == '\n') {
				out += "\\n";
			} else if (byte < 0x20 || (byte >= 0x80 && !utf8)) {
				char escaped[7];
				std::snprintf(escaped, sizeof(escaped), "\\u%04x", static_cast<unsigned>(byte));
				out += escaped;
			} else {
				out += c;
			}
		}
		return out += '"';
	}

	Box::Box(fs::path a_root) :
		root(std::move(a_root)), inbox(root / "inbox"), running(root / "running"), outbox(root / "outbox")
	{}

	void Box::Open()
	{
		for (const auto& folder : { inbox, running, outbox }) {
			fs::create_directories(folder);
		}
		fs::remove(root / "ready.json");

		for (const auto& path : Requests(running)) {
			Respond(ToUtf8(path.stem()), "the game closed or crashed while this request was running", {});
			fs::remove(path);
		}
		for (const auto& path : Requests(inbox)) {
			Respond(ToUtf8(path.stem()), "sent before the game started, so it was not run", {});
			fs::remove(path);
		}
	}

	void Box::SetReady(std::string_view a_runtime)
	{
		WriteWhole(root / "ready.json", "{\"runtime\":" + JsonString(a_runtime) + "}\n");
	}

	std::optional<Request> Box::Take()
	{
		for (const auto& path : Requests(inbox)) {
			const auto      claimed = running / path.filename();
			std::error_code error;
			fs::rename(path, claimed, error);
			if (error) {
				continue;  // still open in the program that writes it, so try again next time
			}

			const auto text = ReadWhole(claimed);
			Request    request{ ToUtf8(path.stem()), ParseCommands(text) };

			std::string_view problem;
			if (text.find('\0') != text.npos) {
				problem = "the request is not plain text; save it as UTF-8 or ASCII";
			} else if (request.commands.empty()) {
				problem = "the request has no commands";
			}
			if (problem.empty()) {
				return request;
			}
			Respond(request.id, problem, {});
			Remove(claimed);
		}
		return std::nullopt;
	}

	void Box::Finish(const Request& a_request, const std::vector<Result>& a_results)
	{
		Respond(a_request.id, {}, a_results);
		Remove(running / FromUtf8(a_request.id + ".txt"));
	}

	void Box::Respond(const std::string& a_id, std::string_view a_error, const std::vector<Result>& a_results)
	{
		std::string json = "{\"id\":" + JsonString(a_id) + ",\"error\":" + JsonString(a_error) + ",\"results\":[";
		for (std::size_t i = 0; i < a_results.size(); ++i) {
			const auto& result = a_results[i];
			json += i == 0 ? "\n" : ",\n";
			json += "{\"command\":" + JsonString(result.command);
			json += ",\"error\":" + JsonString(result.error);
			json += ",\"output\":" + JsonString(result.output) + "}";
		}
		json += "]}\n";
		WriteWhole(outbox / FromUtf8(a_id + ".json"), json);
	}
}
