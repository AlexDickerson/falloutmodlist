#include "Retreat.h"

#include "Sections.h"

#include <GameThread.h>

#include <map>
#include <mutex>
#include <set>

namespace Retreat
{
	namespace
	{
		constexpr std::uint32_t PLAYER{ 0x14 };
		constexpr std::uint32_t RECORD{ 'RTRT' };
		constexpr std::uint32_t VERSION{ 1 };

		// What became of an enemy. Kept in the save.
		struct Fate
		{
			bool enemy{ false };    // it was hostile to the player when it died
			bool searched{ false }; // the player took something from it
			bool empty{ false };    // it came back after that, so it has nothing to give
		};

		std::mutex                             mutex;  // events, tasks and saving come on different threads
		std::map<std::uint32_t, Fate>          fates;
		std::map<std::uint32_t, std::uint32_t> dropped;  // a weapon on the ground, and who dropped it

		void Command(std::uint32_t a_ref, const char* a_text)
		{
			RE::Console::ExecuteCommand(std::format("{:08X}.{}", a_ref, a_text).c_str());
		}

		void RemoveFromWorld(std::uint32_t a_ref)
		{
			Command(a_ref, "disable");
			Command(a_ref, "markfordelete");
		}

		class DeathSink : public RE::BSTEventSink<RE::TESDeathEvent>
		{
			// It comes twice, when they start to die and when they are dead.
			RE::BSEventNotifyControl ProcessEvent(const RE::TESDeathEvent& a_event, RE::BSTEventSource<RE::TESDeathEvent>*) override
			{
				const auto player = RE::PlayerCharacter::GetSingleton();
				const auto actor = a_event.actorDying ? a_event.actorDying->As<RE::Actor>() : nullptr;
				if (actor && player && actor != player && actor->GetHostileToActor(player)) {
					const std::scoped_lock lock{ mutex };
					fates[actor->GetFormID()].enemy = true;
				}
				return RE::BSEventNotifyControl::kContinue;
			}
		};

		class ItemSink : public RE::BSTEventSink<RE::TESContainerChangedEvent>
		{
			RE::BSEventNotifyControl ProcessEvent(const RE::TESContainerChangedEvent& a_event, RE::BSTEventSource<RE::TESContainerChangedEvent>*) override
			{
				const std::scoped_lock lock{ mutex };
				const auto             from = a_event.oldContainerFormID;
				const auto             to = a_event.newContainerFormID;
				const auto             ref = a_event.referenceFormID;
				if (to == PLAYER) {
					if (const auto it = fates.find(from); it != fates.end()) {
						it->second.searched = true;
					}
					if (const auto it = dropped.find(ref); ref != 0 && it != dropped.end()) {
						fates[it->second].searched = true;
						dropped.erase(it);
					}
				} else if (to == 0 && ref != 0 && from != 0 && from != PLAYER) {
					const auto owner = RE::TESForm::GetFormByID<RE::Actor>(from);
					if (owner && owner->IsDead(true)) {
						const auto it = fates.find(from);
						if (it != fates.end() && it->second.empty) {
							GameThread::AddTask("second weapon", [ref]() { RemoveFromWorld(ref); });
						} else {
							dropped[ref] = from;
						}
					}
				}
				return RE::BSEventNotifyControl::kContinue;
			}
		};

		// Its place at the start of the game, or where it is if it has none.
		RE::NiPoint3 Home(RE::Actor& a_actor)
		{
			const auto start = a_actor.GetStartingLocation();
			return start.x != 0.0f || start.y != 0.0f || start.z != 0.0f ? start : a_actor.data.location;
		}

		bool Hurt(RE::Actor& a_actor)
		{
			const auto values = RE::ActorValue::GetSingleton();
			const auto health = values ? values->health : nullptr;
			return a_actor.IsInCombat() || (health && a_actor.GetActorValue(*health) < a_actor.GetPermanentActorValue(*health) - 1.0f);
		}

		struct Enemy
		{
			RE::NiPointer<RE::Actor> actor;
			Fate                     fate;
			bool                     alive;
		};

		// Nothing if it is no enemy.
		std::optional<Enemy> AsEnemy(RE::Actor* a_actor, RE::PlayerCharacter& a_player)
		{
			if (!a_actor || a_actor == &a_player || a_actor->IsDisabled()) {
				return std::nullopt;
			}
			Fate fate;
			{
				const std::scoped_lock lock{ mutex };
				if (const auto it = fates.find(a_actor->GetFormID()); it != fates.end()) {
					fate = it->second;
				}
			}
			const bool dead = a_actor->IsDead(true);
			if (dead ? !fate.enemy : !a_actor->GetHostileToActor(&a_player)) {
				return std::nullopt;
			}
			return Enemy{ RE::NiPointer<RE::Actor>{ a_actor }, fate, !dead };
		}

		void Back(const Enemy& a_enemy)
		{
			auto&      actor = *a_enemy.actor;
			const auto id = actor.GetFormID();
			const auto home = Home(actor);
			const auto facing = actor.GetStartingAngle();
			if (a_enemy.alive) {
				actor.StopCombat();
				Command(id, "resethealth");
			} else {
				std::vector<std::uint32_t> onGround;
				{
					const std::scoped_lock lock{ mutex };
					std::erase_if(dropped, [&](const auto& a_entry) {
						if (a_entry.second != id) {
							return false;
						}
						onGround.push_back(a_entry.first);
						return true;
					});
					auto& fate = fates[id];
					fate.empty = fate.empty || fate.searched;
				}
				std::ranges::for_each(onGround, RemoveFromWorld);
				actor.Resurrect(true, true);
				if (a_enemy.fate.searched || a_enemy.fate.empty) {
					Command(id, "cf \"ObjectReference.BlockActivation\" true true");
				}
			}
			actor.SetPosition(home, true);
			actor.SetAngleOnReference(facing);
		}

		void Refill(const std::vector<Enemy>& a_enemies, const Outline::Area* a_area, const std::string& a_name)
		{
			std::vector<Sections::Spot> spots;
			for (const auto& enemy : a_enemies) {
				const auto home = Home(*enemy.actor);
				spots.push_back({ home.x, home.y, a_area ? a_area->SectionAt({ home.x, home.y }) : -1, enemy.alive, enemy.alive && Hurt(*enemy.actor) });
			}
			const auto refill = Sections::ToRefill(spots, !a_area);
			int        dead = 0, back = 0, healed = 0, empty = 0;
			for (std::size_t i = 0; i < a_enemies.size(); ++i) {
				dead += a_enemies[i].alive ? 0 : 1;
				if (refill[i]) {
					(a_enemies[i].alive ? healed : back) += 1;
					empty += !a_enemies[i].alive && (a_enemies[i].fate.searched || a_enemies[i].fate.empty) ? 1 : 0;
					Back(a_enemies[i]);
				}
			}
			REX::INFO("retreat from {}: {} enemies, {} of them dead; {} came back, {} of those with nothing to give; {} living ones start over", a_name, a_enemies.size(), dead, back, empty, healed);
		}

		void Save(const F4SE::SerializationInterface* a_save)
		{
			const std::scoped_lock lock{ mutex };
			if (!a_save->OpenRecord(RECORD, VERSION)) {
				REX::ERROR("could not save what became of the enemies");
				return;
			}
			const auto write = [a_save](std::size_t a_value) { a_save->WriteRecordData(static_cast<std::uint32_t>(a_value)); };
			write(fates.size());
			for (const auto& [id, fate] : fates) {
				write(id);
				write((fate.enemy ? 1u : 0u) | (fate.searched ? 2u : 0u) | (fate.empty ? 4u : 0u));
			}
			write(dropped.size());
			for (const auto& [ref, owner] : dropped) {
				write(ref);
				write(owner);
			}
		}

		void Revert(const F4SE::SerializationInterface*)
		{
			const std::scoped_lock lock{ mutex };
			fates.clear();
			dropped.clear();
		}

		void Load(const F4SE::SerializationInterface* a_save)
		{
			Revert(a_save);
			std::uint32_t type = 0, version = 0, length = 0;
			while (a_save->GetNextRecordInfo(type, version, length)) {
				if (type != RECORD || version != VERSION) {
					continue;
				}
				bool       failed = false;
				const auto read = [&]() {
					std::uint32_t value = 0;
					failed = failed || a_save->ReadRecordData(value) != sizeof(value);
					return failed ? 0u : value;
				};
				// The load order may have changed since the save. References made in the game keep their number.
				const auto form = [&]() {
					const auto id = read();
					return id >= 0xFF000000 ? id : id ? a_save->ResolveFormID(id).value_or(0) : 0u;
				};
				const std::scoped_lock lock{ mutex };
				for (auto left = read(); left > 0 && !failed; --left) {
					const auto id = form();
					const auto bits = read();
					if (id != 0 && !failed) {
						fates[id] = { (bits & 1) != 0, (bits & 2) != 0, (bits & 4) != 0 };
					}
				}
				for (auto left = read(); left > 0 && !failed; --left) {
					const auto ref = form();
					const auto owner = form();
					if (ref != 0 && owner != 0) {
						dropped[ref] = owner;
					}
				}
				if (failed) {
					REX::ERROR("what became of the enemies can't be read completely");
				}
			}
		}
	}

	void Start(const F4SE::SerializationInterface* a_save)
	{
		a_save->SetUniqueID('AREA');
		a_save->SetSaveCallback(Save);
		a_save->SetLoadCallback(Load);
		a_save->SetRevertCallback(Revert);
	}

	void Listen()
	{
		static DeathSink deaths;
		static ItemSink  items;
		RE::TESDeathEvent::GetEventSource()->RegisterSink(&deaths);
		RE::TESContainerChangedEvent::GetEventSource()->RegisterSink(&items);
	}

	void LeaveArea(const Outline::Area& a_area)
	{
		const auto player = RE::PlayerCharacter::GetSingleton();
		const auto lists = RE::ProcessLists::GetSingleton();
		if (!player || !lists) {
			return;
		}
		std::set<std::uint32_t> seen;
		std::vector<Enemy>      enemies;
		const auto              add = [&](RE::Actor* a_actor) {
			if (a_actor && a_actor->GetWorldSpace() == player->GetWorldSpace() && seen.insert(a_actor->GetFormID()).second) {
				const auto home = Home(*a_actor);
				if (auto enemy = a_area.Contains({ home.x, home.y }) ? AsEnemy(a_actor, *player) : std::nullopt) {
					enemies.push_back(std::move(*enemy));
				}
			}
		};
		for (const auto handles : { &lists->highActorHandles, &lists->middleHighActorHandles, &lists->middleLowActorHandles, &lists->lowActorHandles }) {
			for (const auto& handle : *handles) {
				add(handle.get().get());
			}
		}
		std::vector<std::uint32_t> killed;
		{
			const std::scoped_lock lock{ mutex };
			for (const auto& [id, fate] : fates) {
				if (fate.enemy) {
					killed.push_back(id);
				}
			}
		}
		for (const auto id : killed) {
			add(RE::TESForm::GetFormByID<RE::Actor>(id));
		}
		Refill(enemies, &a_area, a_area.name);
	}

	void LeaveCell(std::uint32_t a_cell)
	{
		const auto player = RE::PlayerCharacter::GetSingleton();
		const auto cell = RE::TESForm::GetFormByID<RE::TESObjectCELL>(a_cell);
		const auto file = cell ? cell->GetFile(0) : nullptr;
		if (!player || !cell || (file && file->GetFilename() == "GearTest.esp")) {  // our test room
			return;
		}
		std::vector<RE::NiPointer<RE::Actor>> actors;
		cell->ForEachReference([&](RE::TESObjectREFR* a_ref) {
			if (const auto actor = a_ref->As<RE::Actor>()) {
				actors.emplace_back(actor);
			}
			return RE::BSContainer::ForEachResult::kContinue;
		});
		std::vector<Enemy> enemies;
		for (const auto& actor : actors) {
			if (auto enemy = AsEnemy(actor.get(), *player)) {
				enemies.push_back(std::move(*enemy));
			}
		}
		if (!enemies.empty()) {
			Refill(enemies, nullptr, std::format("the interior {:08X}", a_cell));
		}
	}

	void KeepClear()
	{
		RE::Console::ExecuteCommand("setgs iHoursToRespawnCell 1000000");
		RE::Console::ExecuteCommand("setgs iHoursToRespawnCellCleared 1000000");
		REX::INFO("places don't refill by themselves");
	}
}
