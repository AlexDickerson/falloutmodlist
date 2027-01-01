#include "Session.h"

#include <cstdio>
#include <initializer_list>

using namespace ShellReload;

namespace
{
	struct Played
	{
		std::uint32_t loaded;
		bool          active;
		int           jumps;
		float         at;
	};

	// Plays an animation like the game does: at each reloadComplete it fills the gun up to the size it has then.
	Played Play(const std::vector<Annotation>& a_clip, std::uint32_t a_loaded, std::uint16_t a_size, std::uint32_t a_spare, float a_stopAt = -1.0f, Tube a_rule = Tube::kNone)
	{
		Session       session;
		Capacity      capacity;
		std::uint16_t size = a_size;
		auto          loaded = a_loaded;
		int           jumps = 0;
		session.Begin(a_loaded, a_size, a_spare, a_rule);
		if (session.Found(Marks::Read(a_clip))) {
			capacity.Take(&size, Extra(a_rule));
			capacity.Limit(session.Limit());
		}
		float time = 0.0f;
		float played = 0.0f;
		for (; time < 10.0f && played < 100.0f; played += 0.016f) {
			const auto from = time;
			time += 0.016f;
			for (const auto& [at, text] : a_clip) {
				if (at >= from && at < time && Same(text, "reloadComplete")) {
					if (session.Complete(time) == Session::Round::kCounted) {
						capacity.Limit(session.Limit());
					}
					loaded = std::max(loaded, std::min<std::uint32_t>(size, a_loaded + a_spare));
				}
			}
			if (a_stopAt >= 0.0f && played >= a_stopAt) {
				session.AskStop();
			}
			const auto step = session.Tick(time);
			if (step.jump) {
				time = *step.jump;
				++jumps;
			}
			if (step.ended) {
				capacity.Restore();
			} else if (session.GetPhase() == Session::Phase::kOutro) {
				capacity.Limit(session.Limit());
			}
		}
		const bool active = session.Active();
		capacity.Restore();
		return { size == a_size ? loaded : 9999, active, jumps, time };
	}
}

int main()
{
	int        failures = 0;
	const auto check = [&](bool a_ok, const char* a_what) {
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	};

	const std::vector<Annotation> plain{ { 1.0f, "habcr_loopstart" }, { 1.5f, "reloadComplete" }, { 2.0f, "HaBCR_LoopEnd" } };
	const auto marks = Marks::Read(plain);
	check(marks.HasLoop() && marks.perLoop == 1 && marks.before == 0 && marks.after == 0, "marks are read in any case");
	check(!Marks::Read({ { 2.0f, "HaBCR_LoopStart" }, { 1.0f, "HaBCR_LoopEnd" } }).HasLoop(), "a loop that runs backwards is none");
	check(!Marks::Read({ { 1.0f, "reloadComplete" } }).HasLoop(), "an ordinary reload has no loop");

	check(Play(plain, 0, 6, 100).loaded == 6, "an empty gun is filled");
	check(Play(plain, 0, 6, 100).jumps == 5, "with one turn for each round");
	check(Play(plain, 5, 6, 100).loaded == 6 && Play(plain, 5, 6, 100).jumps == 0, "one missing round takes one turn");
	check(Play(plain, 2, 6, 2).loaded == 4, "no more than the player carries");
	check(Play(plain, 2, 6, 100, 2.2f).loaded == 3, "stopping keeps the rounds that are in");
	check(!Play(plain, 2, 6, 100, 2.2f).active, "and ends the reload");
	check(Play(plain, 2, 6, 100, 0.1f).loaded < 6, "a stop asked before the first round comes after it");

	const std::vector<Annotation> pairs{ { 1.0f, "HaBCR_LoopStart" }, { 1.3f, "reloadComplete" }, { 1.6f, "reloadComplete" }, { 2.0f, "HaBCR_LoopEnd" } };
	check(Play(pairs, 1, 6, 100).loaded == 6, "two in each turn, an odd number missing");

	const std::vector<Annotation> around{ { 0.5f, "reloadComplete" }, { 1.0f, "HaBCR_LoopStart" }, { 1.5f, "reloadComplete" },
		{ 2.0f, "HaBCR_LoopEnd" }, { 2.5f, "reloadComplete" } };
	check(Marks::Read(around).before == 1 && Marks::Read(around).after == 1, "rounds ahead of and behind the loop");
	check(Play(around, 0, 6, 100).loaded == 6, "all are counted");
	check(Play(around, 0, 8, 100, 1.6f).loaded == 3, "a stop still leaves only the closing round to go in");
	check(Play(around, 5, 6, 100).loaded == 6, "one missing goes in behind the loop");

	std::vector<Annotation> outro{ plain };
	outro.push_back({ 1.7f, "HaBCR_CancelPoint" });
	outro.push_back({ 3.0f, "HaBCR_OutroStart" });
	check(Play(outro, 0, 3, 100).loaded == 3, "cancel points end a full reload");
	check(Play(outro, 0, 6, 100, 1.52f).loaded == 1, "and a stopped one");

	Session older;
	older.Begin(1, 4, 100);
	check(older.Found(Marks::Read({ { 0.1f, "event00" } })) && older.GetMode() == Session::Mode::kEvent00, "the older marker");
	check(older.Limit() == 1, "holds the gun at what is loaded");
	older.Complete(0.0f);
	older.Complete(0.0f);
	check(older.Limit() == 3 && !older.WaitingForEnd(), "counts each round");
	check(older.Complete(0.0f) == Session::Round::kCounted && older.WaitingForEnd(), "and waits for the end when full");
	check(older.Complete(0.0f) == Session::Round::kIgnored && older.Limit() == 4, "with no more rounds");
	older.Begin(0, 4, 100);
	older.Found(Marks::Read({ { 0.1f, "event00" } }));
	check(!older.AskStop(), "no stop before a round is in");
	older.Complete(0.0f);
	check(older.AskStop() && older.Complete(0.0f) == Session::Round::kStop && older.Limit() == 1, "a stop leaves at the next round");

	const auto event00 = Marks::Read({ { 0.1f, "event00" } });
	Session fromEmpty;
	fromEmpty.Begin(0, 2, 2);
	fromEmpty.Found(event00);
	fromEmpty.Complete(0.0f);
	fromEmpty.Complete(0.0f);
	check(fromEmpty.Active() && fromEmpty.Limit() == 2 && !fromEmpty.WaitingForEnd(), "event00 plays the closing animation when empty to full");
	check(fromEmpty.Complete(0.0f) == Session::Round::kIgnored, "event00 ignores extra rounds while closing");

	Session partial;
	partial.Begin(1, 2, 2);
	partial.Found(event00);
	partial.Complete(0.0f);
	check(partial.Limit() == 2 && partial.WaitingForEnd(), "event00 can leave early after a partial reload");

	Session shortSupply;
	shortSupply.Begin(0, 2, 1);
	shortSupply.Found(event00);
	shortSupply.Complete(0.0f);
	check(shortSupply.Limit() == 1 && shortSupply.WaitingForEnd(), "event00 can leave early when spare rounds run out");

	Session view;
	view.Begin(0, 4, 100);
	view.Found(marks);
	view.Complete(1.5f);
	view.LostClip();
	check(view.Searching() && view.Limit() == 1 && view.Found(marks) && view.Limit() == 1, "a changed view keeps the count");

	Session full;
	full.Begin(6, 6, 100);
	check(!full.Found(marks), "nothing to do for a full gun");

	std::uint16_t first = 6;
	std::uint16_t second = 8;
	Capacity      capacity;
	capacity.Take(&first);
	capacity.Limit(2);
	check(first == 2, "the size is lowered");
	capacity.Take(&second);
	check(first == 6 && second == 8, "another gun gets nothing of it");
	capacity.Limit(3);
	second = 10;
	capacity.Restore();
	check(second == 10, "someone else's change stays");
	capacity.Take(&second);
	capacity.Limit(20);
	check(second == 10, "never above the gun's own size");
	const auto row = ParseTube("Example.esp|0abc|clip|5|7");
	check(row && row->form == 0xabc && row->sizes.size() == 2 && row->rule == Tube::kByClip, "read tube sizes");
	for (const auto bad : { "", "# note", "x|0|rack|6", "x|1|bad|6", "x|1|port|65535", "x|a|clip|6junk", "x|a|clip|", "x|a|rack|1" }) {
		check(!ParseTube(bad), "skip invalid tube rows");
	}
	const std::vector<Annotation> port{ { 0.5f, "reloadComplete" }, { 1.0f, "HaBCR_LoopStart" },
		{ 1.5f, "reloadComplete" }, { 2.0f, "HaBCR_LoopEnd" } };
	check(Play(port, 0, 7, 20, -1, Tube::kByClip).loaded == 8, "port load plus tube");
	check(Play(plain, 0, 7, 20, -1, Tube::kByClip).loaded == 7, "alternate clip racks last");
	check(Play(port, 0, 7, 20, -1, Tube::kRack).loaded == 7, "essential first tube round is not a chamber round");
	check(Play(port, 0, 8, 20, -1, Tube::kInclusive).loaded == 8, "already includes the chamber");
	check(Play(plain, 7, 7, 20, -1, Tube::kRack).loaded == 8, "top up after racking");
	check(Play(plain, 1, 7, 20, -1, Tube::kRack).jumps == 6, "one extra pass");
	check(Play(plain, 8, 7, 20, -1, Tube::kRack).loaded == 8, "already topped up");
	for (const auto rule : { Tube::kNone, Tube::kRack, Tube::kPort, Tube::kInclusive }) {
		for (const auto start : { 0u, 1u, 6u, 7u }) {
			const auto target = 7u + (Extra(rule) && (start || rule == Tube::kPort) ? 1u : 0u);
			for (auto spare = 0u; spare <= 10; ++spare) {
				const auto wanted = std::min(spare, target - start);
				for (auto stop = 1u; stop <= wanted + 1; ++stop) {
					Session run;
					run.Begin(start, 7, spare, rule);
					check(run.Wanted() == wanted, "room and supply");
					if (!run.Found(marks)) {
						check(!wanted, "only skip a full gun or no spare ammo");
						continue;
					}
					std::uint16_t value = 7;
					Capacity limit;
					limit.Take(&value, Extra(rule));
					for (auto n = 1u; n <= std::min(stop, wanted); ++n) {
						check(run.Complete(1.5f) == Session::Round::kCounted, "one completion");
						limit.Limit(run.Limit());
						check(value == start + n, "one physical round per event");
						if (n == stop && stop < wanted) {
							check(run.AskStop(), "stop after each insertion");
						}
						const auto step = run.Tick(2.0f);
						check(step.ended == (n == std::min(stop, wanted)), "end at requested count");
					}
					limit.Restore();
					check(value == 7, "always restore original capacity");
				}
			}
		}
	}
	Session fixed;
	fixed.Begin(1, 7, 10, Tube::kRack);
	check(fixed.Found(event00), "fixed sequence can top up");
	for (int i = 0; i < 7; ++i) {
		fixed.Complete(0);
	}
	check(fixed.Limit() == 8 && fixed.WaitingForEnd(), "fixed partial can use all seven insertions");
	check(fixed.Complete(0) == Session::Round::kIgnored, "no duplicate credit");
	capacity.Take(&first, true);
	capacity.Limit(99);
	check(first == 7, "at most one above real size");
	capacity.Restore();
	check(first == 6, "save restores original size");
	for (const auto settled : { 6u, 7u }) {
		Session request;
		request.Begin(6, 7, 25, Tube::kRack);
		request.Settle(settled, Tube::kRack);
		check(request.Wanted() == settled - 5, "distinguish borrowed room from a larger attachment");
		check(request.Found(event00), "recognize fixed clip after request");
		request.Complete(1.0f);
		request.Settle(8, Tube::kRack);
		check(request.WaitingForEnd() == (settled == 6), "a borrowed seventh slot cannot grant an eighth");
	}
	return failures;
}
