#include "Fixes.h"
#include "Patch.h"
#include "Settings.h"

#include <mutex>

// The game takes the blur away and gives movement back in the destructor of a workbench's menu, which runs when nothing
// refers to the menu anymore. If one reference is never given back, the menu closes but stays in memory: the player is stuck, and
// the menu's lock on the Pip-Boy gets into every save. A menu that is still there a while after it closed is cleaned up here.

namespace
{
	using Destroy_t = void*(RE::IMenu*, std::uint32_t);

	struct Bench
	{
		const char* menu;
		REL::ID     vtable;
	};

	const std::array BENCHES{
		Bench{ "ExamineMenu", RE::VTABLE::ExamineMenu[0] },
		Bench{ "CookingMenu", RE::VTABLE::CookingMenu[0] },
		Bench{ "PowerArmorModMenu", RE::VTABLE::PowerArmorModMenu[0] },
		Bench{ "RobotModMenu", RE::VTABLE::RobotModMenu[0] },
	};

	// Usually the menu is destroyed within a few hundredths of a second.
	constexpr auto PATIENCE = 1500ms;

	struct Closed
	{
		RE::IMenu*                            menu;
		const char*                           name;
		std::chrono::steady_clock::time_point at;
	};

	std::mutex                             lock;
	std::array<RE::IMenu*, BENCHES.size()> open{};  // from its opening on, until it closes or is destroyed
	std::vector<Closed>                    closed;  // and not destroyed yet
	std::array<Destroy_t*, BENCHES.size()> original{};
	std::atomic<bool>                      waiting{ false };  // whether anything is in closed
	std::atomic<std::uint32_t>             mainThread{ 0 };
	int                                    leak{ 0 };  // for the check of this fix. 1 keeps a reference on purpose, 2 also leaves the player stuck

	template <std::size_t N>
	void* Destroy(RE::IMenu* a_menu, std::uint32_t a_flags)
	{
		{
			const std::scoped_lock l{ lock };
			std::ranges::replace(open, a_menu, nullptr);
			std::erase_if(closed, [&](const Closed& a_closed) { return a_closed.menu == a_menu; });
		}
		static std::atomic<bool> said{ false };
		if ((a_flags & 1) != 0 && !said.exchange(true)) {
			REX::INFO("the game destroyed {} on thread {}, and its main loop is thread {}", BENCHES[N].menu, REX::W32::GetCurrentThreadId(), mainThread.load());
		}
		return original[N](a_menu, a_flags);
	}

	template <std::size_t N>
	void HookDestructor()
	{
		// The game can call the hook as soon as it is written, so the original has to be known before.
		REL::Relocation<std::uintptr_t> vtable{ BENCHES[N].vtable };
		original[N] = *reinterpret_cast<Destroy_t**>(vtable.address());
		vtable.write_vfunc(0x0, Destroy<N>);
	}

	bool AnyOpen(RE::UI& a_ui)
	{
		return std::ranges::any_of(BENCHES, [&](const Bench& a_bench) { return a_ui.GetMenuOpen(a_bench.menu); });
	}

	// Takes the place of a menu that was cleaned up, in case something still calls it.
	class Husk : public Scaleform::GFx::FunctionHandler
	{
		void Call(const Params&) override {}
	};

	void CleanUp(const Closed& a_closed)
	{
		const auto menu = a_closed.menu;
		REX::WARN("{} {:X} closed but was never destroyed, {} references left, its movie {}. Cleaning it up on thread {}", a_closed.name,
			reinterpret_cast<std::uintptr_t>(menu), menu->GetRefCount(), menu->uiMovie ? menu->uiMovie->GetRefCount() : 0, REX::W32::GetCurrentThreadId());

		// Something may still hold the reference, so the memory is never freed: the count can't reach 0 anymore, and without flag 1
		// the destructor leaves the memory alone. That costs a few kilobytes each time.
		constexpr std::ptrdiff_t REF_COUNT = 0x8;
		const auto               count = reinterpret_cast<volatile std::int32_t*>(reinterpret_cast<std::byte*>(menu) + REF_COUNT);
		REX::TAtomicRef          references{ *count };
		references += 0x100000;

		const auto vtable = reinterpret_cast<Destroy_t***>(menu);
		(**vtable)(menu, 0);

		static Husk husk;
		*reinterpret_cast<void**>(menu) = *reinterpret_cast<void**>(&husk);
		REX::INFO("{} {:X} is cleaned up", a_closed.name, reinterpret_cast<std::uintptr_t>(menu));
	}

	void Check()
	{
		const auto ui = RE::UI::GetSingleton();
		if (!ui || leak == 2 || AnyOpen(*ui)) {
			return;  // cleaning up now would take that menu's locks away
		}
		std::vector<Closed> late;
		{
			const std::scoped_lock l{ lock };
			const auto             now = std::chrono::steady_clock::now();
			std::erase_if(closed, [&](const Closed& a_closed) {
				if (now - a_closed.at < PATIENCE) {
					return false;
				}
				late.push_back(a_closed);
				return true;
			});
			waiting = !closed.empty();
		}
		for (const auto& one : late) {
			if (ui->GetMenu(one.name).get() == one.menu) {
				REX::WARN("{} {:X} closed, but the game still lists it. Left alone", one.name, reinterpret_cast<std::uintptr_t>(one.menu));
			} else {
				CleanUp(one);
			}
		}
	}

	// Between two frames, on the thread that destroys these menus otherwise. F4SE's tasks run on others.
	struct MainLoop
	{
		static void Hook(void* a_main)
		{
			original(a_main);
			mainThread = REX::W32::GetCurrentThreadId();
			if (waiting) {
				Check();
			}
		}

		static inline void (*original)(void*){ nullptr };
	};

	class MenuSink : public RE::BSTEventSink<RE::MenuOpenCloseEvent>
	{
		RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent& a_event, RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override
		{
			const auto bench = std::ranges::find_if(BENCHES, [&](const Bench& a_bench) { return a_event.menuName == std::string_view{ a_bench.menu }; });
			const auto ui = RE::UI::GetSingleton();
			if (bench == BENCHES.end() || !ui) {
				return RE::BSEventNotifyControl::kContinue;
			}
			// The game may already have let go of the menu when it says that it closed, so it is noted when it opens.
			const auto index = static_cast<std::size_t>(bench - BENCHES.begin());
			if (const auto menu = ui->GetMenu(bench->menu)) {
				if (leak != 0 && !a_event.opening) {
					menu->AddRef();
				}
				const std::scoped_lock l{ lock };
				open[index] = menu.get();
			}
			if (!a_event.opening) {
				const std::scoped_lock l{ lock };
				if (const auto menu = std::exchange(open[index], nullptr)) {
					closed.push_back({ menu, bench->menu, std::chrono::steady_clock::now() });
					waiting = true;
				}
			}
			return RE::BSEventNotifyControl::kContinue;
		}
	};
}

bool Fixes::LeftoverBench()
{
	const auto ui = RE::UI::GetSingleton();
	constexpr std::ptrdiff_t MESSAGE_LOOP = 0x1E;  // in Main::Run, the call of Main::Run_WindowsMessageLoop
	if (!ui || !Patch::Call(RE::ID::Main::Run.address() + MESSAGE_LOOP, MainLoop::Hook, MainLoop::original)) {
		return false;
	}
	leak = Settings::Read("Debug", "iLeakBench", 0);
	if (leak != 0) {
		REX::WARN("iLeakBench={}: every workbench's menu loses a reference on purpose", leak);
	}
	[]<std::size_t... N>(std::index_sequence<N...>) { (HookDestructor<N>(), ...); }(std::make_index_sequence<BENCHES.size()>{});
	static MenuSink sink;
	ui->RegisterSink<RE::MenuOpenCloseEvent>(&sink);
	return true;
}

// Saves made while the player was stuck hold the menu's lock on the Pip-Boy, and loading one brings it back.
void Fixes::FreeSavedBenchLock()
{
	const auto ui = RE::UI::GetSingleton();
	const auto input = RE::BSInputEnableManager::GetSingleton();
	if (!ui || !input || AnyOpen(*ui) || Settings::Read("Fixes", "bLeftoverBench", 1) == 0) {
		return;
	}
	const auto count = std::min(input->debugNames.size(), input->layers.size());
	for (std::uint32_t i = 0; i < count; ++i) {
		const std::string_view name{ input->debugNames[i].c_str() };
		if (name != "ExamineMenu Input Layer" && name != "Build-A-Bot Input Layer") {
			continue;
		}
		const auto user = input->layers[i].inputUserEvents.underlying();
		const auto other = input->layers[i].otherInputEvents.underlying();
		if (user == 0xFFFFFFFF && other == 0xFFFFFFFF) {
			continue;
		}
		REX::WARN("the save holds a workbench's lock on the controls, layer {} ({:08X}, {:08X}). Lifting it", i, user, other);
		input->EnableUserEvent(i, RE::UserEvents::USER_EVENT_FLAG::kAll, true, RE::UserEvents::SENDER_ID::kMenu);
		input->EnableOtherEvent(i, RE::OtherInputEvents::OTHER_EVENT_FLAG::kAll, true, RE::UserEvents::SENDER_ID::kMenu);
		REX::INFO("the layer is now {:08X}, {:08X}", input->layers[i].inputUserEvents.underlying(), input->layers[i].otherInputEvents.underlying());
	}
}
