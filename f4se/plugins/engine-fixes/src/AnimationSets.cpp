// More than 127 sets of animations at once. A set is what one kind of actor needs for one kind of gun. The game numbers the
// sets from 1 to 127 and each of their nodes with set * 512 + n in 16 bits. With no number left it reads outside its memory
// and crashes (BSSubBehaviorGraphSingleton::LoadSubGraph). The numbers only have to be different, nothing takes them apart
// again. Most sets need far fewer than 512, so here each gets a run that fits, once it has loaded and its nodes can be counted.
//
// 1.10.163 addresses

#include "Blocks.h"
#include "Fixes.h"
#include "Hook.h"

#include <mutex>
#include <optional>
#include <unordered_map>

namespace
{
	struct Set
	{
		std::byte pad[0x1A8];
	};

	struct Node  // hkbNode
	{
		std::byte     pad00[0x40];
		std::uint16_t id;  // 40
	};
	static_assert(offsetof(Node, id) == 0x40);

	struct Entry
	{
		std::uint64_t key;
		Set*          set;
		Entry*        next;  // nullptr: unused
	};

	struct Manager  // BSSubBehaviorGraphSingleton
	{
		std::byte      pad00[0x14];
		std::uint32_t  capacity;    // 14
		std::uint32_t  unused;      // 18
		std::byte      pad1C[0x14];
		Entry*         entries;     // 30
		std::byte      numbers[0x10];  // 38: free set numbers, a stack of bytes
		std::uint32_t  numberCount;  // 48
		std::uint32_t  pad4C;
		RE::BSSpinLock lock;  // 50
	};
	static_assert(offsetof(Manager, capacity) == 0x14 && offsetof(Manager, unused) == 0x18 && offsetof(Manager, entries) == 0x30);
	static_assert(offsetof(Manager, numbers) == 0x38 && offsetof(Manager, numberCount) == 0x48 && offsetof(Manager, lock) == 0x50);

	constexpr std::uint32_t SPARE_NUMBERS{ 8 };  // several threads load at once
	constexpr std::uint32_t VANILLA_UNITS{ 512 / Blocks::UNIT };

	std::mutex                                 mutex;  // for the next three
	Blocks                                     blocks;
	std::unordered_map<const Set*, Blocks::Run> runs;
	std::array<std::uint32_t, 4>               sizes{};  // sets with up to 128, 256, 512 and more nodes, all that ever loaded

	std::atomic_uint32_t largest{ 0 };
	std::atomic_uint32_t most{ 0 };
	std::atomic_uint32_t refused{ 0 };
	std::atomic_uint32_t failed{ 0 };

	bool installed{ false };

	thread_local const Set*          loading{ nullptr };
	thread_local std::vector<Node*>* counted{ nullptr };

	void Raise(std::atomic_uint32_t& a_highest, std::uint32_t a_value)
	{
		for (auto before = a_highest.load(); a_value > before && !a_highest.compare_exchange_weak(before, a_value);) {}
	}

	Manager* Get()
	{
		static REL::Relocation<Manager**> manager{ REL::ID(992609) };
		return *manager;
	}

	// Sets the game has loaded or is loading
	std::uint32_t Used()
	{
		const auto manager = Get();
		return manager && manager->entries ? manager->capacity - manager->unused : 0;
	}

	std::string Status()
	{
		std::lock_guard guard{ mutex };
		return std::format("animation sets: {} loaded, most {}, refused {}, without numbers {}; room for {} of {} blocks; so far {} sets up to 128 nodes, {} up to 256, {} up to 512, {} larger, largest {}",
			Used(), most.load(), refused.load(), failed.load(), blocks.Free(), Blocks::TOTAL, sizes[0], sizes[1], sizes[2], sizes[3], largest.load());
	}

	// In place of the game's own instructions that number one node
	void Number(Node* a_node, std::uint32_t a_set, std::uint16_t* a_next)
	{
		a_node->id = static_cast<std::uint16_t>(a_set * 512 + *a_next);
		++*a_next;
		if (counted) {
			counted->push_back(a_node);
		}
	}

	// A set has loaded, and the game prepares it.
	struct Prepare
	{
		static void Detour(Set* a_set)
		{
			const auto before = std::exchange(loading, a_set);
			original(a_set);
			loading = before;
		}
		static inline void (*original)(Set*){ nullptr };
	};

	// Numbers all nodes of a graph and of the graphs in it.
	struct NumberAll
	{
		static void Detour(void* a_graph, void* a_files, bool a_number, std::uint8_t a_set, bool a_5)
		{
			if (!a_number || !loading) {
				return original(a_graph, a_files, a_number, a_set, a_5);
			}
			std::vector<Node*> nodes;
			const auto         before = std::exchange(counted, &nodes);
			original(a_graph, a_files, a_number, a_set, a_5);
			counted = before;

			const auto      count = static_cast<std::uint32_t>(nodes.size());
			std::lock_guard guard{ mutex };
			if (const auto old = runs.find(loading); old != runs.end()) {
				blocks.Give(old->second);
				runs.erase(old);
			}
			const auto run = blocks.Take(count);
			if (!run) {
				// Shares numbers with another set, as the game's own would by now. LoadSet should have refused before.
				if (failed++ < 20) {
					REX::ERROR("no room for the {} nodes of a set of animations", count);
				}
				return;
			}
			runs.emplace(loading, *run);
			for (std::uint32_t i = 0; i < count; ++i) {
				nodes[i]->id = static_cast<std::uint16_t>(run->Number() + i);
			}
			++sizes[count <= 128 ? 0 : count <= 256 ? 1 : count <= 512 ? 2 : 3];
			Raise(largest, count);
		}
		static inline void (*original)(void*, void*, bool, std::uint8_t, bool){ nullptr };
	};

	// The destructor of a set. Its numbers are free once its nodes are gone.
	struct Delete
	{
		static void* Detour(Set* a_set, std::uint32_t a_flags)
		{
			std::optional<Blocks::Run> run;
			{
				std::lock_guard guard{ mutex };
				if (const auto found = runs.find(a_set); found != runs.end()) {
					run = found->second;
					runs.erase(found);  // now, because the memory may be another set's as soon as this one is gone
				}
			}
			const auto result = original(a_set, a_flags);
			if (run) {
				std::lock_guard guard{ mutex };
				blocks.Give(*run);
			}
			return result;
		}
		static inline void* (*original)(Set*, std::uint32_t){ nullptr };
	};

	// Whether there is room for one more, if those still loading turn out as large as the game assumes
	bool HasRoom()
	{
		std::lock_guard guard{ mutex };
		const auto      used = Used();
		const auto      numbered = static_cast<std::uint32_t>(runs.size());
		const auto      pending = used > numbered ? used - numbered : 0;
		return blocks.Free() >= (pending + SPARE_NUMBERS) * VANILLA_UNITS;
	}

	struct LoadSet
	{
		// The key the game is about to look up, by the same steps
		static bool IsLoaded(Manager* a_manager, const void* a_project, const void* a_folders)
		{
			static REL::Relocation<void* (*)(std::uint64_t*)>                          clear{ REL::ID(348012) };
			static REL::Relocation<const char* (*)(const void*)>                       text{ REL::ID(80568) };
			static REL::Relocation<bool (*)(const char*, const void*, std::uint64_t*)> find{ REL::ID(1345254) };
			static REL::Relocation<bool (*)(const std::uint64_t*, std::uint64_t*)>     makeKey{ REL::ID(1373051) };

			std::uint64_t found{ 0 }, key{ 0 };
			clear(&found);
			if (!find(text(a_project), a_folders, &found) || !makeKey(&found, &key)) {
				return true;  // the game stops there by itself
			}
			a_manager->lock.lock();
			bool loaded = false;
			for (std::uint32_t i = 0; a_manager->entries && i < a_manager->capacity && !loaded; ++i) {
				loaded = a_manager->entries[i].next && a_manager->entries[i].key == key;
			}
			a_manager->lock.unlock();
			return loaded;
		}

		static bool Detour(Manager* a_manager, const void* a_project, const void* a_folders, void* a_4, void* a_5, void* a_6)
		{
			if (*reinterpret_cast<const std::uint32_t*>(static_cast<const std::byte*>(a_folders) + 0x38) != 0 && !HasRoom() &&
				!IsLoaded(a_manager, a_project, a_folders)) {
				// The callers know that answer: that actor goes without those animations.
				if (refused++ < 20) {
					REX::WARN("refused a set of animations: {}", Status());
				}
				return false;
			}

			// The game takes a set number from the stack without looking whether there is one. Which it is no longer matters.
			a_manager->lock.lock();
			if (a_manager->numberCount <= SPARE_NUMBERS) {
				static REL::Relocation<void (*)(void*, const std::uint8_t*)> add{ REL::ID(1401991) };
				const std::uint8_t                                           number = 1;
				for (std::uint32_t i = 0; i < SPARE_NUMBERS; ++i) {
					add(a_manager->numbers, &number);
				}
			}
			a_manager->lock.unlock();

			const bool done = original(a_manager, a_project, a_folders, a_4, a_5, a_6);
			Raise(most, Used());
			// Where the game alone would have crashed, and every 50 after that
			static std::atomic_uint32_t next{ 128 };
			if (auto level = next.load(); most >= level && next.compare_exchange_strong(level, level + 50)) {
				REX::INFO("past the game's limit of 127, {}", Status());
			}
			return done;
		}
		static inline bool (*original)(Manager*, const void*, const void*, void*, void*, void*){ nullptr };
	};
}

bool Fixes::AnimationSets()
{
	// mov rcx, [rsp+348h] / movzx eax, sil / imul ax, dx / add ax, [rcx] / mov [rdi+40h], ax / inc word [rcx] / xor eax, eax
	constexpr std::array<std::uint8_t, 28> expected{ 0x48, 0x8B, 0x8C, 0x24, 0x48, 0x03, 0x00, 0x00, 0x40, 0x0F, 0xB6, 0xC6, 0x66, 0x0F,
		0xAF, 0xC2, 0x66, 0x03, 0x01, 0x66, 0x89, 0x47, 0x40, 0x66, 0xFF, 0x01, 0x33, 0xC0 };
	// mov rcx, rdi / movzx edx, sil / mov r8, [rsp+348h] / call Number / xor eax, eax / nop. The game loads edx anew before
	// it uses it again, and the stack has room for the call, because the game makes calls of its own from here.
	constexpr std::array<std::uint8_t, 28> ours{ 0x48, 0x8B, 0xCF, 0x40, 0x0F, 0xB6, 0xD6, 0x4C, 0x8B, 0x84, 0x24, 0x48, 0x03, 0x00, 0x00,
		0xE8, 0x00, 0x00, 0x00, 0x00, 0x33, 0xC0, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90 };
	constexpr std::size_t CALL{ 15 };

	const auto place = REL::ID(994684).address() + 0x62;
	if (!std::ranges::equal(expected, std::span{ reinterpret_cast<const std::uint8_t*>(place), expected.size() })) {
		return false;
	}
	const auto hook = [](const char* a_name, REL::ID a_id, auto* a_detour, auto** a_original) {
		const auto error = Hook::Install(reinterpret_cast<void*>(a_id.address()), reinterpret_cast<void*>(a_detour), reinterpret_cast<void**>(a_original));
		if (error) {
			REX::ERROR("animation sets, {}: {}", a_name, error);
		}
		return !error;
	};

	// The numbering first and the loading last: more sets than the game allows only once all else is in place
	if (!REL::WriteSafe(place, ours.data(), ours.size())) {
		return false;
	}
	REL::GetTrampoline().write_call<5>(place + CALL, Number);
	REL::Relocation<std::uintptr_t> table{ REL::ID(323613) };
	Delete::original = reinterpret_cast<decltype(Delete::original)>(table.write_vfunc(0, Delete::Detour));
	installed = hook("numbering", REL::ID(1274706), NumberAll::Detour, &NumberAll::original) &&
	            hook("preparing", REL::ID(1368301), Prepare::Detour, &Prepare::original) &&
	            hook("loading", REL::ID(486161), LoadSet::Detour, &LoadSet::original);
	return installed;
}

// For the test plugin Area Cells, which shows it in the console. Gives nothing while the fix is off.
extern "C" __declspec(dllexport) void EngineFixes_AnimationSets(char* a_text, std::uint32_t a_size)
{
	if (a_text && a_size > 0 && installed) {
		strncpy_s(a_text, a_size, Status().c_str(), _TRUNCATE);
	}
}
