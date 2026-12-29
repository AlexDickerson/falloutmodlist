#include "WaterLights.h"

// 1.10.163 addresses. UNVERIFIED in the game: the site in BSWaterShader::SetupGeometry (read from the exe).

namespace
{
	std::atomic_bool     on{ true };
	std::atomic_uint32_t untold{ 0 };    // draws without lights where the shader wants their number
	std::atomic_uint32_t leftover{ 0 };  // of those, how many had something other than 0 there
	std::atomic<float>   largest{ 0.0f };
	std::atomic_uint32_t dark{ 0 };      // lights that the game skips

	constexpr std::size_t NUMBER{ 0x67 };    // where the pixel shader keeps the offsets of these constants
	constexpr std::size_t POSITIONS{ 0x68 };
	constexpr std::size_t COLORS{ 0x69 };

	void Prepare(const RE::BSGraphics::ConstantGroup* a_group, const std::uint8_t* a_shader, std::uint32_t a_lights, const std::byte* a_pass)
	{
		if (!a_group || !a_group->data || a_shader[NUMBER] == 0xFF) {
			return;
		}
		const auto data = reinterpret_cast<float*>(a_group->data);
		if (a_lights == 0) {
			++untold;
			const auto before = data[a_shader[NUMBER]];
			if (before != 0.0f) {
				++leftover;
				if (!(std::abs(before) <= largest.load())) {
					largest = std::abs(before);
				}
			}
			if (on) {
				data[a_shader[NUMBER]] = 0.0f;
			}
			return;
		}
		const auto lights = *reinterpret_cast<std::byte* const* const*>(a_pass + 0x30);
		for (std::uint32_t i = 0; i < a_lights; ++i) {
			const auto light = lights[i + 1];  // the first is the sun
			if (*reinterpret_cast<const bool*>(light + 0x176) && *reinterpret_cast<void* const*>(light + 0xB8)) {
				continue;  // the game fills this one in
			}
			++dark;
			if (on && a_shader[POSITIONS] != 0xFF && a_shader[COLORS] != 0xFF) {
				const auto position = data + a_shader[POSITIONS] + 4 * i;
				const auto color = data + a_shader[COLORS] + 4 * i;
				position[0] = position[1] = 0.0f;
				position[2] = -1.0e6f;
				position[3] = 1.0f;  // radius
				color[0] = color[1] = color[2] = color[3] = 0.0f;
			}
		}
	}
}

namespace WaterLights
{
	bool Install()
	{
		// In BSWaterShader::SetupGeometry, once the number of lights is known: test r8d, r8d / je <behind the lights>
		constexpr std::array<std::uint8_t, 9> EXPECTED{ 0x45, 0x85, 0xC0, 0x0F, 0x84, 0xA6, 0x01, 0x00, 0x00 };
		const auto                            site = REL::ID(661061).address() + 0x2DF;
		if (std::memcmp(reinterpret_cast<const void*>(site), EXPECTED.data(), EXPECTED.size()) != 0) {
			REX::ERROR("not the expected code for the lights on water");
			return false;
		}

		// r8, r9 and rdx are still needed; the other volatile registers are not. The pass is at [rsp+108h].
		constexpr std::array<std::uint8_t, 0x3F> START{
			0x48, 0x83, 0xEC, 0x40,                          // 00 sub rsp, 40h
			0x4C, 0x89, 0x44, 0x24, 0x20,                    // 04 mov [rsp+20h], r8
			0x48, 0x89, 0x54, 0x24, 0x28,                    // 09 mov [rsp+28h], rdx
			0x4C, 0x89, 0x4C, 0x24, 0x30,                    // 0E mov [rsp+30h], r9
			0x4C, 0x89, 0xE1,                                // 13 mov rcx, r12
			0x4C, 0x8B, 0x8C, 0x24, 0x48, 0x01, 0x00, 0x00,  // 16 mov r9, [rsp+148h]
			0xFF, 0x15, 0x1B, 0x00, 0x00, 0x00,              // 1E call [3Fh]
			0x4C, 0x8B, 0x44, 0x24, 0x20,                    // 24 mov r8, [rsp+20h]
			0x48, 0x8B, 0x54, 0x24, 0x28,                    // 29 mov rdx, [rsp+28h]
			0x4C, 0x8B, 0x4C, 0x24, 0x30,                    // 2E mov r9, [rsp+30h]
			0x48, 0x83, 0xC4, 0x40,                          // 33 add rsp, 40h
			0x45, 0x85, 0xC0,                                // 37 test r8d, r8d
			0x74, 0x00,                                      // 3A je behind the lights (distance set below)
			0xEB, 0x00,                                      // 3C jmp to the lights (the same)
			0x90,                                            // 3E
		};
		// 3F: address of the function, then a jump to the lights and one behind them
		std::vector<std::uint8_t> stub(START.begin(), START.end());
		const auto                address = [&](std::uintptr_t a_value) {
            const auto bytes = std::bit_cast<std::array<std::uint8_t, 8>>(a_value);
            stub.insert(stub.end(), bytes.begin(), bytes.end());
		};
		const auto jump = [&](std::uintptr_t a_target) {
			stub.insert(stub.end(), { 0xFF, 0x25, 0x00, 0x00, 0x00, 0x00 });
			address(a_target);
		};
		address(reinterpret_cast<std::uintptr_t>(&Prepare));
		const auto lights = stub.size();
		jump(site + EXPECTED.size());
		const auto behind = stub.size();
		jump(site + EXPECTED.size() + 0x1A6);
		stub[0x3B] = static_cast<std::uint8_t>(behind - 0x3C);
		stub[0x3D] = static_cast<std::uint8_t>(lights - 0x3E);

		auto&      trampoline = REL::GetTrampoline();
		const auto memory = trampoline.allocate(stub.size());
		std::memcpy(memory, stub.data(), stub.size());
		trampoline.write_jmp<5>(site, reinterpret_cast<std::uintptr_t>(memory));
		return true;
	}

	void Turn(bool a_on)
	{
		on = a_on;
	}

	std::string Status()
	{
		return std::format("lights on water: {}, draws without lights {}, with leftovers there {} (largest {:g}), lights skipped {}", on ? "fixed" : "as the game does",
			untold.load(), leftover.load(), largest.load(), dark.load());
	}
}
