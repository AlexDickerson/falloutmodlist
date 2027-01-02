#include "Rules.h"

#include <Feature.h>

// A texture is read from its file into a buffer that belongs to this one load. #415185 works out where each level of detail
// lies in it (#31263), hands them to the thread that makes textures, and the buffer is freed. In between, here, the listed
// textures lose some of their color. The file itself never changes. All of this happens on the game's loading threads.
//
// 1.10.163 addresses, read from the exe.

namespace
{
	constexpr REL::ID       MANAGER{ 187043 };  // table of functions of BSShaderResourceManager
	constexpr REL::ID       FIND_LEVELS_CALLER{ 415185 };
	constexpr std::uint64_t FIND_LEVELS{ 31263 };
	constexpr std::uint32_t MAX_LEVELS{ 16 };

	struct LevelData  // D3D11_SUBRESOURCE_DATA
	{
		std::uint8_t* data;
		std::uint32_t rowSize;
		std::uint32_t size;
	};
	static_assert(sizeof(LevelData) == 0x10);

	std::vector<ColorRules::Rule> rules;
	bool                     logNames{ false };

	std::atomic_uint32_t changed{ 0 };
	std::atomic_uint64_t microseconds{ 0 };

	// Textures from archives have no name. What they are is told once, when they are created. Kept for the listed ones only.
	std::mutex                                          knownLock;
	std::unordered_map<const RE::NiTexture*, ColorRules::Id> known;

	struct Record  // start of a texture's entry in an archive
	{
		std::uint32_t file;
		char          extension[4];
		std::uint32_t folder;
	};
	static_assert(sizeof(Record) == 0xC);

	bool Listed(const ColorRules::Id& a_id)
	{
		return std::ranges::any_of(rules, [&](const auto& a_rule) { return ColorRules::Fits(a_rule, a_id); });
	}

	void Remember(const RE::NiTexture* a_texture, const Record& a_record)
	{
		const ColorRules::Id        id{ a_record.file, a_record.folder };
		const bool             listed = Listed(id);
		const std::scoped_lock locked{ knownLock };
		if (listed) {
			known[a_texture] = id;
		} else {
			known.erase(a_texture);  // the address belonged to another texture before
		}
	}

	std::optional<ColorRules::Id> Identify(const RE::NiTexture* a_texture)
	{
		if (const auto name = a_texture->GetName(); !name.empty()) {
			return ColorRules::Identify(ColorRules::Clean(name));
		}
		const std::scoped_lock locked{ knownLock };
		const auto             found = known.find(a_texture);
		return found == known.end() ? std::nullopt : std::optional{ found->second };
	}

	// The texture this thread is loading
	thread_local const RE::NiTexture* loading{ nullptr };

	class Loading
	{
	public:
		explicit Loading(const RE::NiTexture* a_texture) :
			_before(std::exchange(loading, a_texture)) {}
		~Loading() { loading = _before; }
		Loading(const Loading&) = delete;
		Loading& operator=(const Loading&) = delete;

	private:
		const RE::NiTexture* _before;
	};

	struct LoadTexture
	{
		static void Hook(RE::IRendererResourceManager* a_this, RE::NiTexture* a_texture)
		{
			const Loading mark{ a_texture };
			original(a_this, a_texture);
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	struct CreateStreamingTexture
	{
		static void Hook(RE::IRendererResourceManager* a_this, RE::NiTexture* a_texture, const Record* a_record, void* a_out)
		{
			if (a_texture && a_record) {
				Remember(a_texture, *a_record);
			}
			original(a_this, a_texture, a_record, a_out);
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	struct ReadStreamingTextureData
	{
		static bool Hook(RE::IRendererResourceManager* a_this, RE::NiTexture* a_texture, void* a_data)
		{
			const Loading mark{ a_texture };
			return original(a_this, a_texture, a_data);
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	struct LoadUpgradeTextureData
	{
		static void Hook(RE::IRendererResourceManager* a_this, RE::NiTexture* a_texture)
		{
			const Loading mark{ a_texture };
			original(a_this, a_texture);
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	void Tone(const RE::BSGraphics::TextureHeader& a_header, std::uint32_t a_skipped, std::uint8_t* a_pixels, std::uint32_t a_size, const LevelData* a_levels)
	{
		const auto format = Saturation::FromDXGI(a_header.format);
		if (!loading || format == Saturation::Format::kNone || a_header.mipCount <= a_skipped || (a_header.flags & 1)) {  // 1: cubemap
			return;
		}
		const auto id = Identify(loading);
		const auto start = std::chrono::steady_clock::now();
		bool       any = false;
		for (const auto& rule : rules) {
			if (!id || !ColorRules::Fits(rule, *id)) {
				continue;
			}
			any = true;
			for (std::uint32_t i = 0; i + a_skipped < a_header.mipCount && i < MAX_LEVELS; ++i) {
				const auto& level = a_levels[i];
				// Never outside the buffer. If a file is too short, the game starts over at its beginning: never change data twice.
				if (level.data < a_pixels || level.data + level.size > a_pixels + a_size || (i && level.data <= a_levels[i - 1].data)) {
					break;
				}
				const int down = static_cast<int>(i + a_skipped);
				ColorRules::Apply(rule, format, { level.data, level.rowSize, level.size, std::max(1, a_header.width >> down), std::max(1, a_header.height >> down), down });
			}
		}
		if (any) {
			const auto took = std::chrono::duration_cast<std::chrono::microseconds>(std::chrono::steady_clock::now() - start).count();
			const auto total = microseconds += took;
			const auto count = ++changed;
			if (count <= 500) {
				REX::INFO("toned down: {:08X}\\{:08X} {} {}x{} format {}, {} levels left out, {} us; {} so far, {} ms", id->folder, id->file, loading->GetName(), a_header.width, a_header.height, a_header.format, a_skipped, took, count, total / 1000);
			}
		} else if (logNames) {
			REX::INFO("as it is: {} {}x{} format {}", loading->GetName(), a_header.width, a_header.height, a_header.format);
		}
	}

	struct FindLevels
	{
		static std::uint64_t Hook(const RE::BSGraphics::TextureHeader* a_header, std::uint32_t a_skipped, std::uint8_t* a_pixels, std::uint32_t a_size, LevelData* a_levels)
		{
			const auto result = original(a_header, a_skipped, a_pixels, a_size, a_levels);
			if (a_header && a_pixels && a_levels) {
				Tone(*a_header, a_skipped, a_pixels, a_size, a_levels);
			}
			return result;
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	void ReadRules()
	{
		const std::filesystem::path path{ "Data/F4SE/Plugins/WorldColors.txt" };
		std::ifstream               file{ path };
		std::string                 line;
		for (int number = 1; std::getline(file, line); ++number) {
			const auto text = ColorRules::Trim(line);
			if (text.empty() || text.starts_with('#')) {
				continue;
			}
			if (text == "log all") {
				logNames = true;
			} else if (ColorRules::Rule rule; ColorRules::Read(text, rule)) {
				REX::INFO("line {}: {:08X}\\{:08X}, {}", number, rule.id.folder, rule.id.file, text);
				rules.push_back(rule);
			} else {
				REX::WARN("line {} isn't understood: {}", number, text);
			}
		}
		REX::INFO("{} lines about textures", rules.size());
	}

	// The call to #31263 inside #415185
	std::uintptr_t FindCall()
	{
		const auto from = FIND_LEVELS_CALLER.address();
		const auto target = REL::ID(FIND_LEVELS).address();
		std::uintptr_t found = 0;
		for (auto at = from; at < from + 0x200; ++at) {
			if (*reinterpret_cast<const std::uint8_t*>(at) == 0xE8 && at + 5 + *reinterpret_cast<const std::int32_t*>(at + 1) == target) {
				if (found) {
					return 0;
				}
				found = at;
			}
		}
		return found;
	}
}

namespace Features
{
	void WorldColors(Feature& a_feature);
}

void Features::WorldColors(Feature& a_feature)
{
	ReadRules();
	if (rules.empty() && !logNames) {
		REX::INFO("nothing to do");
		return;
	}
	const auto call = FindCall();
	if (!call) {
		REX::ERROR("not possible: the game's code isn't as expected, or another mod changed it first");
		return;
	}
	FindLevels::original = REL::GetTrampoline().write_call<5>(call, FindLevels::Hook);

	REL::Relocation<std::uintptr_t> manager{ MANAGER };
	LoadTexture::original = manager.write_vfunc(26, LoadTexture::Hook);
	CreateStreamingTexture::original = manager.write_vfunc(27, CreateStreamingTexture::Hook);
	ReadStreamingTextureData::original = manager.write_vfunc(28, ReadStreamingTextureData::Hook);
	LoadUpgradeTextureData::original = manager.write_vfunc(37, LoadUpgradeTextureData::Hook);
	REX::INFO("on");
}
