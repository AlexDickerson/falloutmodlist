#include "Journey.h"
#include "Notes.h"
#include "SaveFile.h"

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

	Machine InMemory()
	{
		Machine m;
		m.Enter("1", 0);
		m.Tick(true, 1);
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
		steps = m.Tick(true, 2);
		Check(Has(steps, Do::PlaceScene) && Has(steps, Do::Load, SCENE), "loads the memory once the save is complete");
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
		m.Tick(true, 1);
		steps = m.Tick(false, 1 + Machine::START_TIME);
		Check(Has(steps, Do::Save, SCENE) && m.Awaited() == SCENE, "a save the game doesn't know gets registered");
		steps = m.Tick(true, 15);
		Check(Has(steps, Do::PlaceScene) && Has(steps, Do::Load, SCENE), "and loaded then");
		steps = m.Tick(false, 15 + Machine::START_TIME);
		Check(Has(steps, Do::Tell) && m.Where() == Phase::Home, "but only once");

		m = {};
		m.Enter("1", 0);
		m.Tick(true, 1);
		m.LoadBegins(SCENE, 2);
		steps = m.LoadEnds(false, 5);
		Check(Has(steps, Do::Load, "MemoryReturn1") && !Has(steps, Do::NoteDone), "a broken memory leads back");

		m = InMemory();
		m.Finish(true, 20);
		steps = m.Tick(false, 20 + Machine::START_TIME);
		Check(Has(steps, Do::Load, "MemoryReturn1"), "tries the way back again");
		steps = m.Tick(false, 21 + 2 * Machine::START_TIME);
		Check(Has(steps, Do::Tell) && Has(steps, Do::AllowSaving) && m.Where() == Phase::Home, "then says which save to load");
	}

	void OtherWaysOut()
	{
		auto m = InMemory();
		m.LoadBegins("MemoryReturn1", 20);
		auto steps = m.LoadEnds(true, 25);
		Check(Has(steps, Do::AllowSaving) && m.Where() == Phase::Home, "death leads home");

		m = InMemory();
		steps = m.LoadBegins("Save12", 20);
		Check(Has(steps, Do::RemoveScene) && m.Where() == Phase::Home, "the player loads another game");
		Check(m.LoadEnds(true, 25) == Steps{ { Do::AllowSaving } }, "and can save there");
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

		const auto file = std::filesystem::temp_directory_path() / "IronManMemoriesTests" / "1.txt";
		Check(Notes::Write(file, { "Castle", true, false }), "writes a note");
		const auto note = Notes::Read(file);
		Check(note && note->memory == "Castle" && note->done && !note->collected, "and reads it");
		Check(Notes::Write(file, { "Castle", true, true }) && Notes::Read(file)->collected, "and changes it");
		std::filesystem::remove_all(file.parent_path());
		Check(!Notes::Read(file), "no note");
	}
}

int main()
{
	Whole();
	Troubles();
	OtherWaysOut();
	Files();
	return failures;
}
