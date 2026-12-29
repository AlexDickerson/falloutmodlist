#include "Journey.h"
#include "Notes.h"
#include "SaveFile.h"
#include "Scene.h"

#include <cstdio>
#include <sstream>

using namespace Journey;

namespace
{
	int failures = 0;

	void Check(bool a_ok, const char* a_what)
	{
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failures;
		}
	}

	bool Has(const Steps& a_steps, Do a_what, std::string_view a_text = {})
	{
		for (const auto& step : a_steps) {
			if (step.what == a_what && (a_text.empty() || step.text == a_text)) {
				return true;
			}
		}
		return false;
	}

	void Saved(Machine& a_machine)
	{
		const auto name = a_machine.Awaited();
		a_machine.SaveBegins(name);
		if (name != SCENE) {
			a_machine.TicketWritten(true);
		}
		a_machine.SaveEnds(name);
	}

	void DelayedWork()
	{
		Tasks tasks;
		int actions = 0;
		tasks.Push([&] { ++actions; });
		auto delayed = tasks.Pop();
		tasks.Push([&] { ++actions; });
		tasks.Invalidate();
		delayed();
		Check(actions == 0 && tasks.Empty(), "a load cancels queued and already popped work");
		tasks.Push([&] { ++actions; });
		tasks.Pop()();
		Check(actions == 1, "work for the new game still runs");
	}

	void ReturnSave()
	{
		Machine m;
		m.Enter("1", 0);
		Check(m.Tick(true, 1).empty(), "stable files alone cannot start a memory");
		m.SaveBegins("Other");
		m.SaveEnds("Other");
		Check(m.Tick(true, 2).empty(), "another save does not count");
		m.SaveBegins(m.ReturnName());
		m.TicketWritten(true);
		Check(m.Tick(true, 3).empty(), "waits for post-save after writing the ticket");
		m.SaveEnds(m.ReturnName());
		Check(m.Tick(false, 4).empty(), "post-save alone is not enough");
		Check(Has(m.Tick(true, 5), Do::PlaceScene), "matching ticket, post-save and files permit travel");

		m = {};
		m.Enter("2", 0);
		m.SaveBegins(m.ReturnName());
		m.TicketWritten(false);
		m.SaveEnds(m.ReturnName());
		auto steps = m.Tick(true, 1);
		Check(m.Where() == Phase::Home && Has(steps, Do::Tell) && !Has(steps, Do::TidyUp) && !Has(steps, Do::Load),
			"a failed ticket write cancels the journey");

		m = {};
		m.Enter("3", 0);
		m.SaveBegins(m.ReturnName());
		m.SaveEnds(m.ReturnName());
		Check(!Has(m.Tick(true, Machine::SAVE_TIME), Do::Load) && m.Where() == Phase::Home, "missing serialization prevents travel");
	}

	Machine InMemory()
	{
		Machine m;
		m.Enter("1", 0);
		Saved(m);
		m.Tick(true, 1);
		m.Placed(true, 1);
		m.LoadBegins(SCENE, 2);
		m.LoadEnds(true, 10);
		return m;
	}

	void Whole()
	{
		Machine m;
		auto    steps = m.Enter("1", 0);
		Check(steps == Steps{ { Do::NoteLeft }, { Do::Save, "MemoryReturn1" } }, "notes the journey before it saves");
		Check(m.Enter("2", 0).empty() && m.Ticket() == "1", "a second memory has to wait");
		Check(m.Tick(false, 1).empty(), "waits for the save");
		Saved(m);
		steps = m.Tick(true, 2);
		Check(Has(steps, Do::PlaceScene) && !Has(steps, Do::Load) && Has(m.Placed(true, 2), Do::Load, SCENE), "loads only after placement");
		m.LoadBegins(SCENE, 3);
		Check(m.Tick(false, 60).empty(), "a slow load isn't given up");
		Check(m.LoadEnds(true, 61) == Steps{ { Do::BlockSaving } } && m.Where() == Phase::Inside, "no saving inside");
		steps = m.Finish(true, 100);
		Check(steps == Steps{ { Do::NoteDone }, { Do::Load, "MemoryReturn1" } }, "notes the outcome before it goes back");
		Check(m.Finish(true, 100).empty(), "ends only once");
		m.LoadBegins("MemoryReturn1", 101);
		steps = m.LoadEnds(true, 110);
		Check(Has(steps, Do::AllowSaving) && Has(steps, Do::RemoveScene) && m.Where() == Phase::Home, "back home");
		Check(!m.Enter("2", 120).empty(), "and ready for the next one");
	}

	void Troubles()
	{
		Machine m;
		m.Enter("1", 0);
		auto steps = m.Tick(false, Machine::SAVE_TIME);
		Check(Has(steps, Do::Tell) && !Has(steps, Do::Load) && m.Where() == Phase::Home, "without a save the player never leaves");

		m = {};
		m.Enter("1", 0);
		Saved(m);
		m.Tick(true, 1);
		m.Placed(true, 1);
		steps = m.Tick(false, 1 + Machine::START_TIME);
		Check(Has(steps, Do::Save, SCENE) && m.Awaited() == SCENE, "a save the game doesn't know gets registered");
		Check(m.Tick(true, 12).empty(), "registration also waits for its own post-save");
		Saved(m);
		steps = m.Tick(true, 15);
		Check(Has(steps, Do::PlaceScene) && !Has(steps, Do::Load) && Has(m.Placed(true, 15), Do::Load, SCENE), "and loaded then");
		steps = m.Tick(false, 15 + Machine::START_TIME);
		Check(Has(steps, Do::Tell) && m.Where() == Phase::Home, "but only once");

		m = {};
		m.Enter("1", 0);
		Saved(m);
		m.Tick(true, 1);
		m.Placed(true, 1);
		m.LoadBegins(SCENE, 2);
		steps = m.LoadEnds(false, 5);
		Check(Has(steps, Do::Load, "MemoryReturn1") && !Has(steps, Do::NoteDone), "a broken memory leads back");

		m = InMemory();
		m.Finish(true, 20);
		steps = m.Tick(false, 20 + Machine::START_TIME);
		Check(Has(steps, Do::Load, "MemoryReturn1"), "tries the way back again");
		steps = m.Tick(false, 21 + 2 * Machine::START_TIME);
		Check(Has(steps, Do::Tell, "Load the save MemoryReturn1 to get back to your game.") &&
				  !Has(steps, Do::AllowSaving) && m.Where() == Phase::Recovery, "then asks for a manual return without enabling saves");
		Check(m.Enter("2", 50).empty() && m.Tick(false, 200).empty(), "recovery waits for the player");
		m.LoadBegins("Save12", 201);
		steps = m.LoadEnds(false, 202);
		Check(!Has(steps, Do::AllowSaving) && m.Where() == Phase::Recovery, "a failed manual load cannot unblock saving");
		m.LoadBegins("MemoryReturn1", 203);
		Check(Has(m.LoadEnds(true, 204), Do::AllowSaving) && m.Where() == Phase::Home, "manual return succeeds");

		m = InMemory();
		m.Finish(false, 20);
		m.LoadBegins("MemoryReturn1", 21);
		m.LoadEnds(false, 22);
		m.LoadBegins("MemoryReturn1", 23);
		steps = m.LoadEnds(false, 24);
		Check(m.Where() == Phase::Recovery && Has(steps, Do::Tell) && !Has(steps, Do::AllowSaving), "both return loads failed");
		Check(Has(m.NewGame(), Do::AllowSaving), "new game ends recovery");

		m = InMemory();
		m.Finish(true, 20);
		m.LoadBegins("MemoryReturn1", 21);
		steps = m.Tick(false, 21 + Machine::LOAD_TIME);
		Check(m.Where() == Phase::Recovery && Has(steps, Do::Tell) && !Has(steps, Do::Load) && !Has(steps, Do::AllowSaving),
			"no second command on top of a long load");
		Check(Has(m.LoadEnds(true, 205), Do::AllowSaving), "a late successful return still counts");

		m = InMemory();
		m.LoadBegins(SCENE, 21);
		steps = m.Tick(false, 21 + Machine::LOAD_TIME);
		Check(!Has(steps, Do::AllowSaving) && Has(steps, Do::BlockSaving), "scene reload timed out");
		steps = m.LoadEnds(true, 205);
		Check(Has(steps, Do::BlockSaving) && m.Where() == Phase::Recovery, "a late scene is still a scene");

		m = InMemory();
		steps = m.BlockFailed(20);
		Check(m.Where() == Phase::Returning && Has(steps, Do::Load, "MemoryReturn1") && !Has(steps, Do::NoteDone),
			"cannot play a scene without blocking saving");
	}

	void OtherWaysOut()
	{
		auto m = InMemory();
		m.LoadBegins("MemoryReturn1", 20);
		auto steps = m.LoadEnds(true, 25);
		Check(Has(steps, Do::AllowSaving) && m.Where() == Phase::Home, "death leads home");

		m = InMemory();
		steps = m.LoadBegins("Save12", 20);
		Check(steps.empty(), "wait for the load before cleanup");
		steps = m.LoadEnds(true, 25);
		Check(Has(steps, Do::AllowSaving) && Has(steps, Do::RemoveScene), "cleanup survives the revert");
		m.LoadBegins("Save13", 30);
		Check(m.LoadEnds(true, 35).empty(), "later loads are none of our business");

		m = InMemory();
		m.LoadBegins(SCENE, 20);
		Check(m.LoadEnds(true, 25) == Steps{ { Do::BlockSaving } } && m.Where() == Phase::Inside, "the scene starts over");

		m = InMemory();
		Check(m.Finish(false, 20) == Steps{ { Do::Load, "MemoryReturn1" } }, "leaving early isn't noted as done");

		m = InMemory();
		Check(Has(m.NewGame(), Do::AllowSaving) && m.Where() == Phase::Home, "a new game ends it");

		m = {};
		m.Enter("1", 0);
		m.LoadBegins("Save12", 1);
		m.LoadEnds(true, 5);
		Check(m.Tick(true, 6).empty() && m.Where() == Phase::Home, "loading another game while saving calls it off");

		m.Enter("2", 7);
		m.LoadBegins("Save12", 8);
		Check(!Has(m.LoadEnds(false, 9), Do::BlockSaving) && m.Where() == Phase::Home, "failed load before departure needs no recovery");
	}

	template <class T>
	void Put(std::ostream& a_out, T a_value)
	{
		a_out.write(reinterpret_cast<const char*>(&a_value), sizeof(T));
	}

	void PutText(std::ostream& a_out, std::string_view a_text)
	{
		Put(a_out, static_cast<std::uint16_t>(a_text.size()));
		a_out << a_text;
	}

	std::string Save(std::uint8_t a_version)
	{
		std::ostringstream out;
		out << "FO4_SAVEGAME";
		Put<std::uint32_t>(out, 20);
		out << "twelve bytes";
		Put<std::uint32_t>(out, 2);
		Put<std::uint32_t>(out, 3);
		out << std::string(24, 'x');
		Put(out, a_version);
		PutText(out, "1.10.163.0");
		Put<std::uint32_t>(out, 99);
		Put<std::uint8_t>(out, 2);
		PutText(out, "Fallout4.esm");
		PutText(out, "Guns.esp");
		Put<std::uint16_t>(out, 1);
		PutText(out, "Small.esl");
		return out.str();
	}

	void Files()
	{
		const auto read = [](const std::string& a_file) {
			std::istringstream in(a_file);
			return SaveFile::Plugins(in);
		};
		const auto names = read(Save(68));
		Check(names && *names == std::vector<std::string>{ "Fallout4.esm", "Guns.esp", "Small.esl" }, "reads the plugins of a save");
		Check(read(Save(67))->size() == 2, "an old save has no light plugins");
		Check(!read(Save(68).substr(0, 80)), "a save that was cut off");
		Check(!read("something else entirely"), "no save at all");

		const auto folder = std::filesystem::temp_directory_path() / "IronManMemoriesTests";
		std::filesystem::create_directories(folder);
		const auto save = folder / "Return.fos", companion = folder / "Return.f4se";
		SaveFile::Poll poll;
		std::ofstream(save, std::ios::binary) << Save(68) << "body";
		Check(!poll.Complete(save, companion), "missing companion");
		std::ofstream(companion) << "";
		Check(!poll.Complete(save, companion) && !poll.Complete(save, companion), "empty companion on two polls");
		std::ofstream(companion) << "a";
		Check(!poll.Complete(save, companion), "first poll");
		std::ofstream(companion) << "ab";
		Check(!poll.Complete(save, companion) && poll.Complete(save, companion), "both sizes have to settle");
		std::ofstream(save, std::ios::binary) << Save(68);
		Check(!poll.Complete(save, companion) && !poll.Complete(save, companion), "plugin list without save data");
		std::ofstream(save) << "bad";
		Check(!poll.Complete(save, companion) && !poll.Complete(save, companion), "stable unreadable save");

		const auto file = Notes::File(folder, "0123456789ABCDEF");
		Check(file == folder / "0123456789ABCDEF.txt", "generated ticket");
		for (const auto bad : { "", "../other", "0123456789ABCDE", "0123456789ABCDEF0", "0123456789ABCDEG", "0123456789abcdef", "0123456789A/BCDE" }) {
			Check(Notes::File(folder, bad).empty(), "invalid ticket cannot select a file");
		}
		Check(Notes::File(folder, std::string(16, '\0')).empty(), "embedded zeros are not digits");
		Check(Notes::Write(file, { "Castle", true, false }), "writes a note");
		const auto note = Notes::Read(file);
		Check(note && note->memory == "Castle" && note->done && !note->collected, "and reads it");
		Check(Notes::Write(file, { "Castle", true, true }) && Notes::Read(file)->collected, "and changes it");
		std::filesystem::remove_all(file.parent_path());
		Check(!Notes::Read(file), "no note");
	}

	void Placement()
	{
		for (const auto registration : { false, true }) {
			Machine m;
			m.Enter("1", 0);
			Saved(m);
			auto steps = m.Tick(true, 1);
			if (registration) {
				m.Placed(true, 1);
				m.Tick(false, 12);
				Saved(m);
				steps = m.Tick(true, 13);
			}
			Check(!Has(steps, Do::Load), "no queued load before copying");
			steps = m.Placed(false, 14);
			Check(m.Where() == Phase::Home && Has(steps, Do::RemoveScene) && Has(steps, Do::Tell) &&
					  !Has(steps, Do::Load) && m.Tick(false, 30).empty(), "failed copy cancels even after registration");
		}

		namespace fs = std::filesystem;
		const auto folder = fs::temp_directory_path() / "IronManMemoriesPlacement";
		fs::create_directories(folder);
		const auto from = folder / "castle.fos", to = folder / "MemoryScene.fos";
		const auto companion = folder / "castle.f4se", old = folder / "MemoryScene.f4se";
		const auto place = [&] { return SaveFile::PlaceScene(from, to); };
		std::ofstream(to) << "registration";
		std::ofstream(old) << "old";
		Check(!place(), "missing main file cancels placement");
		std::ofstream(from) << "scene";
		Check(place() && !fs::exists(old) && fs::file_size(to) == 5, "a lone scene removes an old companion");
		std::ofstream(companion) << "new";
		Check(place() && fs::file_size(old) == 3, "both halves copied");
		fs::remove(companion);
		fs::create_directory(companion);
		Check(!place() && !fs::exists(folder / "MemoryScene.fos.new") && !fs::exists(folder / "MemoryScene.f4se.new"),
			"failed companion copy cleans staged files");
		fs::remove(companion);
		std::ofstream(companion) << "new";
		fs::remove(old);
		fs::create_directory(old);
		Check(!place(), "failed companion replacement cancels placement");
		fs::remove(companion);
		std::ofstream(old / "keep") << "keep";
		Check(!place(), "failed stale companion removal cancels placement");
		fs::remove_all(old);
		fs::remove(to);
		fs::create_directory(to);
		Check(!place(), "failed main replacement cancels placement");
		fs::remove_all(folder);
	}

	void Scenes()
	{
		using Scene::Acts;
		using SceneDo = Scene::Do;
		constexpr Scene::Stage eggs{ 1, 400 }, queen{ 2, 301 }, dead{ 2, 400 };
		const Scene::Rules     rules{ .done = dead, .doneDelay = 8, .help = { { eggs, queen, 20 } }, .edge = { 100, 100, 50, 10 } };
		const Scene::Seen      in{ 110, 110 }, out{ 200, 100 };

		Scene::Watcher w;
		Check(w.Tick(1, out).empty(), "nothing before the start");
		w.Start(rules);
		Check(w.Tick(100, in).empty(), "no help before the first stage");
		w.Reached(eggs);
		Check(w.Tick(19, in).empty(), "gives the quest its time");
		Check(w.Tick(1, in) == Acts{ { SceneDo::SetStage, queen } }, "then helps");
		Check(w.Tick(30, in).empty(), "once");
		w.Reached(dead);
		Check(w.Tick(7, in).empty(), "a moment to look at the end");
		w.Reached(dead);
		Check(w.Tick(1, in) == Acts{ { SceneDo::Finish } } && !w.Running(), "finished, and counted from the first time");
		Check(w.Tick(1, in).empty(), "and only once");

		w.Start(rules);
		w.Reached(eggs);
		w.Tick(5, in);
		w.Reached(queen);
		Check(w.Tick(30, in).empty(), "no help for a quest that got there by itself");

		Check(w.Tick(1, out) == Acts{ { SceneDo::Warn } }, "warns at the edge");
		Check(w.Tick(1, out).empty(), "not every second");
		Check(w.Tick(1, in).empty() && w.Tick(9, out) == Acts{ { SceneDo::Warn } }, "coming back starts it over");
		Check(w.Tick(1, out) == Acts{ { SceneDo::Leave } }, "staying out ends the memory");

		w.Start(rules);
		Check(w.Tick(60, { 900, 900, true }).empty(), "no edge indoors");
		Check(w.Tick(1, { 110, 110, false, true }).empty(), "a moment to die");
		Check(w.Tick(1, { 110, 110, false, true }) == Acts{ { SceneDo::Leave } }, "death leaves the memory");
		w.Start(rules);
		w.Reached(dead);
		Check(w.Tick(1, { 110, 110, false, true }) == Acts{ { SceneDo::Finish } }, "but not after the last blow");

		w.Start({ .help = { { std::nullopt, eggs, 5 } } });
		Check(w.Tick(4, out).empty() && w.Tick(1, out) == Acts{ { SceneDo::SetStage, eggs } }, "a stage after the arrival, and no edge");
	}

	void Texts()
	{
		const auto form = [](std::string_view a_plugin, std::uint32_t a_number) { return a_plugin == "Fallout4.esm" ? a_number : 0; };
		const auto stage = Scene::ReadStage(" Fallout4.esm | 03A457|400 ", form);
		Check(stage && *stage == Scene::Stage{ 0x3A457, 400 }, "reads a stage");
		Check(!Scene::ReadStage("Fallout4.esm|03A457", form) && !Scene::ReadStage("Other.esm|03A457|400", form) &&
				  !Scene::ReadStage("Fallout4.esm|03A457|4x", form) && !Scene::ReadStage("", form),
			"but no half ones");
		const auto help = Scene::ReadHelp("Fallout4.esm|0AE9A7|400, Fallout4.esm|03A457|301, 20", form);
		Check(help && help->after && help->after->quest == 0xAE9A7 && help->set.stage == 301 && help->seconds == 20, "reads a help");
		const auto start = Scene::ReadHelp(", Fallout4.esm|03A457|170, 5", form);
		Check(start && !start->after && start->set.stage == 170, "one after the arrival");
		Check(!Scene::ReadHelp("nonsense, Fallout4.esm|03A457|170, 5", form), "and refuses a typing error");
	}
}

int main()
{
	DelayedWork();
	ReturnSave();
	Whole();
	Troubles();
	OtherWaysOut();
	Files();
	Placement();
	Scenes();
	Texts();
	return failures;
}
