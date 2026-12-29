#include "DistantWater.h"
#include "Hook.h"

// 1.10.163 addresses, read from the exe. UNVERIFIED in the game: how distant pieces look with these flags.

namespace
{
	enum Flags : std::uint32_t  // of BSWaterShaderProperty, +0x70
	{
		kDistant = 1 << 1,
		kDepth = 1 << 2,
		kRefractions = 1 << 7
	};

	std::atomic_bool     on{ true };
	std::atomic_uint32_t changed{ 0 };
	std::atomic_uint32_t others{ 0 };

	struct AddLODWater
	{
		static void Detour(void* a_system, RE::NiAVObject* a_shape, void* a_world, void* a_parent, RE::NiAVObject* a_piece, bool a_distant)
		{
			original(a_system, a_shape, a_world, a_parent, a_piece, a_distant);
			if (!a_shape) {
				return;
			}
			const auto property = *reinterpret_cast<std::byte**>(reinterpret_cast<std::byte*>(a_shape) + 0x138);
			if (!property) {
				return;
			}
			auto&      flags = *reinterpret_cast<std::uint32_t*>(property + 0x70);
			const auto size = a_piece ? std::lround(a_piece->world.scale) : 0;
			if (!on || !(flags & kDistant) || size != 4) {
				++others;
				return;
			}
			flags = (flags & ~kDistant) | kDepth | kRefractions;
			++changed;
		}
		static inline decltype(&Detour) original{ nullptr };
	};
}

namespace DistantWater
{
	bool Install()
	{
		const auto error = Hook::Install(reinterpret_cast<void*>(REL::ID(759998).address()), reinterpret_cast<void*>(&AddLODWater::Detour), reinterpret_cast<void**>(&AddLODWater::original));
		if (error) {
			REX::ERROR("could not hook distant water: {}", error);
		}
		return !error;
	}

	bool Toggle()
	{
		return on = !on;
	}

	std::string Status()
	{
		return std::format("distant water: {}, {} pieces drawn like near water, {} left alone, camera {}", on ? "on" : "off", changed.load(), others.load(),
			IsCameraUnderWater() ? "under water" : "dry");
	}

	bool IsCameraUnderWater()
	{
		static REL::Relocation<bool*> underWater{ REL::ID(664149) };
		return *underWater;
	}

	void SetCameraDry()
	{
		using Func_t = void (*)(void*, bool, float);
		static REL::Relocation<Func_t> set{ REL::ID(359081) };
		static REL::Relocation<void**> system{ REL::ID(1006049) };
		if (*system) {
			set(*system, false, std::numeric_limits<float>::max());
		}
	}
}
