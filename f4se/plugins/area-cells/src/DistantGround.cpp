#include "DistantGround.h"
#include "Hook.h"

// 1.10.163 addresses

namespace
{
	const std::atomic<const Cells::Area*>* active{ nullptr };

	std::atomic_uint32_t drawn{ 0 };
	std::atomic_uint32_t unknown{ 0 };
	std::atomic_uint64_t last{ 0 };  // piece drawn last: size, x, y, 16 bits each

	// Tells the shader where to lower the ground, for the next draw. The game does this once for all distant ground when
	// it sets up the shader. The same steps, with the same buffer, which holds nothing else.
	void SetRectangle(std::size_t a_constant, const Cells::Box& a_box)
	{
		using Group_t = RE::BSGraphics::ConstantGroup* (*)(void*, RE::BSGraphics::VertexShader*, std::uint32_t);
		static REL::Relocation<Group_t>                          map{ REL::ID(1489778) };
		static REL::Relocation<void*>                            renderer{ REL::ID(1378294) };
		static REL::Relocation<RE::BSGraphics::VertexShader**>   shader{ REL::ID(430541) };
		static REL::Relocation<std::uint32_t*>                   threadIndex{ REL::ID(842564) };
		static REL::Relocation<std::byte**>                      mainContext{ REL::ID(33539) };

		if (!*shader) {
			return;
		}
		const auto offset = static_cast<std::uint8_t>((*shader)->constantTable[a_constant]);
		if (offset == 0xFF) {
			return;
		}
		const auto thread = reinterpret_cast<std::byte**>(__readgsqword(0x58))[*threadIndex];
		const auto device = *reinterpret_cast<REX::W32::ID3D11DeviceContext**>(thread + 0xB18);
		auto       context = *reinterpret_cast<std::byte**>(thread + 0xB20);
		if (!context) {
			context = *mainContext;
		}
		const auto eye = reinterpret_cast<const float*>(context + 0x1B70 + 0x6B0);  // positions are relative to it

		const auto group = map(reinterpret_cast<void*>(renderer.address()), *shader, 0);
		if (!group || !group->buffer || !group->data) {
			return;
		}
		constexpr float CELL{ 4096.0f };
		constexpr float RIM{ 15.0f };  // as the game does
		const auto      out = group->data + offset;
		const auto      middle = [](std::int32_t a_low, std::int32_t a_high) { return static_cast<float>(a_low + a_high) * 0.5f * CELL; };
		const auto      half = [](std::int32_t a_low, std::int32_t a_high) { return static_cast<float>(a_high - a_low) * 0.5f * CELL - RIM; };
		out[0] = middle(a_box.low.x, a_box.high.x) - eye[0];
		out[1] = middle(a_box.low.y, a_box.high.y) - eye[1];
		out[2] = half(a_box.low.x, a_box.high.x);  // below 0 for an empty one, so nothing is lowered
		out[3] = half(a_box.low.y, a_box.high.y);
		device->Unmap(group->buffer, 0);
	}

	void Lower(const RE::BSRenderPass* a_pass, std::size_t a_constant)
	{
		const auto area = active->load();
		if (!area || !a_pass->geometry) {
			return;
		}
		// A piece spans 0 to 4096 in its own space, is scaled by its size in cells and sits at its lowest corner.
		const auto& world = a_pass->geometry->world;
		const auto  size = static_cast<std::int32_t>(std::lround(world.scale));
		if (std::ranges::find(Cells::PIECES, size) == Cells::PIECES.end()) {
			++unknown;
			last = static_cast<std::uint64_t>(static_cast<std::uint16_t>(size)) << 32;
			return;
		}
		const Cells::Piece piece{ size, Cells::At(world.translate.x + 100.0f, world.translate.y + 100.0f) };
		const auto         found = area->lowered.find(piece);
		SetRectangle(a_constant, found == area->lowered.end() ? Cells::Box{} : found->second);
		++drawn;
		last = static_cast<std::uint64_t>(static_cast<std::uint16_t>(size)) << 32 |
		       static_cast<std::uint64_t>(static_cast<std::uint16_t>(piece.corner.x)) << 16 | static_cast<std::uint16_t>(piece.corner.y);
	}

	// The pass that draws colors
	struct Color
	{
		static constexpr std::size_t CONSTANT{ 6 };

		static bool IsGround(std::uint32_t a_technique) { return (a_technique & (1u << 9)) && !(a_technique & (1u << 29)); }

		static void SetupGeometry(RE::BSShader* a_shader, RE::BSRenderPass* a_pass)
		{
			setup(a_shader, a_pass);
			if (IsGround(a_pass->passEnum)) {
				Lower(a_pass, CONSTANT);
			}
		}
		static void* Record(RE::BSShader* a_shader, RE::BSRenderPass* a_pass)
		{
			return IsGround(a_pass->passEnum) ? nullptr : record(a_shader, a_pass);
		}
		static inline REL::Relocation<decltype(&SetupGeometry)> setup;
		static inline decltype(&Record)                         record{ nullptr };
	};

	// Depth and shadows
	struct Depth
	{
		static constexpr std::size_t CONSTANT{ 8 };

		static bool IsGround(std::uint32_t a_technique)
		{
			const auto kind = a_technique >> 8 & 0x3F;
			return kind == 0x09 || kind == 0x12;
		}

		static void SetupGeometry(RE::BSShader* a_shader, RE::BSRenderPass* a_pass)
		{
			setup(a_shader, a_pass);
			if (IsGround(a_pass->passEnum)) {
				Lower(a_pass, CONSTANT);
			}
		}
		static void* Record(RE::BSShader* a_shader, RE::BSRenderPass* a_pass)
		{
			return IsGround(a_pass->passEnum) ? nullptr : record(a_shader, a_pass);
		}
		static inline REL::Relocation<decltype(&SetupGeometry)> setup;
		static inline decltype(&Record)                         record{ nullptr };
	};
}

namespace DistantGround
{
	bool Install(const std::atomic<const Cells::Area*>& a_active)
	{
		active = &a_active;

		// The game records the draws of many objects once and replays them without setting up each. It does without that
		// for some, and with nullptr here also for distant ground.
		const auto hook = [](const char* a_name, REL::ID a_id, auto* a_detour, auto** a_original) {
			const auto error = Hook::Install(reinterpret_cast<void*>(a_id.address()), reinterpret_cast<void*>(a_detour), reinterpret_cast<void**>(a_original));
			if (error) {
				REX::ERROR("could not hook {}: {}", a_name, error);
			}
			return !error;
		};
		if (!hook("recording colors", REL::ID(1285447), Color::Record, &Color::record) ||
			!hook("recording depth", REL::ID(768994), Depth::Record, &Depth::record)) {
			return false;
		}
		REL::Relocation<std::uintptr_t> color{ REL::ID(1091304) };  // BSDFPrePassShader
		REL::Relocation<std::uintptr_t> depth{ REL::ID(343833) };   // BSUtilityShader
		Color::setup = color.write_vfunc(0x7, Color::SetupGeometry);
		Depth::setup = depth.write_vfunc(0x7, Depth::SetupGeometry);
		return true;
	}

	std::string Status()
	{
		const auto piece = last.load();
		return std::format("distant ground: {} pieces drawn, {} of unknown size, last {} at {},{}", drawn.load(), unknown.load(),
			static_cast<std::int16_t>(piece >> 32), static_cast<std::int16_t>(piece >> 16), static_cast<std::int16_t>(piece));
	}
}
