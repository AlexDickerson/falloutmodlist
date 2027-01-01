#pragma once

// One shell by shell reload: which rounds count, and where the animation jumps to. Nothing here touches the game.
//
// Based on HaBCR by MasterShrew, https://github.com/EnclaveShrew/HaBCR at commit 35fc391 (MIT, see THIRD-PARTY-NOTICES.md).

#include "Tubes.h"

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <string_view>
#include <vector>

namespace ShellReload
{
	inline bool Same(std::string_view a_text, std::string_view a_other)
	{
		const auto lower = [](char a_c) { return a_c >= 'A' && a_c <= 'Z' ? static_cast<char>(a_c + 32) : a_c; };
		return std::ranges::equal(a_text, a_other, {}, lower, lower);
	}

	struct Annotation
	{
		float            time;
		std::string_view text;
	};

	// What a reload animation says about its loop.
	struct Marks
	{
		std::optional<float> loopStart;
		std::optional<float> loopEnd;
		std::optional<float> outroStart;
		std::vector<float>   cancelPoints;
		std::uint32_t        before{ 0 };   // rounds that go in ahead of the loop,
		std::uint32_t        perLoop{ 1 };  // in each turn of it,
		std::uint32_t        after{ 0 };    // and behind it
		bool                 introEssential{ false };
		bool                 event00{ false };  // the marker of the older Bullet Counted Reload

		[[nodiscard]] bool HasLoop() const { return loopStart && loopEnd && *loopStart < *loopEnd; }

		static Marks Read(const std::vector<Annotation>& a_annotations)
		{
			Marks              marks;
			std::vector<float> rounds;
			for (const auto& [time, text] : a_annotations) {
				if (Same(text, "HaBCR_LoopStart")) {
					marks.loopStart = time;
				} else if (Same(text, "HaBCR_LoopEnd")) {
					marks.loopEnd = time;
				} else if (Same(text, "HaBCR_CancelPoint")) {
					marks.cancelPoints.push_back(time);
				} else if (Same(text, "HaBCR_OutroStart")) {
					marks.outroStart = time;
				} else if (Same(text, "HaBCR_IntroEssential")) {
					marks.introEssential = true;
				} else if (Same(text, "event00")) {
					marks.event00 = true;
				} else if (Same(text, "reloadComplete")) {
					rounds.push_back(time);
				}
			}
			std::ranges::sort(marks.cancelPoints);
			if (marks.HasLoop()) {
				std::uint32_t inLoop = 0;
				for (const auto time : rounds) {
					++(time < *marks.loopStart ? marks.before : time <= *marks.loopEnd ? inLoop : marks.after);
				}
				marks.perLoop = std::max(inLoop, 1u);
			}
			return marks;
		}
	};

	class Session
	{
	public:
		enum class Phase
		{
			kIdle,
			kStarted,  // the animation's marks aren't known yet
			kLooping,
			kOutro  // stopped early, and the closing part puts in rounds of its own
		};

		enum class Mode
		{
			kNone,  // an ordinary reload
			kMarked,
			kEvent00
		};

		enum class Round
		{
			kIgnored,
			kCounted,
			kStop  // event00 only: leave the reload now
		};

		struct Step
		{
			std::optional<float> jump;
			bool                 ended{ false };
		};

		void Begin(std::uint32_t a_loaded, std::uint32_t a_capacity, std::uint32_t a_spare, Tube a_rule = Tube::kNone)
		{
			*this = {};
			phase = Phase::kStarted;
			starting = a_loaded;
			spare = a_spare;
			Settle(a_capacity, a_rule);
		}

		// The input check can temporarily raise a tube from six to seven.
		// Re-read before the first insertion, while no capacity is held.
		void Settle(std::uint32_t a_capacity, Tube a_rule)
		{
			if (phase != Phase::kStarted || mode != Mode::kNone) {
				return;
			}
			capacity = a_capacity;
			rule = a_capacity > 1 && a_capacity < UINT16_MAX ? a_rule : Tube::kNone;
			SetTarget(Extra(rule) && (starting > 0 || rule == Tube::kPort));
		}

		// Whether this animation loads round by round.
		bool Found(const Marks& a_marks)
		{
			if (phase != Phase::kStarted || wanted == 0) {
				return false;
			}
			if (a_marks.HasLoop()) {
				mode = Mode::kMarked;
				marks = a_marks;
			} else if (a_marks.event00) {
				mode = Mode::kEvent00;
				marks = {};
			} else {
				return false;
			}
			// Standard 590 closes over the first shell before the loop. AltReload racks last.
			// Decide only once, even when a view change replaces the clip.
			if (!selected && rule == Tube::kByClip && starting == 0) {
				SetTarget(a_marks.HasLoop() && a_marks.before == 1 && a_marks.after == 0);
			}
			selected = true;
			phase = Phase::kLooping;
			inLoop = 0;
			nextCancel = 0;
			return true;
		}

		// The clip is gone while the reload goes on, such as when the view changes. The count stays.
		void LostClip()
		{
			if (phase == Phase::kLooping && mode == Mode::kMarked) {
				phase = Phase::kStarted;
			}
		}

		// The animation reached reloadComplete.
		Round Complete(float a_time)
		{
			if (phase != Phase::kStarted && phase != Phase::kLooping) {
				return Round::kIgnored;
			}
			if (mode == Mode::kMarked) {
				const bool intro = marks.introEssential && counted < marks.before && counted < wanted;
				if (stop || (Finished() && !intro)) {
					return Round::kIgnored;
				}
				++counted;
				if (a_time >= *marks.loopStart && inLoop < marks.perLoop) {
					++inLoop;
				}
				return Round::kCounted;
			}
			if (mode == Mode::kEvent00 && !waitingEnd) {
				if (stop) {
					return Round::kStop;
				}
				++counted;
				waitingEnd = Finished();
				return Round::kCounted;
			}
			return Round::kIgnored;
		}

		// Each frame, with the time the animation is at.
		Step Tick(float a_time)
		{
			if (phase != Phase::kLooping || mode != Mode::kMarked) {
				return {};
			}
			if (a_time >= *marks.loopStart && inLoop == 0) {
				if (stop && counted > 0) {
					return Stop(StopTarget());
				}
				if (Finished()) {
					return Done(DoneTarget());
				}
			}
			while (nextCancel < marks.cancelPoints.size() && a_time >= marks.cancelPoints[nextCancel]) {
				++nextCancel;
				if (Finished()) {
					return Done(DoneTarget());
				}
				if (stop) {
					return Stop(StopTarget());
				}
			}
			if (a_time < *marks.loopEnd) {
				return {};
			}
			if (Finished()) {
				return Done(std::nullopt);
			}
			if (stop) {
				return Stop(marks.outroStart);
			}
			inLoop = 0;
			nextCancel = 0;
			return { marks.loopStart, false };
		}

		// The player wants to shoot or stop. Only once a round is in.
		bool AskStop()
		{
			if (!Active() || phase == Phase::kOutro || stop || counted == 0 || counted >= wanted) {
				return false;
			}
			return stop = true;
		}

		// event00 only: all rounds are in, and the rest of the animation would show more.
		[[nodiscard]] bool WaitingForEnd() const
		{
			// A full reload from empty needs the closing part of the animation.
			return Active() && mode == Mode::kEvent00 && waitingEnd && (starting > 0 || starting + counted < target);
		}
		[[nodiscard]] bool Active() const { return phase != Phase::kIdle; }
		[[nodiscard]] bool Searching() const { return phase == Phase::kStarted && wanted > 0; }

		// How many rounds the gun may hold for now. The game fills it up to this at reloadComplete.
		[[nodiscard]] std::uint32_t Limit() const
		{
			return starting + (phase == Phase::kOutro ? std::min(counted + marks.after, wanted) : counted);
		}

		[[nodiscard]] Phase         GetPhase() const { return phase; }
		[[nodiscard]] Mode          GetMode() const { return mode; }
		[[nodiscard]] std::uint32_t Counted() const { return counted; }
		[[nodiscard]] std::uint32_t Wanted() const { return wanted; }

	private:
		void SetTarget(bool a_extra)
		{
			target = capacity + (a_extra ? 1u : 0u);
			wanted = std::min(target > starting ? target - starting : 0u, spare);
		}

		[[nodiscard]] bool Finished() const { return counted + marks.after >= wanted; }

		[[nodiscard]] float DoneTarget() const
		{
			return marks.introEssential && counted >= wanted && marks.outroStart ? *marks.outroStart : *marks.loopEnd;
		}

		[[nodiscard]] float StopTarget() const { return marks.outroStart.value_or(*marks.loopEnd); }

		Step Done(std::optional<float> a_jump)
		{
			phase = Phase::kIdle;
			return { a_jump, true };
		}

		Step Stop(std::optional<float> a_jump)
		{
			if (marks.after == 0) {
				return Done(a_jump);
			}
			phase = Phase::kOutro;
			return { a_jump, false };
		}

		Phase         phase{ Phase::kIdle };
		Mode          mode{ Mode::kNone };
		Marks         marks;
		std::uint32_t starting{ 0 };
		std::uint32_t capacity{ 0 };
		std::uint32_t wanted{ 0 };
		std::uint32_t spare{ 0 };
		std::uint32_t target{ 0 };
		Tube          rule{ Tube::kNone };
		bool          selected{ false };
		std::uint32_t counted{ 0 };
		std::uint32_t inLoop{ 0 };  // rounds in this turn of the loop
		std::size_t   nextCancel{ 0 };
		bool          stop{ false };
		bool          waitingEnd{ false };
	};

	// The gun's magazine size, lowered for as long as a reload goes on. Data is the game's own record of it.
	class Capacity
	{
	public:
		// a_size has to stay valid until Restore.
		void Take(std::uint16_t* a_size, bool a_extra = false)
		{
			Restore();
			size = a_size;
			own = a_size ? *a_size : 0;
			written = own;
			extra = a_extra && own > 1 && own < UINT16_MAX;
		}

		void Limit(std::uint32_t a_rounds)
		{
			if (!size) {
				return;
			}
			if (*size != written) {
				own = *size;  // changed by someone else meanwhile
				extra = false;
			}
			written = static_cast<std::uint16_t>(std::min<std::uint32_t>(a_rounds, own + (extra ? 1u : 0u)));
			*size = written;
		}

		// Leaves a size alone that someone else has set since.
		void Restore()
		{
			if (size && *size == written) {
				*size = own;
			}
			size = nullptr;
		}

		[[nodiscard]] bool Held() const { return size != nullptr; }

	private:
		std::uint16_t* size{ nullptr };
		std::uint16_t  own{ 0 };
		std::uint16_t  written{ 0 };
		bool           extra{ false };
	};
}
