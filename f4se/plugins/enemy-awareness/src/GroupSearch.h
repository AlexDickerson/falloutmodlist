#pragma once

#include <array>
#include <atomic>
#include <cstdint>
#include <cstring>
#include <span>

// How long a group looks for a player that nobody in it properly saw. 0x1031060 reads that time from
// fCombatStealthPointRegenAlertDelayTime, one setting for all groups. Here the groups that know about the player get
// their own time, so that others, who only heard a noise, still give up when the game says.
namespace GroupSearch
{
	inline constexpr std::uint32_t MOST{ 16 };

	inline std::array<std::atomic<std::uintptr_t>, MOST> groups{};
	inline std::atomic<float>                            seconds{ 0.0f };
	inline bool                                          isInstalled{ false };

	// Published by player update or cleared on load. The game's threads may read it meanwhile, and then one group gets the wrong time for a moment at worst.
	inline void Set(std::span<const std::uintptr_t> a_groups, float a_seconds)
	{
		// Clear matches without briefly giving the previous groups a zero delay.
		if (!a_groups.empty()) {
			seconds = a_seconds;
		}
		for (std::size_t i = 0; i < MOST; ++i) {
			groups[i] = i < a_groups.size() ? a_groups[i] : 0;
		}
	}

	// movss xmm4, [setting], with the group in rsi
	inline bool Install()
	{
		constexpr std::uint64_t               FUNCTION{ 1193510 };  // UNVERIFIED in game. 1.10.163 RVA 0x1031060 saves rcx in rsi at +0x18.
		constexpr std::ptrdiff_t              OFFSET{ 0x2EB };  // UNVERIFIED in game. RIP + 0x26F233D reads the alert delay at RVA 0x3723690.
		constexpr std::size_t                 LENGTH{ 8 };
		constexpr std::array<std::uint8_t, LENGTH> READS{ 0xF3, 0x0F, 0x10, 0x25, 0x3D, 0x23, 0x6F, 0x02 };
		static_assert(sizeof(groups[0]) == 8 && sizeof(seconds) == 4);

		const auto address = REL::ID(FUNCTION).address() + OFFSET;
		if (std::memcmp(reinterpret_cast<const void*>(address), READS.data(), READS.size()) != 0) {
			REX::ERROR("the search time is not read where expected; another plugin may have changed it");
			return false;
		}
		std::int32_t distance = 0;
		std::memcpy(&distance, READS.data() + 4, sizeof(distance));

		std::array<std::uint8_t, 59> code{
			0x50, 0x51,                          // push rax; push rcx
			0x48, 0xB9, 0, 0, 0, 0, 0, 0, 0, 0,  // mov rcx, groups
			0xB8, MOST, 0, 0, 0,                 // mov eax, MOST
			0x48, 0x39, 0x31,                    // next: cmp [rcx], rsi
			0x74, 0x14,                          // je found
			0x48, 0x83, 0xC1, 0x08,              // add rcx, 8
			0xFF, 0xC8,                          // dec eax
			0x75, 0xF3,                          // jne next
			0x48, 0xB9, 0, 0, 0, 0, 0, 0, 0, 0,  // mov rcx, the setting
			0xEB, 0x0A,                          // jmp load
			0x48, 0xB9, 0, 0, 0, 0, 0, 0, 0, 0,  // found: mov rcx, seconds
			0xF3, 0x0F, 0x10, 0x21,              // load: movss xmm4, [rcx]
			0x59, 0x58, 0xC3                     // pop rcx; pop rax; ret
		};
		const auto Put = [&](std::size_t a_at, std::uintptr_t a_value) { std::memcpy(code.data() + a_at, &a_value, sizeof(a_value)); };
		Put(4, reinterpret_cast<std::uintptr_t>(groups.data()));
		Put(32, address + LENGTH + distance);
		Put(44, reinterpret_cast<std::uintptr_t>(&seconds));

		auto&      trampoline = REL::GetTrampoline();
		const auto stub = trampoline.allocate(code.size());
		std::memcpy(stub, code.data(), code.size());
		constexpr std::array<std::uint8_t, 3> REST{ 0x0F, 0x1F, 0x00 };  // nop
		REL::WriteSafe(address + 5, REST.data(), REST.size());
		trampoline.write_call<5>(address, reinterpret_cast<std::uintptr_t>(stub));
		isInstalled = true;
		return true;
	}
}
