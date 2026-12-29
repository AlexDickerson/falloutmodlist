#pragma once

// One small file per journey, outside the saves, because loading a save would undo anything in the game.

#include <filesystem>
#include <fstream>
#include <optional>
#include <string>
#include <string_view>

namespace Notes
{
	struct Note
	{
		std::string memory;
		bool        done{ false };       // the scene was finished
		bool        collected{ false };  // the player came back and has saved since
	};

	inline bool ValidTicket(std::string_view a_ticket)
	{
		return a_ticket.size() == 16 && a_ticket.find_first_not_of("0123456789ABCDEF") == std::string_view::npos;
	}

	inline std::filesystem::path File(const std::filesystem::path& a_folder, const std::string& a_ticket)
	{
		if (!ValidTicket(a_ticket)) {
			return {};
		}
		return a_folder / (a_ticket + ".txt");
	}

	inline bool Write(const std::filesystem::path& a_file, const Note& a_note)
	{
		if (a_file.empty()) {
			return false;
		}
		std::error_code error;
		std::filesystem::create_directories(a_file.parent_path(), error);
		auto fresh = a_file;
		fresh += ".new";
		{
			std::ofstream out(fresh, std::ios::trunc);
			out << a_note.memory << '\n' << (a_note.done ? "done" : "left") << '\n' << (a_note.collected ? "collected" : "open") << '\n';
			if (!out.flush()) {
				return false;
			}
		}
		std::filesystem::rename(fresh, a_file, error);  // so that a crash can't leave half a note
		return !error;
	}

	inline std::optional<Note> Read(const std::filesystem::path& a_file)
	{
		std::ifstream in(a_file);
		Note          note;
		std::string   outcome, state;
		if (!std::getline(in, note.memory) || !std::getline(in, outcome) || !std::getline(in, state)) {
			return std::nullopt;
		}
		note.done = outcome == "done";
		note.collected = state == "collected";
		return note;
	}
}
