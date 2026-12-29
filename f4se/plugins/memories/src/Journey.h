#pragma once

// The way into a memory and back, one step at a time. Knows nothing of the game: it is told what happened and answers
// with what to do next, so it can be tested on its own.
//
//   Home -> Saving -> Leaving -> Inside -> Returning -> Home
//
// The note of a journey starts as "left" and only becomes "done" at the end of the scene. So whatever goes wrong in
// between, the save from before the memory brings the player back without a reward.

#include <atomic>
#include <cstdint>
#include <deque>
#include <functional>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace Journey
{
	enum class Phase
	{
		Home,
		Saving,       // the player's own game is being saved
		Leaving,      // the prepared save is loading
		Registering,  // the game didn't find the prepared save, so it writes a save of that name first
		Inside,
		Returning
	};

	enum class Do
	{
		NoteLeft,      // write down that the journey began
		NoteDone,      // write down that the scene was finished
		Save,          // text: the name
		PlaceScene,    // put the prepared save where the game looks for saves
		RemoveScene,   // and take it away again
		Load,          // text: the name
		BlockSaving,
		AllowSaving,
		TidyUp,        // older saves from before a memory are no longer needed
		Tell           // text: a message for the player
	};

	struct Step
	{
		Do          what;
		std::string text{};

		bool operator==(const Step&) const = default;
	};
	using Steps = std::vector<Step>;

	inline constexpr std::string_view SCENE{ "MemoryScene" };
	inline constexpr std::string_view RETURN{ "MemoryReturn" };

	// Queue operations run under the caller's lock. A popped task checks again outside
	// the lock, since commands can call back into the plugin.
	class Tasks
	{
	public:
		using Task = std::function<void()>;

		void Invalidate()
		{
			++generation;
			queue.clear();
		}

		[[nodiscard]] std::uint64_t Generation() const { return generation.load(); }
		[[nodiscard]] bool Empty() const { return queue.empty(); }

		void Push(Task a_task)
		{
			queue.push_back([this, game = Generation(), task = std::move(a_task)] {
				if (game == Generation()) {
					task();
				}
			});
		}

		Task Pop()
		{
			auto task = std::move(queue.front());
			queue.pop_front();
			return task;
		}

	private:
		std::atomic<std::uint64_t> generation{};
		std::deque<Task> queue;
	};

	class Machine
	{
	public:
		static constexpr double SAVE_TIME{ 30 };
		static constexpr double START_TIME{ 10 };  // until a load that was asked for begins
		static constexpr double LOAD_TIME{ 180 };

		[[nodiscard]] Phase              Where() const { return phase; }
		[[nodiscard]] const std::string& Ticket() const { return ticket; }
		[[nodiscard]] std::string        ReturnName() const { return std::string(RETURN) + ticket; }

		// The save that Tick has to look for, or nothing.
		[[nodiscard]] std::string Awaited() const
		{
			return phase == Phase::Saving ? ReturnName() : phase == Phase::Registering ? std::string(SCENE) : std::string();
		}

		// Nothing in the answer: not now, because a journey is under way.
		Steps Enter(std::string a_ticket, double a_now)
		{
			if (phase != Phase::Home) {
				return {};
			}
			ticket = std::move(a_ticket);
			registered = retried = false;
			save = Save::Waiting;
			Go(Phase::Saving, a_now + SAVE_TIME);
			return { { Do::NoteLeft }, { Do::Save, ReturnName() } };
		}

		Steps Finish(bool a_done, double a_now)
		{
			if (phase != Phase::Inside) {
				return {};
			}
			Go(Phase::Returning, a_now + START_TIME);
			retried = false;
			Steps steps;
			if (a_done) {
				steps.push_back({ Do::NoteDone });
			}
			steps.push_back({ Do::Load, ReturnName() });
			return steps;
		}

		[[nodiscard]] bool Posted() const { return save == Save::Posted; }

		void SaveBegins(std::string_view a_name)
		{
			if (!a_name.empty() && a_name == Awaited() && save != Save::Failed) {
				save = phase == Phase::Saving ? Save::NeedsTicket : Save::Writing;
			}
		}

		void TicketWritten(bool a_ok)
		{
			if (save == Save::NeedsTicket) {
				save = a_ok ? Save::Writing : Save::Failed;
			}
		}

		void SaveEnds(std::string_view a_name)
		{
			if (save == Save::Writing && !a_name.empty() && a_name == Awaited()) {
				save = Save::Posted;
			}
		}

		// a_written: both files of the save named by Awaited() have settled.
		Steps Tick(bool a_written, double a_now)
		{
			switch (phase) {
			case Phase::Saving:
				if (save == Save::Failed) {
					return GiveUp("The game could not be saved, so the memory was not started.");
				}
				if (a_written && save == Save::Posted) {
					Go(Phase::Leaving, a_now + START_TIME);
					return { { Do::TidyUp }, { Do::PlaceScene }, { Do::Load, std::string(SCENE) } };
				}
				return Late(a_now) ? GiveUp("The game could not be saved, so the memory was not started.") : Steps{};
			case Phase::Registering:
				if (a_written && save == Save::Posted) {
					Go(Phase::Leaving, a_now + START_TIME);
					return { { Do::PlaceScene }, { Do::Load, std::string(SCENE) } };
				}
				return Late(a_now) ? GiveUp("The memory could not be loaded.") : Steps{};
			case Phase::Leaving:
				if (!Late(a_now)) {
					return {};
				}
				if (!loading && !registered) {
					registered = true;
					save = Save::Waiting;
					Go(Phase::Registering, a_now + SAVE_TIME);
					return { { Do::RemoveScene }, { Do::Save, std::string(SCENE) } };
				}
				return GiveUp("The memory could not be loaded.");
			case Phase::Returning:
				if (!Late(a_now)) {
					return {};
				}
				return LoadHomeAgain(a_now);
			default:
				return {};
			}
		}

		// The game begins to load a save, for us or because the player or the game wants to.
		Steps LoadBegins(std::string_view a_name, double a_now)
		{
			loading = true;
			deadline = a_now + LOAD_TIME;
			if (phase == Phase::Home) {
				return {};
			}
			if (a_name == ReturnName()) {
				// Also when the player died: the game then loads the newest save by itself.
				phase = Phase::Returning;
			} else if (a_name != SCENE || (phase != Phase::Leaving && phase != Phase::Inside)) {
				phase = Phase::Home;  // the player went to another game
				blocked = true;
			}
			return {};
		}

		Steps LoadEnds(bool a_worked, double a_now)
		{
			loading = false;
			switch (phase) {
			case Phase::Leaving:
			case Phase::Inside:
				if (a_worked) {
					phase = Phase::Inside;
					return { { Do::BlockSaving } };
				}
				// What a failed load leaves behind is anyone's guess, so go back to a known state.
				Go(Phase::Returning, a_now + START_TIME);
				retried = false;
				return { { Do::Tell, "The memory could not be loaded." }, { Do::Load, ReturnName() } };
			case Phase::Returning:
				if (a_worked) {
					phase = Phase::Home;
					return { { Do::AllowSaving }, { Do::RemoveScene } };
				}
				return LoadHomeAgain(a_now);
			default:
				// Not before the load, which could bring back what was set.
				return std::exchange(blocked, false) ? Steps{ { Do::AllowSaving }, { Do::RemoveScene } } : Steps{};
			}
		}

		Steps NewGame()
		{
			loading = false;
			if (phase == Phase::Home && !blocked) {
				return {};
			}
			blocked = false;
			phase = Phase::Home;
			return { { Do::AllowSaving }, { Do::RemoveScene } };
		}

	private:
		void Go(Phase a_phase, double a_deadline)
		{
			phase = a_phase;
			deadline = a_deadline;
			loading = false;
		}

		[[nodiscard]] bool Late(double a_now) const { return a_now >= deadline; }

		Steps GiveUp(const char* a_why)
		{
			phase = Phase::Home;
			return { { Do::AllowSaving }, { Do::RemoveScene }, { Do::Tell, a_why } };
		}

		Steps LoadHomeAgain(double a_now)
		{
			if (!retried) {
				Go(Phase::Returning, a_now + START_TIME);
				retried = true;
				return { { Do::Load, ReturnName() } };
			}
			return GiveUp(("Load the save " + ReturnName() + " to get back to your game.").c_str());
		}

		enum class Save { Waiting, NeedsTicket, Writing, Posted, Failed };
		Save        save{ Save::Waiting };
		Phase       phase{ Phase::Home };
		std::string ticket;
		double      deadline{ 0 };
		bool        loading{ false };
		bool        registered{ false };
		bool        retried{ false };
		bool        blocked{ false };  // still, although the player left the memory
	};
}
