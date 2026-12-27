// Music only from radios in the world, not from the Pip-Boy, and also without the main quest.

#include "Fixes.h"
#include "Patch.h"

#include <GameThread.h>

namespace
{
	struct Station
	{
		const char*                name;
		float                      frequency;
		std::atomic<std::uint32_t> transmitter;     // form ID of the placed transmitter
		std::atomic<bool>          kept{ false };   // from the Pip-Boy, for the log
		std::atomic<bool>          heard{ false };  // by a radio in the world, for the log
	};

	// Fallout4.esm always loads first, so its IDs are known. Nuka-World's place is looked up once the plugins are loaded.
	std::array<Station, 4> stations{ {
		{ "Diamond City Radio", 98.0f, 0x01FA5B },
		{ "Classical Radio", 91.0f, 0x031C19 },
		{ "Radio Freedom", 105.0f, 0x09FF44 },
		{ "Nuka-World Radio", 106.5f, 0 },
	} };

	bool installed{ false };     // the filter for the Pip-Boy
	bool broadcasting{ false };  // stations start without the main quest

	Station* Find(const RE::TESObjectREFR* a_transmitter)
	{
		if (a_transmitter) {
			for (auto& station : stations) {
				if (station.transmitter == a_transmitter->formID) {
					return &station;
				}
			}
		}
		return nullptr;
	}

	// The game works out how well a receiver hears a transmitter. Returns whether it should go on. The radio lock is held and
	// more than one thread can come here, so this only reads and never calls the radio's functions.
	bool HasSignal(const void* a_receiver, const RE::TESObjectREFR* a_transmitter, const RE::TESObjectREFR* a_source)
	{
		if (!a_transmitter) {
			return false;  // as the game's own test
		}
		auto station = Find(a_transmitter);
		if (!station) {
			station = Find(a_source);  // a repeater of the station
		}
		if (!station) {
			return true;
		}
		static const REL::Relocation<const void**> player{ REL::ID(291781) };
		const bool                                 pipboy = a_receiver == *player;
		if (!(pipboy ? station->kept : station->heard).exchange(true)) {
			REX::INFO("{} {}", station->name, pipboy ? "is kept from the Pip-Boy" : "reaches a radio in the world");
		}
		return !pipboy;
	}

	// The quests that broadcast Diamond City Radio and Classical Radio.
	struct Broadcast
	{
		std::string_view editorID;
		RE::TESQuest*    quest;
	};

	std::array<Broadcast, 2> broadcasts{ {
		{ "RadioDiamondCity"sv, nullptr },
		{ "RadioInstituteQuest"sv, nullptr },
	} };

	void StartBroadcasts()
	{
		for (const auto& [editorID, quest] : broadcasts) {
			constexpr auto RUNS = std::to_underlying(RE::QuestFlag::kEnabled);
			if (quest && !(quest->data.flags & RUNS) && !quest->alreadyRun) {
				REX::INFO("starting {}, which has never run in this game", editorID);
				RE::Console::ExecuteCommand(std::format("startquest {}", editorID).c_str());
			}
		}
	}

	// A new game comes through a loading screen. The one of a saved game can close before the quests are as they were saved,
	// so that has a function of its own below.
	class LoadedSink : public RE::BSTEventSink<RE::MenuOpenCloseEvent>
	{
		RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent& a_event, RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override
		{
			const auto player = RE::PlayerCharacter::GetSingleton();
			if (a_event.menuName == "LoadingMenu"sv && !a_event.opening && player && player->parentCell) {
				StartBroadcasts();
			}
			return RE::BSEventNotifyControl::kContinue;
		}
	};
}

bool Fixes::PipboyMusic()
{
	// r13 is the receiver, rbx the transmitter. The jump after the replaced instructions goes to "no signal" on zero. The game
	// has just made a call, so no volatile register is in use.
	Patch::Code code;
	code << Patch::Bytes{ 0x48, 0x8B, 0x75, 0xA7 }                                       // mov rsi, [rbp-59h]
		 << Patch::Bytes{ 0x48, 0x83, 0xEC, 0x28 }                                       // sub rsp, 28h
		 << Patch::Bytes{ 0x49, 0x8B, 0xCD }                                             // mov rcx, r13
		 << Patch::Bytes{ 0x48, 0x8B, 0xD3 }                                             // mov rdx, rbx
		 << Patch::Bytes{ 0x4C, 0x8B, 0xC6 }                                             // mov r8, rsi
		 << Patch::Bytes{ 0x48, 0xB8 } << reinterpret_cast<std::uintptr_t>(&HasSignal)   // mov rax, HasSignal
		 << Patch::Bytes{ 0xFF, 0xD0 }                                                   // call rax
		 << Patch::Bytes{ 0x48, 0x83, 0xC4, 0x28 }                                       // add rsp, 28h
		 << Patch::Bytes{ 0x84, 0xC0, 0xC3 };                                            // test al, al; ret

	const auto place = REL::ID(879021).address() + 0x164;
	installed = Patch::Matches(place + 7, { 0x0F, 0x84, 0x64, 0x02, 0x00, 0x00 }) &&     // je "no signal"
	            code.CallFrom(place, { 0x48, 0x8B, 0x75, 0xA7, 0x48, 0x85, 0xDB });      // mov rsi, [rbp-59h]; test rbx, rbx
	return installed;
}

bool Fixes::PipboyMusicStations()
{
	const auto data = RE::TESDataHandler::GetSingleton();
	const auto nukaWorld = data ? data->LookupFormID(0x01D0B0, "DLCNukaWorld.esm") : 0;
	stations[3].transmitter = nukaWorld;
	return installed && nukaWorld != 0;
}

// A game saved while tuned to one of the stations would keep a silent radio on, with no entry to switch it off.
void Fixes::LeavePipboyMusic()
{
	if (!installed) {
		return;
	}
	const auto tuned = RE::RadioManager::QCurrentPlayerFreq();
	for (const auto& station : stations) {
		if (std::abs(tuned - station.frequency) < 0.01f) {
			static const REL::Relocation<void (*)(float, bool)> tune{ REL::ID(1025605) };
			RE::RadioManager::EnablePlayerRadio(false, false);
			tune(0.0f, false);
			REX::INFO("the saved game was tuned to {}: radio switched off", station.name);
			return;
		}
	}
}

// Only Out of Time, a main quest, starts these two, so without it the radios in the world would be silent.
bool Fixes::StationsOnAir()
{
	const auto data = RE::TESDataHandler::GetSingleton();
	const auto ui = RE::UI::GetSingleton();
	if (!data || !ui) {
		return false;
	}
	for (const auto quest : data->GetFormArray<RE::TESQuest>()) {
		for (auto& broadcast : broadcasts) {
			if (quest && broadcast.editorID == static_cast<std::string_view>(quest->formEditorID)) {
				broadcast.quest = quest;
			}
		}
	}
	if (!std::ranges::all_of(broadcasts, [](const auto& a_broadcast) { return a_broadcast.quest != nullptr; })) {
		return false;
	}
	static LoadedSink sink;
	ui->RegisterSink(&sink);
	broadcasting = true;
	return true;
}

// Seen in the game: a quest started right at this moment doesn't run in the end. So it looks again for half a minute, and
// starts only what still doesn't run.
void Fixes::KeepStationsOnAir()
{
	if (!broadcasting) {
		return;
	}
	std::thread([] {
		for (int look = 0; look < 10; ++look) {
			std::this_thread::sleep_for(3s);
			GameThread::AddTask("stations after a load", StartBroadcasts);
		}
	}).detach();
}
