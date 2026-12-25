#pragma once

#include <algorithm>
#include <charconv>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <optional>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <variant>
#include <vector>

// A plan is a text file, written by tools/ai-tests. It names the test cell, then lists runs. Each run puts a group of
// enemies in place and goes through its steps one after the other:
//
//   course <plugin> <cell ID> <arrival x> <y> <z> <coc command>
//   visit <coc command>               in place of course and runs: go there and stay until told to stop
//   quiet <plugin> <quest ID>           this quest doesn't start with the new game
//   run <name> <button ID> <first enemy ID> <last enemy ID>
//     place <x> <y> <z> <heading>       put the player there
//     move <x> <y> <z> <speed>          slide the player there in a straight line, units per second
//     vanish                            take the player out of everyone's sight and reach
//     noise <level>                     a noise at the player's place; a gunshot is 100
//     console <command>                 {805} becomes the full form ID of that object in the course's plugin
//     until <enemy ID> <seconds>        wait for this enemy to enter combat; the run is invalid if it takes longer
//     wait <seconds>
//
// IDs are hexadecimal, without load order.
namespace Plan
{
	struct Point
	{
		float x{ 0.0f };
		float y{ 0.0f };
		float z{ 0.0f };
	};

	struct Place
	{
		Point to;
		float heading{ 0.0f };
	};
	struct Move
	{
		Point to;
		float speed{ 0.0f };
	};
	struct Vanish
	{};
	struct Noise
	{
		std::int32_t level{ 0 };
	};
	struct Command
	{
		std::string text;
	};
	struct Until
	{
		std::uint32_t enemy{ 0 };
		float         seconds{ 0.0f };
	};
	struct Wait
	{
		float seconds{ 0.0f };
	};

	using Step = std::variant<Place, Move, Vanish, Noise, Command, Until, Wait>;

	struct Run
	{
		std::string       name;
		std::uint32_t     button{ 0 };
		std::uint32_t     firstEnemy{ 0 };
		std::uint32_t     lastEnemy{ 0 };
		std::vector<Step> steps;
	};

	struct Quest
	{
		std::string   plugin;
		std::uint32_t id{ 0 };
	};

	struct Suite
	{
		std::string        plugin;
		std::uint32_t      cell{ 0 };
		Point              arrival;
		std::string        travel;
		std::vector<Quest> quiet;
		std::vector<Run>   runs;
		bool               visit{ false };
	};

	namespace detail
	{
		class Words
		{
		public:
			explicit Words(const std::string& a_line) :
				stream(a_line)
			{}

			std::string Word()
			{
				std::string word;
				if (!(stream >> word)) {
					throw std::runtime_error("something is missing");
				}
				return word;
			}

			std::uint32_t Id()
			{
				const auto    word = Word();
				std::uint32_t value = 0;
				const auto    end = word.data() + word.size();
				const auto    result = std::from_chars(word.data(), end, value, 16);
				if (result.ec != std::errc{} || result.ptr != end) {
					throw std::runtime_error("not an ID: " + word);
				}
				return value;
			}

			float Number()
			{
				const auto word = Word();
				float      value = 0.0f;
				const auto end = word.data() + word.size();
				const auto result = std::from_chars(word.data(), end, value);
				if (result.ec != std::errc{} || result.ptr != end || !std::isfinite(value)) {
					throw std::runtime_error("not a number: " + word);
				}
				return value;
			}

			float Positive()
			{
				const auto value = Number();
				if (value <= 0.0f) {
					throw std::runtime_error("must be above 0");
				}
				return value;
			}

			// Braces initialize in order, unlike function arguments.
			Point Place() { return Point{ Number(), Number(), Number() }; }

			std::string Rest()
			{
				std::string rest;
				std::getline(stream >> std::ws, rest);
				if (rest.empty()) {
					throw std::runtime_error("something is missing");
				}
				return rest;
			}

			void End()
			{
				if (std::string word; stream >> word) {
					throw std::runtime_error("too much: " + word);
				}
			}

		private:
			std::istringstream stream;
		};

		inline Step ReadStep(const std::string& a_kind, Words& a_words)
		{
			if (a_kind == "place") {
				return Place{ a_words.Place(), a_words.Number() };
			}
			if (a_kind == "move") {
				return Move{ a_words.Place(), a_words.Positive() };
			}
			if (a_kind == "vanish") {
				return Vanish{};
			}
			if (a_kind == "noise") {
				return Noise{ static_cast<std::int32_t>(a_words.Positive()) };
			}
			if (a_kind == "console") {
				return Command{ a_words.Rest() };
			}
			if (a_kind == "until") {
				return Until{ a_words.Id(), a_words.Positive() };
			}
			if (a_kind == "wait") {
				return Wait{ a_words.Positive() };
			}
			throw std::runtime_error("unknown step: " + a_kind);
		}
	}

	// Throws std::runtime_error, with the line, if anything is wrong. A test must not run half understood.
	inline Suite Parse(std::string_view a_text)
	{
		Suite              suite;
		std::istringstream lines{ std::string(a_text) };
		std::string        line;
		for (int number = 1; std::getline(lines, line); ++number) {
			while (!line.empty() && (line.back() == '\r' || line.back() == ' ')) {
				line.pop_back();
			}
			const auto first = line.find_first_not_of(" \t");
			if (first == line.npos || line[first] == '#') {
				continue;
			}
			try {
				detail::Words words(line);
				const auto    kind = words.Word();
				if (kind == "course") {
					suite.plugin = words.Word();
					suite.cell = words.Id();
					suite.arrival = words.Place();
					suite.travel = words.Rest();
				} else if (kind == "visit") {
					suite.visit = true;
					suite.travel = words.Rest();
				} else if (kind == "quiet") {
					suite.quiet.push_back({ words.Word(), words.Id() });
				} else if (kind == "run") {
					Run run;
					run.name = words.Word();
					run.button = words.Id();
					run.firstEnemy = words.Id();
					run.lastEnemy = words.Id();
					if (run.lastEnemy < run.firstEnemy || run.lastEnemy - run.firstEnemy > 100) {
						throw std::runtime_error("the enemies are out of order");
					}
					suite.runs.push_back(std::move(run));
				} else if (suite.runs.empty()) {
					throw std::runtime_error("a step before the first run");
				} else {
					suite.runs.back().steps.push_back(detail::ReadStep(kind, words));
				}
				words.End();
			} catch (const std::runtime_error& error) {
				throw std::runtime_error("line " + std::to_string(number) + ": " + error.what());
			}
		}
		if (suite.visit) {
			if (!suite.plugin.empty() || !suite.runs.empty()) {
				throw std::runtime_error("a visit has no course and no runs");
			}
			return suite;
		}
		if (suite.plugin.empty() || suite.runs.empty()) {
			throw std::runtime_error("the plan needs a course and at least one run");
		}
		return suite;
	}

	// run.ps1 renews the plan's date every few seconds while it waits for the game. A plan that nobody renews is left over
	// from a session that was cut short, and must not take over a normal start. Nor may one dated in the future.
	constexpr bool IsFresh(std::chrono::seconds a_age) { return a_age >= std::chrono::seconds(-5) && a_age <= std::chrono::seconds(60); }

	// Replaces {805} with the form ID that a_resolve gives for it.
	template <class F>
	std::string FillIds(const std::string& a_command, F&& a_resolve)
	{
		std::string out;
		std::size_t at = 0;
		while (true) {
			const auto open = a_command.find('{', at);
			const auto close = open == a_command.npos ? open : a_command.find('}', open);
			if (close == a_command.npos) {
				return out + a_command.substr(at);
			}
			std::ostringstream full;
			full << std::hex << std::uppercase << a_resolve(detail::Words(a_command.substr(open + 1, close - open - 1)).Id());
			out += a_command.substr(at, open - at) + full.str();
			at = close + 1;
		}
	}

	// What the steps do to the game.
	class World
	{
	public:
		virtual ~World() = default;

		virtual Point PlayerPosition() = 0;
		virtual void  PutPlayer(const Point& a_place, std::optional<float> a_heading) = 0;
		virtual void  HidePlayer() = 0;
		virtual void  MakeNoise(std::int32_t a_level) = 0;
		virtual void  RunCommand(const std::string& a_command) = 0;
		virtual bool  InCombat(std::uint32_t a_enemy) = 0;
		virtual void  Note(const std::string& a_text) = 0;  // for the record
	};

	// Goes through a run's steps. Call Tick often, with a clock in seconds that stands still while the game is paused.
	class Player
	{
	public:
		enum class State
		{
			kRunning,
			kDone,
			kInvalid  // an enemy didn't do what the run is built on, so it says nothing about the behavior under test
		};

		Player(const std::vector<Step>& a_steps, float a_now) :
			steps(&a_steps), started(a_now)
		{}

		State Tick(World& a_world, float a_now)
		{
			while (state == State::kRunning) {
				if (at == steps->size()) {
					state = State::kDone;
					break;
				}
				const auto& step = (*steps)[at];
				if (!entered) {
					entered = true;
					started = a_now;
					from = a_world.PlayerPosition();
				}
				if (!std::visit([&](const auto& a_step) { return Do(a_step, a_world, a_now - started); }, step)) {
					break;
				}
				++at;
				entered = false;
			}
			return state;
		}

	private:
		// Each returns true when the step is over.
		static bool Do(const Place& a_step, World& a_world, float)
		{
			a_world.PutPlayer(a_step.to, a_step.heading);
			a_world.Note("place");
			return true;
		}

		bool Do(const Move& a_step, World& a_world, float a_elapsed) const
		{
			const Point way{ a_step.to.x - from.x, a_step.to.y - from.y, a_step.to.z - from.z };
			const float length = std::hypot(way.x, way.y, way.z);
			const float part = length > 0.0f ? std::min(1.0f, a_elapsed * a_step.speed / length) : 1.0f;
			const float heading = std::atan2(way.x, way.y) * 57.29578f;  // 0 is north, clockwise
			a_world.PutPlayer({ from.x + way.x * part, from.y + way.y * part, from.z + way.z * part },
				length > 0.0f ? std::optional{ heading < 0.0f ? heading + 360.0f : heading } : std::nullopt);
			return part >= 1.0f;
		}

		static bool Do(const Vanish&, World& a_world, float)
		{
			a_world.HidePlayer();
			a_world.Note("vanish");
			return true;
		}

		static bool Do(const Noise& a_step, World& a_world, float)
		{
			a_world.MakeNoise(a_step.level);
			a_world.Note("noise " + std::to_string(a_step.level));
			return true;
		}

		static bool Do(const Command& a_step, World& a_world, float)
		{
			a_world.RunCommand(a_step.text);
			a_world.Note("console " + a_step.text);
			return true;
		}

		bool Do(const Until& a_step, World& a_world, float a_elapsed)
		{
			if (a_world.InCombat(a_step.enemy)) {
				a_world.Note("until reached");
				return true;
			}
			if (a_elapsed > a_step.seconds) {
				a_world.Note("until timed out");
				state = State::kInvalid;
			}
			return false;
		}

		static bool Do(const Wait& a_step, World&, float a_elapsed) { return a_elapsed >= a_step.seconds; }

		const std::vector<Step>* steps;
		std::size_t              at{ 0 };
		bool                     entered{ false };
		float                    started{ 0.0f };
		Point                    from;
		State                    state{ State::kRunning };
	};
}
