#pragma once

// What a memory needs while it runs: when it is over, help for a quest that gets stuck, and the edge of its place.
// Like Journey.h it knows nothing of the game.

#include <algorithm>
#include <charconv>
#include <cstdint>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

namespace Scene
{
	struct Stage
	{
		std::uint32_t quest{ 0 };
		std::uint16_t stage{ 0 };

		bool operator==(const Stage&) const = default;
	};

	// Some time after one stage, or after the arrival, set another one if the quest hasn't got there by itself.
	struct Help
	{
		std::optional<Stage> after;
		Stage                set;
		double               seconds{ 0 };
	};

	struct Edge
	{
		float  x{ 0 };
		float  y{ 0 };
		float  radius{ 0 };  // 0: no edge
		double seconds{ 10 };
	};

	struct Rules
	{
		std::optional<Stage> done;  // the memory is finished
		double               doneDelay{ 8 };
		std::vector<Help>    help;
		Edge                 edge;
	};

	struct Seen
	{
		float x{ 0 };
		float y{ 0 };
		bool  indoors{ false };  // where the coordinates say nothing about the edge
		bool  dead{ false };
	};

	enum class Do
	{
		SetStage,
		Warn,    // the player is past the edge
		Finish,
		Leave
	};

	struct Act
	{
		Do    what;
		Stage stage{};

		bool operator==(const Act&) const = default;
	};
	using Acts = std::vector<Act>;

	class Watcher
	{
	public:
		static constexpr double DEATH_TIME{ 2 };  // before the game loads the newest save by itself
		static constexpr double WARN_AGAIN{ 4 };

		void Start(Rules a_rules)
		{
			*this = {};
			rules = std::move(a_rules);
			waiting = rules.help;
			running = true;
		}

		void Stop() { running = false; }

		[[nodiscard]] bool Running() const { return running; }

		void Reached(Stage a_stage)
		{
			if (running && !std::ranges::contains(reached, a_stage, &Mark::stage)) {
				reached.push_back({ a_stage, clock });
			}
		}

		// a_passed: seconds of play since the last call, without menus and loading.
		Acts Tick(double a_passed, const Seen& a_seen)
		{
			if (!running) {
				return {};
			}
			clock += a_passed;

			// A player who dies after the last blow has still won.
			if (rules.done && Since(*rules.done) >= (a_seen.dead ? 0 : rules.doneDelay)) {
				return End(Do::Finish);
			}
			deadFor = a_seen.dead ? deadFor + a_passed : 0;
			if (deadFor >= DEATH_TIME) {
				return End(Do::Leave);
			}
			if (a_seen.dead) {
				return {};
			}

			Acts acts;
			std::erase_if(waiting, [&](const Help& a_help) {
				if (Since(a_help.set) >= 0) {
					return true;
				}
				if ((a_help.after ? Since(*a_help.after) : clock) < a_help.seconds) {
					return false;
				}
				acts.push_back({ Do::SetStage, a_help.set });
				return true;
			});

			const float x = a_seen.x - rules.edge.x, y = a_seen.y - rules.edge.y;
			const bool  outside = rules.edge.radius > 0 && !a_seen.indoors && x * x + y * y > rules.edge.radius * rules.edge.radius;
			if (!outside) {
				outsideFor = 0;
				warned = -WARN_AGAIN;
				return acts;
			}
			outsideFor += a_passed;
			if (outsideFor >= rules.edge.seconds) {
				return End(Do::Leave);
			}
			if (clock - warned >= WARN_AGAIN) {
				warned = clock;
				acts.push_back({ Do::Warn });
			}
			return acts;
		}

	private:
		struct Mark
		{
			Stage  stage;
			double at;
		};

		// Seconds since a stage, or less than nothing.
		[[nodiscard]] double Since(const Stage& a_stage) const
		{
			const auto mark = std::ranges::find(reached, a_stage, &Mark::stage);
			return mark == reached.end() ? -1 : clock - mark->at;
		}

		Acts End(Do a_how)
		{
			running = false;
			return { { a_how } };
		}

		Rules             rules;
		std::vector<Help> waiting;
		std::vector<Mark> reached;
		double            clock{ 0 };
		double            deadFor{ 0 };
		double            outsideFor{ 0 };
		double            warned{ -WARN_AGAIN };
		bool              running{ false };
	};

	// ------------------------------------------------------------ the text in a memory's ini
	inline std::string_view Trim(std::string_view a_text)
	{
		const auto first = a_text.find_first_not_of(" \t");
		return first == std::string_view::npos ? std::string_view{} : a_text.substr(first, a_text.find_last_not_of(" \t") - first + 1);
	}

	inline std::vector<std::string_view> Split(std::string_view a_text, char a_at)
	{
		std::vector<std::string_view> parts;
		while (true) {
			const auto end = a_text.find(a_at);
			parts.push_back(Trim(a_text.substr(0, end)));
			if (end == std::string_view::npos) {
				return parts;
			}
			a_text.remove_prefix(end + 1);
		}
	}

	template <class T>
	std::optional<T> Number(std::string_view a_text, int a_base = 10)
	{
		T          value{};
		const auto [end, error] = std::from_chars(a_text.data(), a_text.data() + a_text.size(), value, a_base);
		return error == std::errc{} && end == a_text.data() + a_text.size() ? std::optional(value) : std::nullopt;
	}

	// "Plugin.esm|00ABCD|400". a_form finds the quest: (plugin, number) -> form ID, or 0.
	template <class Form>
	std::optional<Stage> ReadStage(std::string_view a_text, Form&& a_form)
	{
		const auto parts = Split(a_text, '|');
		if (parts.size() != 3) {
			return std::nullopt;
		}
		const auto number = Number<std::uint32_t>(parts[1], 16);
		const auto stage = Number<std::uint16_t>(parts[2]);
		if (!number || !stage) {
			return std::nullopt;
		}
		const std::uint32_t quest = a_form(parts[0], *number);
		return quest ? std::optional(Stage{ quest, *stage }) : std::nullopt;
	}

	// "after, set, seconds", where after can be empty.
	template <class Form>
	std::optional<Help> ReadHelp(std::string_view a_text, Form&& a_form)
	{
		const auto parts = Split(a_text, ',');
		if (parts.size() != 3) {
			return std::nullopt;
		}
		const auto after = ReadStage(parts[0], a_form);
		const auto set = ReadStage(parts[1], a_form);
		const auto seconds = Number<std::uint32_t>(parts[2]);
		if (!set || !seconds || (!after && !parts[0].empty())) {
			return std::nullopt;
		}
		return Help{ after, *set, static_cast<double>(*seconds) };
	}
}
