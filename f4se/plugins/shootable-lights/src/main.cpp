#include "Scene.h"
#include <Startup.h>

namespace
{
	using namespace lamps;
	using Stream = F4SE::SerializationInterface;
	struct Entry
	{
		ID cell, lamp, light, base;
	};
	static_assert(sizeof(Entry) == 16);

	std::mutex gate;
	std::map<ID, Entry> out;
	std::vector<ID> pending;
	bool reloaded{};
	constexpr ID limit = 65536;
	constexpr ID record = 'LAMP';

	// UNVERIFIED: TESResetEvent owns a reference pointer at offset zero.
	// Listen only for the individual source. Actors can reset independently.
	struct Reset { Ref* ref; };
	struct Listener : RE::BSTEventSink<Reset>
	{
		RE::BSEventNotifyControl ProcessEvent(const Reset& event, RE::BSTEventSource<Reset>*) override
		{
			if (event.ref) {
				const auto id = event.ref->GetFormID();
				std::scoped_lock lock{ gate };
				if (out.erase(id))
					REX::INFO("reset light {:08X}", id);
			}
			return RE::BSEventNotifyControl::kContinue;
		}
	};

	void clear(const Stream*)
	{
		std::scoped_lock lock{ gate };
		pending.clear();
		reloaded = true;
		out.clear();
	}

	void save(const Stream* s)
	{
		std::scoped_lock lock{ gate };
		if (!s->OpenRecord(record, 1))
			return;
		for (const auto& [id, e] : out) {
			if (!s->WriteRecordData(e)) {
				REX::ERROR("failed to save light {:08X}", id);
				return;
			}
		}
	}

	void load(const Stream* s)
	{
		clear(s);
		ID type{}, version{}, length{};
		while (s->GetNextRecordInfo(type, version, length)) {
			if (type != record || version != 1 || length % sizeof(Entry) || length / sizeof(Entry) > limit)
				continue;
			std::map<ID, Entry> loaded;
			for (ID i = 0; i < length / sizeof(Entry); ++i) {
				Entry e{};
				if (s->ReadRecordData(e) != sizeof(e))
					return;
				for (auto field : { &e.cell, &e.lamp, &e.light, &e.base })
					*field = s->ResolveFormID(*field).value_or(0);
				if (e.cell && e.lamp && e.light && e.base)
					loaded.emplace(e.light, e);
			}
			std::scoped_lock lock{ gate };
			out.swap(loaded);
		}
	}

	struct Impact
	{
		static std::uint32_t Hook(RE::MissileProjectile* p, const RE::Projectile::ImpactCreation& hit)
		{
			// UNVERIFIED: ImpactCreation +20, shooter +1A8, weapon +238, ammo +248.
			auto player = RE::PlayerCharacter::GetSingleton();
			if (player && hit.collidee) {
				auto base = p->GetObjectReference();
				auto bullet = base ? base->As<RE::BGSProjectile>() : nullptr;
				// UNVERIFIED: fast missile rounds, excluding explosive and beam projectiles.
				if (bullet && lamps::bullet(p->shooter.get().get() == player, p->weaponSource.object != nullptr,
					p->ammoSource != nullptr, bullet->data.flags, bullet->data.explosionType != nullptr, bullet->data.speed)) {
					std::scoped_lock lock{ gate };
					pending.push_back(hit.collidee->GetFormID());
				}
			}
			return original(p, hit);
		}
		static inline REL::Relocation<decltype(&Hook)> original;
	};

	RE::NiLight* findLight(RE::NiAVObject* obj, unsigned depth = 0)
	{
		if (!obj || depth > 8)
			return nullptr;
		if (auto light = obj->IsLight())  // UNVERIFIED: placed light scene subtree
			return light;
		if (auto node = obj->IsNode())
			for (const auto& child : node->GetChildren())
				if (auto found = findLight(child.get(), depth + 1))
					return found;
		return nullptr;
	}

	float level(RE::PlayerCharacter* player)
	{
		auto process = player->currentProcess;  // UNVERIFIED: +300
		auto high = process ? process->high : nullptr;  // UNVERIFIED: +10
		return high ? high->lightLevel : -1.0f;  // UNVERIFIED: +490
	}

	struct Active
	{
		RE::NiPointer<RE::NiLight> node;
		float original{};
		void restore()
		{
			if (node && node->dimmer == 0)
				node->dimmer = original;  // UNVERIFIED: NiLight +144
			node.reset();
		}
	};

	// Only the player's update touches the scene. No reference flags or
	// change records are written, even while the game is saving.
	struct Tick
	{
		static inline std::map<ID, Active> active;
		static inline float delay{};
		static inline float elapsed{};
		static inline float previous{ -1.0f };
		static inline float recent{ -1.0f };
		static inline ID previousCell{};

		static bool apply(Entry e, RE::TESObjectCELL* cell, bool fresh)
		{
			auto ref = RE::TESForm::GetFormByID<Ref>(e.light);
			Source s{};
			if (!ref || ref->GetParentCell() != cell || !source(*ref, s) || scripted(*ref)) {
				if (fresh)
					REX::INFO("source {:08X} rejected by runtime validation", e.light);
				return false;
			}
			const auto base = ref->GetObjectReference()->GetFormID();
			if (!fresh && base != e.base)
				return false;
			e.base = base;
			if (fresh && active.contains(e.light)) {
				REX::INFO("source {:08X} already suppressed", e.light);
				return false;
			}
			auto light = findLight(ref->Get3D());
			if (!light || !(light->dimmer > 0)) {
				if (fresh)
					REX::INFO("source {:08X} missing active scene light, 3D {}", e.light, ref->Get3D() != nullptr);
				return false;
			}
			std::scoped_lock lock{ gate };
			if (fresh) {
				if (out.size() >= limit || !out.emplace(e.light, e).second)
					return false;
			} else if (!out.contains(e.light)) {
				return false;
			}
			auto& local = active[e.light];
			local.node.reset(light);
			local.original = light->dimmer;
			light->dimmer = 0;  // UNVERIFIED: NiLight +144
			REX::INFO("lamp {:08X} light {:08X} panel clear, dimmer {} to 0, fresh {}", e.lamp, e.light, local.original, fresh);
			return true;
		}

		static void Hook(RE::PlayerCharacter* player, float delta)
		{
			original(player, delta);
			auto cell = player->GetParentCell();
			const ID here = cell && cell->IsInterior() ? cell->GetFormID() : 0;
			std::vector<ID> hits;
			std::vector<Entry> reapply;
			{
				std::scoped_lock lock{ gate };
				hits.swap(pending);
				for (auto it = active.begin(); it != active.end();) {
					if (reloaded || here != previousCell || !out.contains(it->first)) {
						it->second.restore();
						it = active.erase(it);
					} else {
						++it;
					}
				}
				if (reloaded || here != previousCell) {
					delay = elapsed = 0;
					previous = recent = -1.0f;
				}
				previousCell = here;
				reloaded = false;
				if (!here)
					return;
				for (const auto& [id, e] : out)
					if (e.cell == here && !active.contains(id))
						reapply.push_back(e);
			}
			for (const auto& e : reapply)
				apply(e, cell, false);
			// The muzzle flash can still dominate a second after contact.
			// Sample 0.5–1 second before and five seconds after, in the same cell.
			elapsed += delta;
			if (elapsed >= 0.5f) {
				previous = recent;
				recent = level(player);
				elapsed = 0;
			}
			if (delay > 0 && (delay -= delta) <= 0)
				REX::INFO("player light five seconds after {}", level(player));
			std::sort(hits.begin(), hits.end());
			hits.erase(std::unique(hits.begin(), hits.end()), hits.end());
			if (!hits.empty()) {
				static const bool indexed = [] { indexLights(); return true; }();
				(void)indexed;
			}
			for (auto id : hits) {
				auto lamp = RE::TESForm::GetFormByID<Ref>(id);
				bool changed = false;
				if (lamp && lamp->GetParentCell() == cell) {
					const bool safe = clean(*lamp);
					const bool bound = scripted(*lamp);
					REX::INFO("contact {:08X} clean {} bound {} scale {}", id, safe, bound, lamp->refScale);
					if (!safe || bound) {
						REX::INFO("impact {:08X} no match", id);
						continue;
					}
					const auto model = lamp->GetTESModel();  // UNVERIFIED
					auto path = lower(model ? model->GetModel() : nullptr);
					if (!path.ends_with("ceilinglampon.nif") && !path.ends_with("ceilinglampshorton.nif")) {
						REX::INFO("impact {:08X} no match", id);
						continue;
					}
					const float before = previous;
					for (auto c : select(*cell, id))
						changed |= apply({ here, id, c.light, 0 }, cell, true);
					if (changed) {
						REX::INFO("player light before {} (-1 if unavailable)", before);
						delay = 5.0f;
					}
				}
				if (!changed)
					REX::INFO("impact {:08X} no match", id);
			}
		}
		static inline REL::Relocation<decltype(&Hook)> original;
	};

	template <class Hook>
	void install(REL::ID id, std::size_t slot)
	{
		REL::Relocation<std::uintptr_t> table{ id };
		Hook::original = reinterpret_cast<const std::uintptr_t*>(table.address())[slot];
		table.write_vfunc(slot, Hook::Hook);
	}
}

F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* f4se, F4SE::PluginInfo* info)
{
	info->infoVersion = F4SE::PluginInfo::kVersion;
	info->name = "ShootableLights";
	info->version = 1;
	return !f4se->IsEditor() && f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* f4se)
{
	if (f4se->IsEditor() || f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163)
		return false;
	Startup::Init(f4se);
	std::ifstream ini{ "Data/F4SE/Plugins/ShootableLights.ini" };
	for (std::string line; std::getline(ini, line);)
		if (line == "Enabled=0")
			return true;
	REX::INFO("config enabled");
	auto stream = F4SE::GetSerializationInterface();
	stream->SetUniqueID('S425');
	stream->SetSaveCallback(save);
	stream->SetLoadCallback(load);
	stream->SetRevertCallback(clear);
	// The engine's event source requires game data. Register once, after it exists.
	if (!F4SE::GetMessagingInterface()->RegisterListener([](F4SE::MessagingInterface::Message* message) {
			if (message->type != F4SE::MessagingInterface::kGameDataReady || !message->data)
				return;
			static Listener listener;
			static bool registered{};
			if (!registered) {
				using Register = void (*)(RE::BSTEventSink<Reset>*);
				REL::Relocation<Register> subscribe{ REL::ID(595287) };  // UNVERIFIED: BasicEventHandler reset registration
				REX::INFO("registering reset listener");
				subscribe(&listener);
				registered = true;
				REX::INFO("reset listener registered");
			}
		}))
		return false;
	REX::INFO("serialization and messaging ready");
	install<EditorName>(RE::TESObjectLIGH::VTABLE[0], 0x3B);  // UNVERIFIED: TESForm::SetFormEditorID
	install<Impact>(RE::MissileProjectile::VTABLE[0], 0xE4);  // UNVERIFIED: AddImpact
	install<Tick>(RE::PlayerCharacter::VTABLE[0], 0xCF);  // UNVERIFIED: player update
	REX::INFO("hooks ready");
	return true;
}
