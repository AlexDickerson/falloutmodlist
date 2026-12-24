#pragma once

#include <filesystem>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

// File protocol between the game and the outside. No game dependency.
//
//   inbox/<id>.txt     request, one console command per line
//   running/<id>.txt   the request while its commands run
//   outbox/<id>.json   response
//   ready.json         exists while the game accepts requests
namespace Mailbox
{
	struct Request
	{
		std::string              id;
		std::vector<std::string> commands;
	};

	struct Result
	{
		std::string command;
		std::string error;   // empty if the command was handed to the game
		std::string output;  // what the console printed, one line per message
	};

	// Skips blank lines and lines that start with '#'.
	std::vector<std::string> ParseCommands(std::string_view a_text);

	// Always returns valid UTF-8. Text that isn't UTF-8 is read as Latin-1.
	std::string JsonString(std::string_view a_text);

	class Box
	{
	public:
		explicit Box(std::filesystem::path a_root);

		// Creates the folders and answers requests left from before this start with an error,
		// so that old commands never run in a new game.
		void Open();

		void SetReady(std::string_view a_runtime);

		// Claims the oldest request. A request that can't be used is answered with an error.
		std::optional<Request> Take();

		void Finish(const Request& a_request, const std::vector<Result>& a_results);

	private:
		void Respond(const std::string& a_id, std::string_view a_error, const std::vector<Result>& a_results);

		std::filesystem::path root;
		std::filesystem::path inbox;
		std::filesystem::path running;
		std::filesystem::path outbox;
	};
}
