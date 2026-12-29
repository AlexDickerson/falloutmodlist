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
			auto& flags = *reinterpret_cast<std::uint32_t*>(property + 0x70);

			// Depending on the moment, the size in cells is only in one of these.
			std::array<float, 4> sizes{ a_shape->world.scale, a_shape->local.scale, a_piece ? a_piece->world.scale : 0.0f, a_piece ? a_piece->local.scale : 0.0f };
			const auto           size = std::lround(std::ranges::max(sizes));
			Tell(flags, sizes, a_shape, a_piece);
			if (!on || size != 4) {
				++others;
				return;
			}
			flags = (flags & ~kDistant) | kDepth | kRefractions;
			++changed;
		}

		// Once per kind of piece
		static void Tell(std::uint32_t a_flags, const std::array<float, 4>& a_sizes, const RE::NiAVObject* a_shape, const RE::NiAVObject* a_piece)
		{
			static std::mutex                      lock;
			static std::unordered_set<std::string> told;
			const auto                             kind = std::format("flags {:X}, scale of the shape {:g} (own {:g}), of the piece {:g} (own {:g})", a_flags, a_sizes[0], a_sizes[1], a_sizes[2], a_sizes[3]);
			const std::scoped_lock                 locked{ lock };
			if (told.size() < 40 && told.insert(kind).second) {
				const auto& at = a_shape->world.translate;
				REX::INFO("distant water piece: {}; shape {} at {:.0f},{:.0f}, piece {}", kind, a_shape->name.c_str(), at.x, at.y, a_piece ? a_piece->name.c_str() : "none");
			}
		}

		static inline decltype(&Detour) original{ nullptr };
	};

	std::atomic_bool     guard{ false };
	std::atomic_uint32_t refused{ 0 };
	std::atomic<float>   surface{ 0.0f };  // of the water the camera was last said to be in

	float CameraHeight()
	{
		const auto camera = RE::PlayerCamera::GetSingleton();
		return camera && camera->cameraRoot ? camera->cameraRoot->world.translate.z : std::numeric_limits<float>::lowest();
	}

	// The game's physics says that the camera is under water, or not any more.
	struct SetUnderWater
	{
		static void Detour(void* a_system, bool a_under, float a_surface)
		{
			if (a_under) {
				surface = a_surface;
				if (guard && CameraHeight() > a_surface + 64.0f) {
					++refused;
					a_under = false;
					a_surface = std::numeric_limits<float>::max();
				}
			}
			original(a_system, a_under, a_surface);
		}
		static inline decltype(&Detour) original{ nullptr };
	};
}

namespace DistantWater
{
	bool Install()
	{
		const auto hook = [](REL::ID a_id, auto* a_detour, auto** a_original) {
			const auto error = Hook::Install(reinterpret_cast<void*>(a_id.address()), reinterpret_cast<void*>(a_detour), reinterpret_cast<void**>(a_original));
			if (error) {
				REX::ERROR("could not hook distant water: {}", error);
			}
			return !error;
		};
		return hook(REL::ID(759998), AddLODWater::Detour, &AddLODWater::original) && hook(REL::ID(359081), SetUnderWater::Detour, &SetUnderWater::original);
	}

	bool Toggle()
	{
		return on = !on;
	}

	std::string Status()
	{
		return std::format("distant water: {}, {} pieces drawn like near water, {} left alone, camera {}, height {:.0f} over water at {:.0f}, guard {} refused {} times", on ? "on" : "off", changed.load(), others.load(),
			IsCameraUnderWater() ? "under water" : "dry", CameraHeight(), surface.load(), guard ? "on" : "off", refused.load());
	}

	bool IsCameraUnderWater()
	{
		static REL::Relocation<bool*> underWater{ REL::ID(664149) };
		return *underWater;
	}

	bool ToggleGuard()
	{
		static REL::Relocation<void**> system{ REL::ID(1006049) };
		guard = !guard;
		if (guard && IsCameraUnderWater() && *system) {
			SetUnderWater::Detour(*system, true, surface);  // decides again
		}
		return guard;
	}
}
