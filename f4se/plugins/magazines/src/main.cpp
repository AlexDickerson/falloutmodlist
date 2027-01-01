#include "PendingReload.h"
#include "Tracker.h"
#include "ReloadTrace.h"

#include <AmmoCounter.h>
#include <AmmoSwitchAPI.h>
#include <NextMagazineAPI.h>
#include <RigAPI.h>
#include <GameThread.h>
#include <Startup.h>

namespace
{
	constexpr const char*      INI_FILE{ ".\\Data\\F4SE\\Plugins\\Magazines.ini" };
	constexpr const char*      LOOSE_GUNS_FILE{ "Data\\F4SE\\Plugins\\Magazines_LooseGuns.txt" };
	// MCM's own layout: the shipped default, then what the player changed. Works without MCM.
	constexpr const char*      MENU_DEFAULTS_FILE{ ".\\Data\\MCM\\Config\\Magazines\\settings.ini" };
	constexpr const char*      MENU_FILE{ ".\\Data\\MCM\\Settings\\Magazines.ini" };
	constexpr Tracker::Rounds LARGE_MAGAZINE{ 40 };  // more than this counts as large

	std::unordered_map<RE::TESFormID, Tracker::Rounds> looseGuns;  // and up to what capacity; filled once, before any save loads
	RigAPI::Magazines                 rigMagazines{ nullptr };  // the worn rig's count, null without Rig.dll
	RigAPI::Loads                     rigLoads{ nullptr };      // and the ammo in each, null before Rig 0.5.0
	AmmoSwitchAPI::Types              ammoTypes{ nullptr };     // null without AmmoSwitch.dll, and then no gun changes its ammo
	AmmoSwitchAPI::Load               loadAmmo{ nullptr };

	using RefreshSlots = void (*)(RE::PlayerCharacter*);
	RefreshSlots refreshSlots{ nullptr };  // player update only, unlike the cached count

	struct Settings
	{
		std::size_t magazines{ 4 };
		std::size_t largeMagazines{ 2 };
		float       peaceSeconds{ 5.0f };
		bool        showMagazines{ true };
		bool        showIcons{ true };
		bool        autoReload{ false };
		bool        fixStuckReload{ true };
		bool        loadAtOnce{ false };  // the ammo key also reloads
		float       slowReload{ 3.0f };  // how many times as long a reload takes without a spare magazine

		static float ReadNumber(const char* a_name, float a_default, float a_max)
		{
			std::array<char, 32> text{};
			REX::W32::GetPrivateProfileStringA("General", a_name, "", text.data(), static_cast<std::uint32_t>(text.size()), INI_FILE);
			const auto end = text.data() + std::strlen(text.data());
			float      number = a_default;
			const auto result = std::from_chars(text.data(), end, number);
			if (result.ec != std::errc{} || result.ptr != end || !(number >= 0.0f && number <= a_max)) {
				REX::WARN("{} must be a number from 0 to {}, so {} is used", a_name, a_max, a_default);
				return a_default;
			}
			return number;
		}

		void Load()
		{
			magazines = static_cast<std::size_t>(ReadNumber("iMagazines", 4.0f, 50.0f));
			largeMagazines = magazines > 0 ? static_cast<std::size_t>(ReadNumber("iLargeMagazines", 2.0f, 50.0f)) : 0;
			peaceSeconds = ReadNumber("fPeaceSeconds", 5.0f, 600.0f);
			showMagazines = ReadNumber("bShowMagazines", 1.0f, 1.0f) != 0.0f;
			showIcons = ReadNumber("bShowIcons", 1.0f, 1.0f) != 0.0f;
			fixStuckReload = ReadNumber("bFixStuckReload", 1.0f, 1.0f) != 0.0f;
			REX::INFO("{} spare magazines, {} large ones, topped up after {} seconds", magazines, largeMagazines, peaceSeconds);
			LoadMenu();
		}

		// The part that is set in MCM.
		void LoadMenu()
		{
			const auto read = [](const char* a_name, const char* a_default) {
				std::array<char, 32> text{};
				REX::W32::GetPrivateProfileStringA("Reload", a_name, a_default, text.data(), static_cast<std::uint32_t>(text.size()), MENU_DEFAULTS_FILE);
				const std::string shipped{ text.data() };
				REX::W32::GetPrivateProfileStringA("Reload", a_name, shipped.c_str(), text.data(), static_cast<std::uint32_t>(text.size()), MENU_FILE);
				return std::string{ text.data() };
			};
			autoReload = read("bAutoReload", "0") == "1";
			loadAtOnce = read("bLoadAtOnce", "0") == "1";
			const auto times = read("fSlowReload", "3");
			float      number = 3.0f;
			std::from_chars(times.data(), times.data() + times.size(), number);
			slowReload = number >= 1.0f && number <= 10.0f ? number : 3.0f;
			REX::INFO("without a spare magazine, a reload takes {:g} times as long", slowReload);
			REX::INFO("an empty gun {}", autoReload ? "reloads by itself" : "waits for the reload key");
		}
	};

	// Guns can be equipped, reloaded and saved on different threads. Never held while calling the game.
	std::mutex    mutex;
	Settings      settings;
	Tracker       tracker;
	PendingReload pending;

	// What the ammo counter should show, for the HUD's own thread. Without slots it shows the number.
	struct Counter
	{
		std::vector<Icons::Magazine> magazines;  // the spares with rounds in them
		std::size_t                  slots{ 0 };
		Icons::Refusal               refusal;

		bool operator==(const Counter&) const = default;
	};
	Counter counter;
	bool    iconsVisible{ false };  // sampled only by AdvanceMovie, shared under the mutex

	// The cue for a refused reload, while its time is above 0.
	constexpr float REFUSAL_SECONDS{ 1.2f };
	constexpr float BLINK_SECONDS{ 0.15f };

	// How long a change of ammo is tried again when the game refuses it, such as right after a shot.
	constexpr float SWITCH_SECONDS{ 0.5f };

	// True while a save loads, when the engine restores the loaded rounds itself.
	std::atomic_bool loading{ true };

	// Set while the end of a reload animation is handled. The game fills a gun with the same function
	// when it is drawn, and only this tells the two apart.
	thread_local bool reloadFinished{ false };

	// Set while the reload key is handled, or while an empty gun is told to reload by itself. Only those reloads can be
	// slow: Ammo Switch asks for a reload too, and gives up on the new ammo if it is refused.
	thread_local bool reloadAsked{ false };

	// Thrown weapons sit in another equip index.
	const RE::BGSEquipIndex& GunIndex()
	{
		static const REL::Relocation<const RE::BGSEquipIndex*> index{ REL::ID(1148511) };
		return *index;
	}

	// The gun in the player's hands, as an instance that keeps its data alive.
	std::optional<RE::BGSObjectInstance> EquippedGun(const RE::Actor& a_player)
	{
		const auto process = a_player.currentProcess;
		if (!process || !process->middleHigh) {
			return std::nullopt;
		}
		const RE::BSAutoLock lock{ process->middleHigh->equippedItemsLock };
		for (const auto& equipped : process->middleHigh->equippedItems) {
			if (equipped.equipIndex.index == GunIndex().index && equipped.item.object && equipped.item.object->IsWeapon()) {
				return equipped.item;
			}
		}
		return std::nullopt;
	}

	bool IsLoose(RE::TESFormID a_weapon, Tracker::Rounds a_capacity)
	{
		const auto gun = looseGuns.find(a_weapon);
		return gun != looseGuns.end() && (gun->second == 0 || a_capacity <= gun->second);
	}

	// A crank gun such as the laser musket. The reload key cranks it by rules of its own, so it is left to the game.
	bool Cranked(const RE::BGSObjectInstance& a_gun)
	{
		if (!a_gun.object || !a_gun.object->IsWeapon()) {
			return false;
		}
		const auto  instance = static_cast<const RE::TESObjectWEAP::InstanceData*>(a_gun.instanceData.get());
		const auto& data = instance ? *instance : static_cast<const RE::TESObjectWEAP*>(a_gun.object)->weaponData;
		return data.flags.any(RE::WEAPON_FLAGS::kChargingReload);
	}

	// The ammo types a gun chambered for this can load, in the order of Ammo Switch. Only itself if it has no alternatives.
	std::vector<Tracker::ID> TypesOf(Tracker::ID a_standard)
	{
		std::vector<Tracker::ID> types;
		if (ammoTypes && loadAmmo) {
			ammoTypes(a_standard, [](void* a_list, std::uint32_t a_ammo) { static_cast<std::vector<Tracker::ID>*>(a_list)->push_back(a_ammo); }, &types);
		}
		if (types.empty()) {
			types.push_back(a_standard);
		}
		return types;
	}

	// Nothing for melee weapons, and for fusion cores and other ammo that keeps its charge in the item.
	std::optional<Tracker::Gun> Describe(RE::PlayerCharacter& a_player, const RE::BGSObjectInstance& a_gun)
	{
		const auto ammo = a_player.GetCurrentAmmo(GunIndex());
		if (!ammo || ammo->data.health != 0 || !a_gun.object || !a_gun.object->IsWeapon()) {
			return std::nullopt;
		}
		const auto  instance = static_cast<const RE::TESObjectWEAP::InstanceData*>(a_gun.instanceData.get());
		const auto& data = instance ? *instance : static_cast<const RE::TESObjectWEAP*>(a_gun.object)->weaponData;

		Tracker::Gun gun;
		gun.weapon = a_gun.object->GetFormID();
		gun.ammo = ammo->GetFormID();
		gun.capacity = data.ammoCapacity;
		gun.loaded = a_player.GetCurrentAmmoCount(GunIndex());
		gun.carried = a_player.GetInventoryObjectCount(ammo);
		if (data.ammo) {
			gun.standard = data.ammo->GetFormID();
			for (const auto type : TypesOf(gun.standard)) {
				const auto other = type != gun.ammo ? RE::TESForm::GetFormByID<RE::TESAmmo>(type) : nullptr;
				if (other) {
					gun.others[type] = a_player.GetInventoryObjectCount(other);
				}
			}
		}
		if (gun.capacity > 1 && !data.flags.any(RE::WEAPON_FLAGS::kChargingReload) && !IsLoose(gun.weapon, gun.capacity)) {
			std::array<Tracker::ID, 80> loads{};  // more than any rig has
			const auto fromRig = rigLoads     ? rigLoads(gun.weapon, gun.capacity, loads.data(), static_cast<std::uint32_t>(loads.size())) :
			                     rigMagazines ? rigMagazines(gun.weapon, gun.capacity) : -1;
			const std::scoped_lock lock{ mutex };
			gun.spares = settings.magazines == 0 ? 0 :  // tracking is off
			             fromRig >= 0           ? static_cast<std::size_t>(fromRig) :
			             gun.capacity > LARGE_MAGAZINE ? settings.largeMagazines : settings.magazines;
			gun.plan.assign(loads.begin(), loads.begin() + std::clamp<std::ptrdiff_t>(fromRig, 0, loads.size()));
		}
		return gun;
	}

	std::optional<Tracker::Gun> DescribeEquipped(RE::PlayerCharacter& a_player)
	{
		const auto gun = EquippedGun(a_player);
		return gun ? Describe(a_player, *gun) : std::nullopt;
	}

	std::string ToText(const Tracker::Pouch& a_pouch)
	{
		std::string text;
		for (const auto& [ammo, rounds] : a_pouch) {
			text += std::format("{}{} of {:08X}", text.empty() ? "" : ", ", rounds, ammo);
		}
		return text.empty() ? "none" : text;
	}

	Counter Count(const std::optional<Tracker::Gun>& a_gun)
	{
		Counter result;
		if (a_gun && settings.showMagazines && settings.showIcons && a_gun->spares <= Icons::MOST) {
			result.slots = tracker.Slots(*a_gun);
			if (result.slots > 0) {
				const auto next = tracker.Next(*a_gun);
				for (const auto& [ammo, rounds] : tracker.Spares(*a_gun)) {
					result.magazines.push_back({ static_cast<double>(rounds) / a_gun->capacity, ammo != next });
				}
			}
		}
		return result;
	}

	// One line for each gun or ammo type taken in hand, to compare with what the counter showed.
	void LogGun(const std::optional<Tracker::Gun>& a_gun)
	{
		static std::pair<Tracker::ID, Tracker::ID> last;
		const auto                                 now = a_gun ? std::pair{ a_gun->weapon, a_gun->ammo } : std::pair{ Tracker::ID{ 0 }, Tracker::ID{ 0 } };
		if (std::exchange(last, now) == now) {
			return;
		}
		if (a_gun) {
			REX::INFO("in hand: gun {:08X}, ammo {:08X}, {} carried, {} magazines shown", a_gun->weapon, a_gun->ammo, a_gun->carried, counter.slots);
		} else {
			REX::INFO("in hand: no gun, or no ammo for it");
		}
	}

	// The game's own automatic reload is taken out, see NoAutomaticReload. This brings it back as a setting: the same
	// action, so the reload runs through all the hooks below like one from the key.
	void ReloadIfEmpty(RE::PlayerCharacter& a_player, float a_seconds)
	{
		{
			const std::scoped_lock lock{ mutex };
			if (!settings.autoReload || pending.slow.Active()) {
				return;
			}
		}

		std::optional<AutoReload::Gun> gun;
		const auto                     equipped = EquippedGun(a_player);
		const auto                     ammo = equipped ? a_player.GetCurrentAmmo(GunIndex()) : nullptr;
		if (ammo) {
			const auto  instance = static_cast<const RE::TESObjectWEAP::InstanceData*>(equipped->instanceData.get());
			const auto& data = instance ? *instance : static_cast<const RE::TESObjectWEAP*>(equipped->object)->weaponData;
			// A crank gun such as the laser musket is empty until it is cranked. The game leaves those out too.
			if (!data.flags.any(RE::WEAPON_FLAGS::kChargingReload)) {
				gun = { equipped->object->GetFormID(), ammo->GetFormID(), a_player.GetCurrentAmmoCount(GunIndex()),
					static_cast<std::uint32_t>(a_player.GetInventoryObjectCount(ammo)) };
			}
		}

		const auto ui = RE::UI::GetSingleton();
		const bool ready = a_player.weaponState == RE::WEAPON_STATE::kDrawn && a_player.gunState != RE::GUN_STATE::kReloading &&
		                   ui && !ui->GetMenuOpen("VATSMenu");
		const auto controls = RE::PlayerControls::GetSingleton();
		{
			const std::scoped_lock lock{ mutex };
			if (!pending.automatic.Update(gun, ready, a_seconds) || !controls) {
				return;
			}
		}
		reloadAsked = true;
		const bool started = controls->DoAction(RE::DEFAULT_OBJECT::kActionReload, RE::ActionInput::ACTIONPRIORITY::kTry);
		reloadAsked = false;
		if (started) {
			const std::scoped_lock lock{ mutex };
			pending.automatic.Started();
			REX::INFO("gun {:08X} is empty and reloads by itself, {} rounds carried", gun->weapon, gun->carried);
		}
	}

	// Lowers the gun, raises it and starts the reload, each at its time.
	void ContinueSlowReload(RE::PlayerCharacter& a_player, float a_seconds)
	{
		using Do = SlowReload::Do;
		using Hands = SlowReload::Hands;

		const auto                       equipped = EquippedGun(a_player);
		const std::optional<Tracker::ID> weapon = equipped ? std::optional{ equipped->object->GetFormID() } : std::nullopt;
		const bool                       reloading = a_player.gunState == RE::GUN_STATE::kReloading;
		const auto                       hands = a_player.weaponState == RE::WEAPON_STATE::kSheathed ? Hands::kDown :
		                                         a_player.weaponState == RE::WEAPON_STATE::kDrawn    ? Hands::kUp :
		                                                                                               Hands::kMoving;
		const bool                       empty = a_player.GetCurrentAmmoCount(GunIndex()) == 0;

		Do next = Do::kNothing;
		{
			const std::scoped_lock lock{ mutex };
			const char* stopped = nullptr;
			pending.slow.Watch(weapon, empty, reloading, a_seconds);
			if (pending.slow.Active() && a_player.GetSitSleepState() != RE::SIT_SLEEP_STATE::kNormal) {
				stopped = "using furniture";
				pending.slow.Stop();  // at a terminal, a workbench or in a bed the gun stays away
			}
			next = pending.slow.Update(weapon, hands, reloading, a_seconds, &stopped);
			if (stopped) {
				REX::INFO("slow reload stopped: {}", stopped);
			}
		}
		switch (next) {
		case Do::kLower:
			a_player.DrawWeaponMagicHands(false);
			break;
		case Do::kRaise:
			a_player.DrawWeaponMagicHands(true);
			break;
		case Do::kReload:
			if (const auto gun = DescribeEquipped(a_player); gun && loadAmmo) {
				Tracker::ID ammo;
				{
					const std::scoped_lock lock{ mutex };
					ammo = tracker.Next(*gun);
				}
				if (ammo != gun->ammo) {
					REX::INFO("the gun is up again, reload with ammo {:08X} {}", ammo, loadAmmo(ammo) ? "starts" : "refused");
					break;
				}
			}
			if (const auto controls = RE::PlayerControls::GetSingleton()) {
				const bool started = controls->DoAction(RE::DEFAULT_OBJECT::kActionReload, RE::ActionInput::ACTIONPRIORITY::kTry);
				REX::INFO("the gun is up again, reload {}", started ? "starts" : "refused");
			}
			break;
		default:
			break;
		}
	}

	// Not in the middle of the game's own question whether it may reload. Needs the mutex.
	void RequestSwitch(Tracker::ID a_ammo)
	{
		pending.swap = a_ammo;
		pending.swapSeconds = SWITCH_SECONDS;
	}

	// The magazine that goes in next has other ammo: Ammo Switch changes it and starts the reload. The old magazine becomes a
	// spare when the tracker sees the new ammo.
	void ContinueSwitch(RE::PlayerCharacter& a_player, float a_seconds)
	{
		Tracker::ID ammo;
		bool expired;
		{
			const std::scoped_lock lock{ mutex };
			ammo = pending.swap;
			pending.swapSeconds -= a_seconds;
			expired = pending.swapSeconds <= 0.0f;
			if (expired) {
				pending.swap = 0;
			}
		}
		if (ammo == 0 || !loadAmmo || a_player.weaponState != RE::WEAPON_STATE::kDrawn || a_player.gunState == RE::GUN_STATE::kReloading) {
			if (ammo && expired) {
				REX::INFO("reload ammo change expired: {}, weapon state {}, gun state {}", loadAmmo ? "gun busy" : "no Ammo Switch",
					static_cast<std::uint32_t>(a_player.weaponState), static_cast<std::uint32_t>(a_player.gunState));
			}
			return;
		}
		const auto gun = DescribeEquipped(a_player);
		const bool available = gun && gun->ammo != ammo && gun->others.contains(ammo);
		const bool done = !available || loadAmmo(ammo);
		if (!done && expired) {
			REX::INFO("reload ammo change expired: Ammo Switch declined {:08X}", ammo);
		}
		if (done) {
			const std::scoped_lock lock{ mutex };
			pending.swap = 0;
			if (!available) {
				REX::INFO("reload ammo change ended: {}", !gun ? "no gun" : gun->ammo == ammo ? "already selected" : "ammo unavailable");
			} else {
				REX::INFO("gun {:08X} changes from ammo {:08X} to {:08X}, {} rounds left in the old magazine", gun->weapon, gun->ammo, ammo, gun->loaded);
			}
		}
	}

	// A reload is allowed only if more ammo is carried than loaded. Answering 0 refuses it.
	struct ReloadCheck
	{
		static std::uint32_t Hook(RE::TESObjectREFR* a_owner, const RE::TESBoundObject* a_ammo)
		{
			const auto player = RE::PlayerCharacter::GetSingleton();
			if (player && a_owner == player && !loading) {
				if (reloadAsked) {
					pending.checked = true;
				}
				if (const auto gun = DescribeEquipped(*player)) {
					if (!Allows(*gun)) {
						if (reloadAsked) {
							pending.refused = true;
							const std::scoped_lock lock{ mutex };
							pending.reload.Stop();
						}
						return 0;
					}
				}
			}
			const auto count = original(a_owner, a_ammo);
			if (reloadAsked && player && a_owner == player && !loading) {
				if (count <= player->GetCurrentAmmoCount(GunIndex())) {
					pending.refused = true;
					const std::scoped_lock lock{ mutex };
					pending.reload.Stop();
				}
				REX::INFO("reload ammo check returned {}", count);
			}
			return count;
		}

		enum class Answer
		{
			kYes,
			kRefused,
			kRefusedText,  // the first time after the game starts, or without icons that could show it
			kSlow,
			kSwitch  // the ammo changes first, see ContinueSwitch
		};

		// Whether the magazines let this reload go ahead, telling the player why if not.
		static bool Allows(const Tracker::Gun& a_gun)
		{
			switch (Ask(a_gun)) {
			case Answer::kRefusedText:
				RE::SendHUDMessage::ShowHUDMessage("No spare magazine is fuller than this one.", nullptr, true, false);
				return false;
			case Answer::kRefused:
			case Answer::kSwitch:
				return false;
			case Answer::kSlow:
				RE::SendHUDMessage::ShowHUDMessage("No magazine left. Loading loose rounds.", nullptr, true, false);
				return false;
			default:
				return true;
			}
		}

		static Answer Ask(const Tracker::Gun& a_gun)
		{
			const std::scoped_lock lock{ mutex };
			const auto             step = tracker.Decide(a_gun);
			const bool             other = step.ammo != a_gun.ammo;
			const bool             wanted = reloadAsked && (other || (a_gun.loaded < a_gun.capacity && a_gun.carried > a_gun.loaded));
			if (step.kind == Tracker::Step::Kind::kRefuse) {
				if (wanted) {
					pending.refusal = { static_cast<double>(a_gun.loaded) / a_gun.capacity };
					pending.refusalSeconds = REFUSAL_SECONDS;
					REX::INFO("reload refused: {} loaded, spares {}", a_gun.loaded, ToText(tracker.Spares(a_gun)));
					static bool told = false;
					if (Icons::NeedsText(std::exchange(told, true), counter.slots, iconsVisible)) {
						return Answer::kRefusedText;
					}
				}
				if (!wanted && reloadAsked) {
					REX::INFO("no spare swap or cue: {}/{} loaded, {} carried", a_gun.loaded, a_gun.capacity, a_gun.carried);
				}
				return Answer::kRefused;
			}
			if (wanted && settings.slowReload > 1.0f && step.kind == Tracker::Step::Kind::kLoose) {
				// Not now: the gun goes down first, and the reload is asked for again when it is up.
				if (!pending.slow.Active()) {
					pending.slow.Start(a_gun.weapon, a_gun.loaded == 0, settings.slowReload);
					REX::INFO("gun {:08X} has no spare magazine, so it goes down for {:.1f} seconds", a_gun.weapon, pending.slow.Pause());
				}
				return Answer::kSlow;
			}
			if (other) {
				if (reloadAsked) {
					RequestSwitch(step.ammo);
				}
				return Answer::kSwitch;
			}
			return Answer::kYes;
		}

		static inline std::uint32_t (*original)(RE::TESObjectREFR*, const RE::TESBoundObject*){ nullptr };
	};

	// The reload key did nothing although the gun could be reloaded. See StuckReload.h.
	void ContinueStuckReload(RE::PlayerCharacter& a_player, float a_seconds)
	{
		const auto gun = DescribeEquipped(a_player);
		const auto ui = RE::UI::GetSingleton();
		const auto state = a_player.gunState;
		// At rest: not blocked by a wall, firing or already reloading. kThrowing is in fact the ready pose.
		const bool rest = state == RE::GUN_STATE::kDrawn || state == RE::GUN_STATE::kRelaxed || state == RE::GUN_STATE::kAlert ||
		                  state == RE::GUN_STATE::kThrowing || state == RE::GUN_STATE::kSighted;
		const char* blocked = !gun                                                        ? "no trackable gun" :
		                      !rest                                                       ? "gun not at rest" :
		                      gun->loaded >= gun->capacity                                ? "already full" :
		                      gun->carried <= gun->loaded                                 ? "no reserve" :
		                      a_player.weaponState != RE::WEAPON_STATE::kDrawn             ? "not drawn" :
		                      a_player.GetSitSleepState() != RE::SIT_SLEEP_STATE::kNormal ? "using furniture" :
		                      !ui                                                         ? "no UI" :
		                      ui->GetMenuOpen("VATSMenu")                                 ? "VATS" :
		                                                                                    nullptr;

		StuckReload::Do next;
		{
			const std::scoped_lock lock{ mutex };
			const auto target = pending.reload.Target();
			const auto weapon = gun ? std::optional{ gun->weapon } : std::nullopt;
			if (!blocked && pending.slow.Active()) {
				blocked = "slow reload active";
			}
			if (pending.slow.Active() || pending.swap || (gun && (gun->loaded >= gun->capacity || gun->carried <= gun->loaded))) {
				pending.reload.Stop();
			}
			next = pending.reload.Tick(weapon, gun ? gun->loaded : 0, !blocked, state == RE::GUN_STATE::kReloading, a_seconds);
			if (target && !pending.reload.Target() && next == StuckReload::Do::kNothing && state != RE::GUN_STATE::kReloading) {
				REX::INFO("reload retry stopped: {} (gun state {}, weapon state {})",
					target != weapon ? "weapon changed or lost" : blocked ? blocked : "round count changed or tap expired", static_cast<std::uint32_t>(state), static_cast<std::uint32_t>(a_player.weaponState));
			}
		}
		const auto controls = RE::PlayerControls::GetSingleton();
		if (next == StuckReload::Do::kAsk && !controls) {
			REX::INFO("reload retry skipped: player controls unavailable");
		}
		if (next == StuckReload::Do::kAsk && controls) {
			reloadAsked = true;
			// Asked here first: the game may not get as far as asking, and a refused or slow reload has to stay one.
			if (ReloadCheck::Allows(*gun)) {
				const bool started = controls->DoAction(RE::DEFAULT_OBJECT::kActionReload, RE::ActionInput::ACTIONPRIORITY::kTry);
				if (started) {
					const std::scoped_lock lock{ mutex };
					pending.reload.Stop();
				}
				REX::INFO("reload retry, gun state {}, asked again: {}", static_cast<std::uint32_t>(state), started ? "starts" : "refused");
			} else {
				const std::scoped_lock lock{ mutex };
				pending.reload.Stop();
			}
			reloadAsked = false;
		} else if (next == StuckReload::Do::kSend) {
			const bool accepted = a_player.NotifyAnimationGraphImpl(RE::BSFixedString{ "reloadStart" });
			REX::INFO("still no reload, gun state {}, so the animation is told to start one: {}", static_cast<std::uint32_t>(state),
				accepted ? "accepted" : "refused");
		}
	}

	// The reload key did nothing although it should have drawn the gun. The game is asked the way the key asks, never
	// forced, so it can still say no.
	void ContinueStuckDraw(RE::PlayerCharacter& a_player, float a_seconds)
	{
		const auto gun = EquippedGun(a_player);
		const auto ui = RE::UI::GetSingleton();
		const auto input = RE::BSInputEnableManager::GetSingleton();
		// A scene that takes the weapons away turns the fighting controls off.
		const bool wanted = gun && a_player.GetSitSleepState() == RE::SIT_SLEEP_STATE::kNormal && ui && !ui->GetMenuOpen("DialogueMenu") &&
		                    !ui->GetMenuOpen("VATSMenu") && input && input->cachedInputUserEventsFlags.all(RE::UserEvents::USER_EVENT_FLAG::kFighting);

		StuckReload::Do next;
		{
			const std::scoped_lock lock{ mutex };
			next = pending.draw.Update(gun ? std::optional{ gun->object->GetFormID() } : std::nullopt, wanted,
				a_player.weaponState != RE::WEAPON_STATE::kSheathed, a_seconds);
			if (next == StuckReload::Do::kAsk) {
				pending.draw.Stop();  // once only
			}
		}
		if (const auto controls = RE::PlayerControls::GetSingleton(); next == StuckReload::Do::kAsk && controls) {
			const bool started = controls->DoAction(RE::DEFAULT_OBJECT::kActionDraw, RE::ActionInput::ACTIONPRIORITY::kTry);
			REX::INFO("the game dropped the key that draws the gun, asked again: {}", started ? "draws" : "refused");
		}
	}

	// What a crank gun can hold with the ammo carried.
	std::uint32_t CrankLimit(RE::PlayerCharacter& a_player, const RE::BGSObjectInstance& a_gun)
	{
		const auto  instance = static_cast<const RE::TESObjectWEAP::InstanceData*>(a_gun.instanceData.get());
		const auto& data = instance ? *instance : static_cast<const RE::TESObjectWEAP*>(a_gun.object)->weaponData;
		const auto  ammo = a_player.GetCurrentAmmo(GunIndex());
		return ammo ? std::min<std::uint32_t>(data.ammoCapacity, a_player.GetInventoryObjectCount(ammo)) : data.ammoCapacity;
	}

	void WatchCranks(RE::PlayerCharacter& a_player, float a_seconds)
	{
		const auto gun = EquippedGun(a_player);
		const bool cranked = gun && Cranked(*gun);
		const auto loaded = cranked ? a_player.GetCurrentAmmoCount(GunIndex()) : 0;
		const std::scoped_lock lock{ mutex };
		pending.cranks.Update(cranked ? std::optional{ gun->object->GetFormID() } : std::nullopt,
			loaded, a_player.gunState == RE::GUN_STATE::kReloading, a_seconds);
	}

	// Runs on a worker thread each frame the game isn't paused.
	struct PlayerUpdate
	{
		static void Hook(RE::PlayerCharacter* a_player, float a_delta)
		{
			original(a_player, a_delta);
			GameThread::Check("player update");
			if (loading) {
				return;
			}
			ContinueSlowReload(*a_player, a_delta);
			ContinueSwitch(*a_player, a_delta);
			ContinueStuckReload(*a_player, a_delta);
			ContinueStuckDraw(*a_player, a_delta);
			WatchCranks(*a_player, a_delta);
			ReloadIfEmpty(*a_player, a_delta);  // before the lock, because a reload comes back through the hooks

			auto       gun = DescribeEquipped(*a_player);
			const bool inCombat = a_player->IsInCombat();
			if (refreshSlots) {
				bool needed;
				{
					const std::scoped_lock lock{ mutex };
					needed = tracker.NeedsRig(gun, inCombat);
				}
				if (needed) {
					refreshSlots(a_player);
					gun = DescribeEquipped(*a_player);
				}
			}

			const std::scoped_lock lock{ mutex };
			switch (tracker.Update(gun, inCombat, a_delta)) {
			case Tracker::Change::kStarted:
				REX::INFO("tracking starts, {}", inCombat ? "in combat" : "shot fired");
				if (gun && gun->spares > 0) {
					REX::INFO("gun {:08X}, ammo {:08X}: {} loaded, spares {}", gun->weapon, gun->ammo, gun->loaded, ToText(tracker.Spares(*gun)));
				}
				break;
			case Tracker::Change::kEnded:
				REX::INFO("peace, magazines are topped up");
				break;
			default:
				break;
			}
			counter = Count(gun);
			LogGun(gun);
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// The animation event at the end of a reload. Every actor passes through here.
	struct ReloadComplete
	{
		static bool Hook(void* a_handler, RE::Actor* a_actor, const RE::BSFixedString& a_event)
		{
			const bool before = std::exchange(reloadFinished, true);
			const bool result = original(a_handler, a_actor, a_event);
			reloadFinished = before;
			return result;
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};

	// Fills the player's gun, after a reload and when it is drawn. The game can already cap how many
	// rounds go in, which it uses for guns on a quick key.
	struct FillGun
	{
		static bool Hook(RE::PlayerCharacter* a_player, const RE::BGSObjectInstance& a_weapon, std::uint32_t a_equipIndex)
		{
			if (!loading && a_equipIndex == GunIndex().index) {
				if (const auto gun = Describe(*a_player, a_weapon)) {
					const std::scoped_lock lock{ mutex };
					if (reloadFinished) {
						pending.reload.Stop();
						pending.slow.Finished();
					}
					const auto             rounds = reloadFinished ? tracker.Reload(*gun) : tracker.Draw(gun->weapon, gun->ammo);
					if (rounds) {
						a_player->equippingAmmoCount = static_cast<std::int32_t>(*rounds);
					}
					if (tracker.GetState().tracking) {
						REX::INFO("gun {:08X}, ammo {:08X} {}: {} loaded before, {} now, spares {}", gun->weapon, gun->ammo,
							reloadFinished ? "reloaded" : "drawn", gun->loaded, rounds ? std::to_string(*rounds) : "filled by the game",
							gun->spares > 0 ? ToText(tracker.Spares(*gun)) : "not used");
					}
				}
			}
			return original(a_player, a_weapon, a_equipIndex);
		}

		static inline REL::Relocation<decltype(&Hook)> original;
	};
	static_assert(offsetof(RE::PlayerCharacter, equippingAmmoCount) == 0xD88);

	// The reload key. Held down, it puts the gun away.
	struct ReloadKey
	{
		static void Hook(RE::ReadyWeaponHandler* a_handler, const RE::ButtonEvent* a_event)
		{
			if (loading) {
				if (a_event && a_event->value == 0.0f) {
					REX::INFO("reload key passed through during loading, no magazine check or retry");
				}
				return original(a_handler, a_event);
			}
			{
				const std::scoped_lock lock{ mutex };
				if (pending.slow.Lowered()) {
					if (a_event && a_event->value == 0.0f) {
						REX::INFO("reload key ignored: gun lowered for loose rounds");
					}
					a_handler->actionTaken = false;
					return;  // it would bring the gun up without a reload. The trigger still does
				}
			}
			if (a_event && a_event->value != 0.0f && a_event->heldDownSecs == 0.0f) {
				{
					const std::scoped_lock lock{ mutex };
					pending.reload.Stop();
				}
				pending.refused = false;
				pending.checked = false;
				// A press that draws the gun asks for no reload, so it isn't a dropped one.
				const auto player = RE::PlayerCharacter::GetSingleton();
				pending.pressedDrawn = player && player->weaponState == RE::WEAPON_STATE::kDrawn && player->gunState != RE::GUN_STATE::kReloading;
				pending.pressedSheathed = player && player->weaponState == RE::WEAPON_STATE::kSheathed;
			}
			// The whole press is held back, so that the game never sees half of one.
			if (const auto player = RE::PlayerCharacter::GetSingleton(); player && a_event && a_event->value != 0.0f && a_event->heldDownSecs == 0.0f) {
				const auto gun = EquippedGun(*player);
				pending.heldBack = false;
				if (gun && Cranked(*gun) && player->weaponState == RE::WEAPON_STATE::kDrawn) {
					const auto loaded = player->GetCurrentAmmoCount(GunIndex());
					const auto limit = CrankLimit(*player, *gun);
					const std::scoped_lock lock{ mutex };
					pending.heldBack = !pending.cranks.Press(loaded, limit, player->gunState == RE::GUN_STATE::kReloading);
				}
				if (pending.heldBack) {
					REX::INFO("reload key held back: the crank under way fills the gun");
				}
			}
			if (pending.heldBack) {
				a_handler->actionTaken = false;
				return;
			}
			const bool before = std::exchange(reloadAsked, true);
			original(a_handler, a_event);
			reloadAsked = before;
			if (const auto player = RE::PlayerCharacter::GetSingleton(); player && a_event && a_event->value == 0.0f) {
				REX::INFO("reload key let go after {:.2f} s: {} loaded, gun state {}, weapon state {}", a_event->heldDownSecs,
					player->GetCurrentAmmoCount(GunIndex()), static_cast<std::uint32_t>(player->gunState), static_cast<std::uint32_t>(player->weaponState));
				if (a_event->heldDownSecs < SHORT_PRESS_SECONDS && player->gunState != RE::GUN_STATE::kReloading) {
					TraceRelease(*player);
				}
				if (const auto gun = EquippedGun(*player); gun && pending.pressedDrawn && !pending.refused && !Cranked(*gun) &&
					a_event->heldDownSecs < SHORT_PRESS_SECONDS && player->gunState != RE::GUN_STATE::kReloading) {
					const auto             now = Describe(*player, *gun);
					const std::scoped_lock lock{ mutex };
					const auto             step = now ? tracker.Decide(*now) : Tracker::Step{};
					if (!pending.checked && now && now->loaded >= now->capacity && step.kind == Tracker::Step::Kind::kSwitch) {
						RequestSwitch(step.ammo);  // the game doesn't even ask when the magazine is full
					} else if (settings.fixStuckReload && now && StuckReload::Eligible(now->loaded, now->capacity, now->carried, pending.refused) &&
					           !pending.slow.Active() && !pending.swap && (!pending.checked || step.kind == Tracker::Step::Kind::kReload || step.kind == Tracker::Step::Kind::kLoose)) {
						pending.reload.Remember(now->weapon, now->loaded, pending.checked);
					}
				}
				// A short press with the gun holstered draws it. A long one is meant to holster, so it never does.
				if (const auto gun = EquippedGun(*player);
					gun && pending.pressedSheathed && a_event->heldDownSecs < SHORT_PRESS_SECONDS && player->weaponState == RE::WEAPON_STATE::kSheathed) {
					const std::scoped_lock lock{ mutex };
					if (settings.fixStuckReload) {
						pending.draw.Dropped(gun->object->GetFormID());
					}
				}
			}
		}

		static inline REL::Relocation<decltype(&Hook)> original;
		static constexpr float                         SHORT_PRESS_SECONDS{ 0.3f };

		static void TraceRelease(RE::PlayerCharacter& a_player)
		{
			if (!pending.pressedDrawn) {
				REX::INFO("reload key: {}", pending.pressedSheathed ? "draw requested" : "weapon not fully drawn at press");
				return;
			}
			const auto equipped = EquippedGun(a_player);
			const auto now = equipped ? Describe(a_player, *equipped) : std::nullopt;
			if (!now) {
				REX::INFO("reload key: no trackable gun or ammo");
				return;
			}
			const bool crank = Cranked(*equipped);
			const bool checked = pending.checked;
			const std::scoped_lock lock{ mutex };
			const auto step = tracker.Decide(*now);
			const auto reason = crank                 ? "crank handled by game" :
			                    pending.slow.Active() ? "slow reload active" :
			                    pending.swap          ? "ammo change pending" :
			                                            ReloadTrace::AtRelease(*now, step.kind, checked, settings.fixStuckReload);
			REX::INFO("reload key: {} (gun {:08X}, {}/{} loaded, {} carried, spares {}, ammo check {})",
				reason, now->weapon, now->loaded, now->capacity, now->carried, ToText(tracker.Spares(*now)), checked);
		}
	};

	// The ammo counter shows carried minus loaded rounds as the reserve. This makes that the number of
	// spare magazines.
	struct ReserveCount
	{
		static std::uint32_t Hook(RE::TESObjectREFR* a_owner, const RE::TESBoundObject* a_ammo)
		{
			const auto player = RE::PlayerCharacter::GetSingleton();
			if (player && a_owner == player && !loading) {
				if (const auto gun = DescribeEquipped(*player); gun && gun->spares > 0) {
					const std::scoped_lock lock{ mutex };
					if (settings.showMagazines) {
						return gun->loaded + static_cast<std::uint32_t>(tracker.Spares(*gun).size());
					}
				}
			}
			return original(a_owner, a_ammo);
		}

		static inline std::uint32_t (*original)(RE::TESObjectREFR*, const RE::TESBoundObject*){ nullptr };
	};

	// Magazine icons in place of the reserve number. The interface file stays as it is, whoever made it.
	namespace Hud
	{
		// Runs each time the HUD updates, on the thread that may touch it.
		// Check the previous drawing before we might create a sprite. HUD may run after us
		// and hide it by setting alpha to zero. Missing or unknown means use text.
		bool Visible(const RE::HUDMenu& a_menu)
		{
			const auto clip = AmmoCounter::Find(a_menu);
			AmmoCounter::Value sprite, visible, alpha;
			return clip && clip->IsObject() && clip->GetMember("ironManMagazines", &sprite) && sprite.IsObject() &&
			       sprite.GetMember("visible", &visible) && visible.IsBoolean() && visible.GetBoolean() &&
			       sprite.GetMember("alpha", &alpha) && alpha.IsNumber() && alpha.GetNumber() > 0.0;
		}

		struct AdvanceMovie
		{
			static void Hook(RE::HUDMenu* a_menu, float a_seconds, std::uint64_t a_time)
			{
				original(a_menu, a_seconds, a_time);

				static const AmmoCounter::Drawing    drawing{ "ironManMagazines", "ReserveCount_tf" };
				static AmmoCounter::Refresh<Counter> refresh;

				const bool visible = Visible(*a_menu);
				Counter wanted;
				{
					const std::scoped_lock lock{ mutex };
					iconsVisible = visible;
					wanted = counter;
					if (pending.refusalSeconds > 0.0f) {
						pending.refusalSeconds -= a_seconds;
						wanted.refusal = { pending.refusal.level, static_cast<int>(pending.refusalSeconds / BLINK_SECONDS) % 2 == 1 };
					}
				}
				refresh.Update(*a_menu, a_seconds, wanted, [&](bool a_redraw) {
					return drawing.Show(*a_menu, Icons::Draw(wanted.magazines, wanted.slots, wanted.refusal), a_redraw, true);
				});
			}

			static inline REL::Relocation<decltype(&Hook)> original;
		};
	}

	template <class F>
	bool HookCall(REL::ID a_function, std::ptrdiff_t a_offset, F* a_hook, F*& a_original)
	{
		const auto call = a_function.address() + a_offset;
		if (*reinterpret_cast<const std::uint8_t*>(call) != 0xE8) {
			REX::ERROR("no call at {:X}", call);
			return false;
		}
		a_original = reinterpret_cast<F*>(REL::GetTrampoline().write_call<5>(call, a_hook));
		return true;
	}

	// The game starts a reload by itself in three places, all for the player only: when the trigger is pulled on an empty
	// gun, after the last round is fired, and when VATS ends. NPCs have code of their own.
	namespace NoAutomaticReload
	{
		constexpr REL::ID DO_ACTION{ 818081 };  // PlayerControls::DoAction

		// Pulling the trigger does nothing, without a sound.
		struct EmptyTrigger
		{
			static bool Hook(RE::PlayerControls*, RE::BGSAction*, std::uint32_t) { return false; }
		};

		struct EndOfVATS
		{
			static bool Hook(RE::PlayerControls*, RE::BGSAction*, std::uint32_t) { return false; }
		};

		template <class H>
		bool Replace(REL::ID a_function, std::ptrdiff_t a_offset)
		{
			const auto   call = a_function.address() + a_offset;
			std::int32_t distance = 0;
			std::memcpy(&distance, reinterpret_cast<const void*>(call + 1), sizeof(distance));
			if (*reinterpret_cast<const std::uint8_t*>(call) != 0xE8 || call + 5 + distance != DO_ACTION.address()) {
				return false;
			}
			REL::GetTrampoline().write_call<5>(call, H::Hook);
			return true;
		}

		// Turns a jump past the reload into one that is always taken.
		bool SkipAfterLastRound()
		{
			constexpr std::array<std::uint8_t, 6> EXPECTED{ 0x0F, 0x84, 0xCE, 0x00, 0x00, 0x00 };
			constexpr std::array<std::uint8_t, 2> JUMP{ 0x90, 0xE9 };

			const auto branch = REL::ID(902833).address() + 0x206;
			if (std::memcmp(reinterpret_cast<const void*>(branch), EXPECTED.data(), EXPECTED.size()) != 0) {
				return false;
			}
			REL::WriteSafe(branch, JUMP.data(), JUMP.size());
			return true;
		}

		void Install()
		{
			const bool trigger = Replace<EmptyTrigger>(DO_ACTION, 0x40A);
			const bool lastRound = SkipAfterLastRound();
			const bool vats = Replace<EndOfVATS>(REL::ID(833839), 0x165);
			if (trigger && lastRound && vats) {
				REX::INFO("the game no longer reloads an empty gun by itself");
			} else {
				REX::WARN("another plugin may already stop the game's own reload: empty trigger {}, last round {}, end of VATS {}", trigger, lastRound, vats);
			}
		}
	}

	void LoadLooseGuns()
	{
		std::ifstream file{ LOOSE_GUNS_FILE };
		if (!file) {
			REX::ERROR("{} is missing, so shotguns and revolvers get magazines too", LOOSE_GUNS_FILE);
			return;
		}
		const auto  data = RE::TESDataHandler::GetSingleton();
		std::size_t missing = 0;
		for (std::string line; std::getline(file, line);) {
			const auto first = line.find('|');
			if (line.starts_with('#') || first == std::string::npos) {
				continue;
			}
			RE::TESFormID formID = 0;
			std::from_chars(line.data() + first + 1, line.data() + line.size(), formID, 16);
			const auto gun = data ? data->LookupForm<RE::TESObjectWEAP>(formID, line.substr(0, first)) : nullptr;
			if (gun) {
				looseGuns.insert_or_assign(gun->GetFormID(), Tracker::LooseUpTo(line));
			} else {
				++missing;
			}
		}
		REX::INFO("{} guns reload from loose ammo, {} not in this game", looseGuns.size(), missing);
	}

	void LoadSettings()
	{
		const std::scoped_lock lock{ mutex };
		settings.Load();
		tracker.peaceSeconds = settings.peaceSeconds;
	}

	// Observe gameplay keys without consuming them, like Shell Reload's StopKeys.
	class CancelTap : public RE::PlayerInputHandler
	{
	public:
		using RE::PlayerInputHandler::PlayerInputHandler;

		bool ShouldHandleEvent(const RE::InputEvent* a_event) override
		{
			return a_event && *a_event->eventType == RE::INPUT_EVENT_TYPE::kButton;
		}

		void OnButtonEvent(const RE::ButtonEvent* a_event) override
		{
			if (a_event && a_event->QJustPressed()) {
				const std::string_view key{ a_event->QUserEvent().c_str() };
				if (key == "Sprint" || key == "PrimaryAttack") {
					const std::scoped_lock lock{ mutex };
					pending.reload.Stop();
					pending.pressedDrawn = false;
				}
			}
		}
	};

	// MCM opens from the pause menu and saves each change right away.
	class MenuSink : public RE::BSTEventSink<RE::MenuOpenCloseEvent>
	{
		RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent& a_event, RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override
		{
			if (a_event.opening) {
				const std::scoped_lock lock{ mutex };
				pending.reload.Stop();
				pending.pressedDrawn = false;
			}
			if (!a_event.opening && a_event.menuName == std::string_view{ "PauseMenu" }) {
				GameThread::AddTask("settings", [] {
					const std::scoped_lock lock{ mutex };
					settings.LoadMenu();
				});
			}
			return RE::BSEventNotifyControl::kContinue;
		}
	};

	// A fight can be saved and loaded, so its magazines are too. Without this, loading would top them up.
	namespace Save
	{
		constexpr std::uint32_t RECORD{ 'MAGS' };
		constexpr std::uint32_t VERSION{ 2 };  // 2 has the ammo of each magazine
		constexpr std::uint32_t MAX_ENTRIES{ 10000 };  // more means the data is broken

		void Write(const F4SE::SerializationInterface* a_save)
		{
			const std::scoped_lock lock{ mutex };
			const auto&            state = tracker.GetState();
			if (!state.tracking) {
				return;
			}
			if (!a_save->OpenRecord(RECORD, VERSION)) {
				REX::ERROR("could not save the magazines");
				return;
			}
			const auto write = [&](std::size_t a_value) { a_save->WriteRecordData(static_cast<std::uint32_t>(a_value)); };
			write(state.loaded.size());
			for (const auto& [weapon, loaded] : state.loaded) {
				write(weapon);
				write(loaded.ammo);
				write(loaded.rounds);
			}
			write(state.pouches.size());
			for (const auto& [weapon, pouch] : state.pouches) {
				write(weapon);
				write(pouch.size());
				for (const auto& magazine : pouch) {
					write(magazine.ammo);
					write(magazine.rounds);
				}
			}
		}

		void Read(const F4SE::SerializationInterface* a_save)
		{
			Tracker::State state;
			std::uint32_t  type = 0, version = 0, length = 0;
			while (a_save->GetNextRecordInfo(type, version, length)) {
				if (type != RECORD || version < 1 || version > VERSION) {
					continue;
				}
				bool       ok = true;
				const auto read = [&]() {
					std::uint32_t value = 0;
					ok = ok && a_save->ReadRecordData(value) == sizeof(value);
					return ok ? value : 0;
				};
				const auto readCount = [&]() {
					const auto count = read();
					ok = ok && count <= MAX_ENTRIES;
					return ok ? count : 0;
				};
				// The load order may have changed since the save. 0 if the form is gone.
				const auto readForm = [&]() { return a_save->ResolveFormID(read()).value_or(0); };

				for (auto count = readCount(); ok && count > 0; --count) {
					const auto      weapon = readForm();
					Tracker::Loaded loaded;
					loaded.ammo = readForm();
					loaded.rounds = read();
					if (ok && weapon != 0 && loaded.ammo != 0) {
						state.loaded[weapon] = loaded;
					}
				}
				for (auto count = readCount(); ok && count > 0; --count) {
					const auto     weapon = readForm();
					const auto     shared = version == 1 ? readForm() : 0;  // was one list for each ammo
					Tracker::Pouch pouch;
					for (auto size = readCount(); ok && size > 0; --size) {
						const auto ammo = version == 1 ? shared : readForm();
						const auto rounds = read();
						if (ammo != 0) {
							pouch.push_back({ ammo, rounds });
						}
					}
					if (ok && weapon != 0) {
						auto& all = state.pouches[weapon];
						all.insert(all.end(), pouch.begin(), pouch.end());
					}
				}
				state.tracking = ok;
				if (!ok) {
					REX::WARN("the saved magazines could not be read, so all are full");
					state = {};
				}
			}
			const std::scoped_lock lock{ mutex };
			tracker.SetState(std::move(state));
		}

		void Revert(const F4SE::SerializationInterface*)
		{
			const std::scoped_lock lock{ mutex };
			tracker.SetState({});
			pending.Reset();
			counter = {};
			iconsVisible = false;
		}
	}

	void InstallHooks()
	{
		// Checked against the 1.10.163 disassembly: the condition for the reload action, which Ammo Switch
		// hooks too, and the function that feeds the ammo counter.
		const bool reload = HookCall(REL::ID(1089596), 0x16F, ReloadCheck::Hook, ReloadCheck::original);
		const bool counter = HookCall(REL::ID(1377943), 0xF2, ReserveCount::Hook, ReserveCount::original);
		if (!reload || !counter) {
			REX::ERROR("this Fallout4.exe is not laid out as expected: reload {}, counter {}", reload, counter);
		}

		NoAutomaticReload::Install();

		REL::Relocation<std::uintptr_t> player{ RE::PlayerCharacter::VTABLE[0] };
		PlayerUpdate::original = player.write_vfunc(0xCF, PlayerUpdate::Hook);
		FillGun::original = player.write_vfunc(0xEF, FillGun::Hook);
		REL::Relocation<std::uintptr_t> key{ RE::ReadyWeaponHandler::VTABLE[0] };
		ReloadKey::original = key.write_vfunc(0x8, ReloadKey::Hook);
		REL::Relocation<std::uintptr_t> hud{ RE::HUDMenu::VTABLE[0] };
		Hud::AdvanceMovie::original = hud.write_vfunc(4, Hud::AdvanceMovie::Hook);
		REL::Relocation<std::uintptr_t> handler{ RE::VTABLE::ReloadCompleteHandler[0] };
		ReloadComplete::original = handler.write_vfunc(0x1, ReloadComplete::Hook);
	}

	void OnMessage(F4SE::MessagingInterface::Message* a_message)
	{
		switch (a_message->type) {
		case F4SE::MessagingInterface::kGameDataReady:
			if (static bool started = false; a_message->data && !std::exchange(started, true)) {
				LoadLooseGuns();
				rigMagazines = RigAPI::RequestMagazines();
				rigLoads = RigAPI::RequestLoads();
				ammoTypes = AmmoSwitchAPI::RequestTypes();
				loadAmmo = AmmoSwitchAPI::RequestLoad();
				REX::INFO("{}", ammoTypes && loadAmmo ? "Ammo Switch gives guns more than one ammo type" : "without a current Ammo Switch, each gun has one ammo type");
				refreshSlots = RigAPI::Request<RefreshSlots>("Rig_RefreshSlots");
				REX::INFO("the number of magazines comes from {}", rigMagazines ? "the worn rig" : "the ini");
				LoadSettings();
				if (const auto controls = RE::PlayerControls::GetSingleton()) {
					static CancelTap cancel{ controls->data };
					RE::PlayerInputHandler* const keys = &cancel;
					controls->handlers.insert(controls->handlers.begin(), keys);
				}
				static MenuSink menuSink;
				if (const auto ui = RE::UI::GetSingleton()) {
					ui->RegisterSink(&menuSink);
				}
			}
			break;
		case F4SE::MessagingInterface::kPreLoadGame:
			loading = true;
			break;
		case F4SE::MessagingInterface::kNewGame:
			Save::Revert(nullptr);
			[[fallthrough]];
		case F4SE::MessagingInterface::kPostLoadGame:
			LoadSettings();
			loading = false;
			break;
		default:
			break;
		}
	}
}

// See include/LooseGunsAPI.h.
extern "C" __declspec(dllexport) bool Magazines_IsLoose(std::uint32_t a_weapon)
{
	const auto gun = looseGuns.find(a_weapon);
	return gun != looseGuns.end() && gun->second == 0;  // one with a limit can have magazines
}

namespace
{
	struct NextAmmo
	{
		Tracker::Gun                    gun;
		std::vector<NextMagazine::Ammo> list;
	};

	std::optional<NextAmmo> ListNextAmmo()
	{
		const auto player = RE::PlayerCharacter::GetSingleton();
		const auto gun = player && !loading ? DescribeEquipped(*player) : std::nullopt;
		if (!gun) {
			return std::nullopt;
		}
		auto types = TypesOf(gun->standard);
		if (!std::ranges::contains(types, gun->ammo)) {
			types.insert(types.begin(), gun->ammo);
		}
		NextAmmo               out{ *gun, {} };
		const std::scoped_lock lock{ mutex };
		const bool             magazines = tracker.GetState().tracking && gun->spares > 0;
		const auto             spares = tracker.Spares(*gun);
		const auto             next = tracker.Next(*gun);
		for (const auto ammo : tracker.Choices(*gun, types)) {
			NextMagazine::Ammo entry{ ammo, gun->spares > 0 ? 0 : -1, 0, ammo == gun->ammo, ammo == next };
			if (magazines && !spares.empty()) {
				for (const auto& magazine : spares) {
					if (magazine.ammo == ammo) {
						++entry.magazines;
						entry.rounds += magazine.rounds;
					}
				}
			} else {
				const auto other = gun->others.find(ammo);
				entry.magazines = -1;
				entry.rounds = other != gun->others.end() ? other->second : gun->carried - std::min(gun->carried, gun->loaded);
			}
			out.list.push_back(entry);
		}
		return out;
	}
}

// See include/NextMagazineAPI.h.
extern "C" __declspec(dllexport) bool Magazines_NextAmmoList(NextMagazine::Add a_add, void* a_context)
{
	const auto now = ListNextAmmo();
	if (!now || !a_add) {
		return false;
	}
	for (const auto& entry : now->list) {
		a_add(a_context, &entry);
	}
	return true;
}

// For a plugin that shows the rounds in a magazine: see Tracker::NextRounds. -1 without a gun that has magazines. Call it from
// the player update or a short F4SE task, and hold no locks.
extern "C" __declspec(dllexport) std::int32_t Magazines_NextRounds()
{
	const auto player = RE::PlayerCharacter::GetSingleton();
	const auto gun = player && !loading ? DescribeEquipped(*player) : std::nullopt;
	if (!gun) {
		return -1;
	}
	const std::scoped_lock lock{ mutex };
	const auto             rounds = tracker.NextRounds(*gun, player->gunState == RE::GUN_STATE::kReloading);
	return rounds ? static_cast<std::int32_t>(*rounds) : -1;
}

extern "C" __declspec(dllexport) bool Magazines_ChooseNextAmmo(std::uint32_t a_ammo)
{
	const auto now = ListNextAmmo();
	if (!now) {
		return false;
	}
	const auto& list = now->list;
	if (a_ammo == 0) {
		std::vector<Tracker::ID> choices;
		Tracker::ID              next = 0;
		for (const auto& entry : list) {
			choices.push_back(entry.ammo);
			if (entry.next) {
				next = entry.ammo;
			}
		}
		a_ammo = Tracker::After(choices, next, now->gun.ammo);
	}
	const auto chosen = std::ranges::find(list, a_ammo, &NextMagazine::Ammo::ammo);
	const auto form = chosen != list.end() ? RE::TESForm::GetFormByID<RE::TESAmmo>(chosen->ammo) : nullptr;
	if (!form) {
		RE::SendHUDMessage::ShowHUDMessage("No other ammo type for this gun", nullptr, true, false);
		REX::INFO("ammo choice for gun {:08X}: there is no other", now->gun.weapon);
		return false;
	}
	{
		const std::scoped_lock lock{ mutex };
		tracker.Choose(now->gun.weapon, chosen->ammo);
		if (settings.loadAtOnce && !chosen->loaded) {
			const auto step = tracker.Decide(now->gun);
			if (step.kind == Tracker::Step::Kind::kSwitch) {
				RequestSwitch(step.ammo);
			}
		}
	}
	const auto count = chosen->magazines >= 0 ? std::format("{} {}", chosen->magazines, chosen->magazines == 1 ? "magazine" : "magazines") : std::format("{} rounds", chosen->rounds);
	const auto message = std::format("Next: {} ({})", RE::TESFullName::GetFullName(*form), count);
	RE::SendHUDMessage::ShowHUDMessage(message.c_str(), nullptr, false, false);
	REX::INFO("ammo choice for gun {:08X}: {:08X} next, {}", now->gun.weapon, chosen->ammo, count);
	return true;
}

extern "C" __declspec(dllexport) std::int32_t Magazines_Loaded(std::uint32_t a_weapon, std::uint32_t a_ammo)
{
	const std::scoped_lock lock{ mutex };
	const auto             rounds = tracker.Draw(a_weapon, a_ammo);
	return rounds ? static_cast<std::int32_t>(*rounds) : -1;
}

// F4SE 0.6.23 loads a plugin only if it exports F4SEPlugin_Query as well as F4SEPlugin_Load.
F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
	a_info->infoVersion = F4SE::PluginInfo::kVersion;
	a_info->name = "Magazines";
	a_info->version = 15;
	return !a_f4se->IsEditor() && a_f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
	if (a_f4se->IsEditor() || a_f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) {
		return false;
	}
	Startup::Init(a_f4se, { .trampoline = true, .trampolineSize = 128 });

	// They do nothing until a game has loaded.
	InstallHooks();

	const auto save = F4SE::GetSerializationInterface();
	save->SetUniqueID('IMMG');
	save->SetSaveCallback(Save::Write);
	save->SetLoadCallback(Save::Read);
	save->SetRevertCallback(Save::Revert);

	F4SE::GetMessagingInterface()->RegisterListener(OnMessage);

	// Returning false would unload the DLL while the game still calls its hooks.
	return true;
}
