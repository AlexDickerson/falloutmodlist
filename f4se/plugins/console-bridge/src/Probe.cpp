#include "Probe.h"

#include "Console.h"
#include "Items.h"
#include "Order.h"
#include "Presses.h"
#include "Threads.h"

#include <algorithm>
#include <array>
#include <charconv>
#include <chrono>
#include <cmath>
#include <format>
#include <mutex>
#include <numbers>
#include <optional>
#include <thread>
#include <tuple>

namespace Probe
{
	namespace
	{
		using Clock = std::chrono::steady_clock;

		double Now()
		{
			static const auto start = Clock::now();
			return std::chrono::duration<double>(Clock::now() - start).count();
		}

		// The game gives each receiver the events of a frame as a linked list. The test's own go in front of that list,
		// so they take the same way as a real key, including through the hooks of other plugins.
		template <int Receiver>
		struct Input
		{
			static void Hook(RE::BSInputEventReceiver* a_receiver, const RE::InputEvent* a_queue)
			{
				std::vector<Presses::Event> pressed;
				Presses::Moved              moved;
				{
					const std::scoped_lock lock{ mutex };
					pressed = schedule.Frame(Now());
					moved = mouse.Frame(Now());
				}
				RE::MouseMoveEvent look;
				if (moved.right != 0 || moved.down != 0) {
					static const REL::Relocation<std::uintptr_t> moves{ RE::VTABLE::MouseMoveEvent[0] };
					*reinterpret_cast<std::uintptr_t*>(&look) = moves.address();
					look.eventType = RE::INPUT_EVENT_TYPE::kMouseMove;
					look.mouseInputX = moved.right;
					look.mouseInputY = moved.down;
					Name(look, { "Look" });
					look.device = RE::INPUT_DEVICE::kMouse;
					look.next = const_cast<RE::InputEvent*>(a_queue);
					a_queue = &look;
				}
				if (pressed.empty()) {
					original(a_receiver, a_queue);
					return;
				}

				static const REL::Relocation<std::uintptr_t> vtable{ RE::VTABLE::ButtonEvent[0] };
				std::vector<RE::ButtonEvent>                 events(pressed.size());
				for (std::size_t i = 0; i < events.size(); ++i) {
					auto& event = events[i];
					*reinterpret_cast<std::uintptr_t*>(&event) = vtable.address();
					event.eventType = RE::INPUT_EVENT_TYPE::kButton;
					event.value = pressed[i].value;
					event.heldDownSecs = pressed[i].held;
					Name(event, pressed[i].button);
					event.next = i + 1 < events.size() ? &events[i + 1] : const_cast<RE::InputEvent*>(a_queue);
				}
				original(a_receiver, events.data());
			}

			// The other half of the control, as the game would have filled it in.
			static void Name(RE::IDEvent& a_event, const Presses::Button& a_button)
			{
				a_event.device = RE::INPUT_DEVICE::kKeyboard;
				a_event.deviceID = 0;
				a_event.idCode = a_button.key;
				a_event.strUserEvent = a_button.control.c_str();
				const auto controls = RE::ControlMap::GetSingleton();
				const auto context = controls ? controls->controlMaps[std::to_underlying(RE::UserEvents::INPUT_CONTEXT_ID::kMainGameplay)] : nullptr;
				if (!context || (a_button.key != -1 && !a_button.control.empty())) {
					return;
				}
				for (const auto device : { RE::INPUT_DEVICE::kKeyboard, RE::INPUT_DEVICE::kMouse }) {
					for (const auto& mapping : context->deviceMappings[std::to_underlying(device)]) {
						if (a_button.key == -1 ? mapping.eventID == a_event.strUserEvent : device == RE::INPUT_DEVICE::kKeyboard && mapping.inputKey == a_button.key) {
							a_event.device = device;
							a_event.idCode = mapping.inputKey;
							a_event.strUserEvent = mapping.eventID;
							return;
						}
					}
				}
			}

			static void Install(REL::ID a_vtable)
			{
				REL::Relocation<std::uintptr_t> table{ a_vtable };
				// The game calls these every frame on another thread. So its own function has to be known before ours is in
				// the table, or a call in between goes to address 0.
				original = reinterpret_cast<decltype(original)>(*reinterpret_cast<const std::uintptr_t*>(table.address()));
				table.write_vfunc(0, reinterpret_cast<std::uintptr_t>(&Hook));
			}

			static inline std::mutex        mutex;
			static inline Presses::Schedule schedule;
			static inline Presses::Mouse    mouse;
			static inline void (*original)(RE::BSInputEventReceiver*, const RE::InputEvent*){ nullptr };
		};
		using MenuInput = Input<0>;
		using PlayerInput = Input<1>;
		using CameraInput = Input<2>;  // takes the key for the view and the zoom

		void Install()
		{
			// Only once a test asks for it, so a normal game keeps its own input untouched.
			static std::once_flag once;
			std::call_once(once, []() {
				MenuInput::Install(RE::VTABLE::MenuControls[0]);
				PlayerInput::Install(RE::VTABLE::PlayerControls[0]);
				CameraInput::Install(RE::VTABLE::PlayerCamera[1]);
			});
		}

		std::string Press(const Presses::Order& a_order)
		{
			Install();
			const auto add = [&]<class T>(T) {
				const std::scoped_lock lock{ T::mutex };
				T::schedule.Add(a_order, Now());
			};
			add(MenuInput{});
			add(PlayerInput{});
			add(CameraInput{});
			return "pressed";
		}

		// Only the player's controls turn the view.
		std::string Turn(const Presses::Turn& a_turn)
		{
			Install();
			const std::scoped_lock lock{ PlayerInput::mutex };
			PlayerInput::mouse.Add(a_turn, Now());
			return "turning";
		}

		// Thrown weapons sit in another equip index.
		const RE::BGSEquipIndex& GunIndex()
		{
			static const REL::Relocation<const RE::BGSEquipIndex*> index{ REL::ID(1148511) };
			return *index;
		}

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

		std::string Point(const RE::NiPoint3& a_point) { return std::format("[{:.3f},{:.3f},{:.3f}]", a_point.x, a_point.y, a_point.z); }

		// Where the gun is as seen from the eye, in the camera's own directions.
		std::string GunPlace(const RE::PlayerCharacter& a_player)
		{
			const auto camera = RE::PlayerCamera::GetSingleton();
			const auto root = camera ? camera->cameraRoot.get() : nullptr;
			const auto body = a_player.firstPerson3D.get();
			const auto gun = body ? body->GetObjectByName("Weapon") : nullptr;
			return root && gun ? Point(root->world.Invert() * gun->world.translate) : "null";
		}

		// Where the gun is on the first person body. Unlike GunPlace, this doesn't change while the player walks or turns: the
		// camera's place can be a frame older than the gun's.
		std::string GunOnBody(const RE::PlayerCharacter& a_player)
		{
			const auto body = a_player.firstPerson3D.get();
			const auto gun = body ? body->GetObjectByName("Weapon") : nullptr;
			return gun ? Point(body->world.Invert() * gun->world.translate) : "null";
		}

		// The attachments on the gun in hand, as form numbers.
		std::string GunParts(const RE::PlayerCharacter& a_player, const RE::TESForm& a_gun)
		{
			std::string out;
			const auto  inventory = a_player.inventoryList;
			if (!inventory) {
				return out;
			}
			const RE::BSAutoReadLock lock{ inventory->rwLock };
			for (const auto& item : inventory->data) {
				if (item.object != &a_gun) {
					continue;
				}
				for (auto stack = item.stackData.get(); stack; stack = stack->nextStack.get()) {
					const auto parts = stack->IsEquipped() && stack->extra ? stack->extra->GetByType<RE::BGSObjectInstanceExtra>() : nullptr;
					if (!parts) {
						continue;
					}
					for (const auto& part : parts->GetIndexData()) {
						if (!part.disabled) {
							out += std::format("{}\"{:08X}\"", out.empty() ? "" : ",", part.objectID);
						}
					}
				}
			}
			return out;
		}

		// What the explosion of a shot adds to the round's own damage. Parts can give the gun another projectile than its ammo's.
		float ExplosionDamage(const RE::TESObjectWEAP::InstanceData& a_gun, const RE::TESAmmo* a_ammo)
		{
			auto projectile = a_gun.rangedData ? a_gun.rangedData->overrideProjectile : nullptr;
			if (!projectile && a_ammo) {
				projectile = a_ammo->data.projectile;
			}
			const auto explodes = projectile && (projectile->data.flags & static_cast<std::uint32_t>(RE::BGSProjectile::BGSProjectileFlags::kExplosion)) != 0;
			return explodes && projectile->data.explosionType ? projectile->data.explosionType->data.damage : 0.0F;
		}

		std::string Gun(RE::PlayerCharacter& a_player)
		{
			const auto gun = EquippedGun(a_player);
			if (!gun) {
				return "null";
			}
			const auto  instance = static_cast<const RE::TESObjectWEAP::InstanceData*>(gun->instanceData.get());
			const auto& data = instance ? *instance : static_cast<const RE::TESObjectWEAP*>(gun->object)->weaponData;
			const auto  ammo = a_player.GetCurrentAmmo(GunIndex());
			return std::format(
				R"({{"id":"{:08X}","name":{},"ammo":"{:08X}","ammo_name":{},"loaded":{},"capacity":{},"carried":{},"automatic":{},"damage":{},"ammo_damage":{:g},"explosion_damage":{:g},"parts":[{}],"place":{},"on_body":{}}})",
				gun->object->GetFormID(), Mailbox::JsonString(RE::TESFullName::GetFullName(*gun->object)), ammo ? ammo->GetFormID() : 0,
				Mailbox::JsonString(ammo ? RE::TESFullName::GetFullName(*ammo) : ""), ammo ? a_player.GetCurrentAmmoCount(GunIndex()) : 0, data.ammoCapacity,
				ammo ? a_player.GetInventoryObjectCount(ammo) : 0, data.flags.all(RE::WEAPON_FLAGS::kAutomatic), data.attackDamage,
				ammo ? ammo->data.damage : 0.0F, ExplosionDamage(data, ammo), GunParts(a_player, *gun->object), GunPlace(a_player), GunOnBody(a_player));
		}

		// The game switches to its idle camera by itself after a while without a key, and then pictures are wrong.
		std::string_view Camera()
		{
			const auto camera = RE::PlayerCamera::GetSingleton();
			const auto state = camera ? camera->currentState.get() : nullptr;
			if (!state) {
				return "none";
			}
			switch (state->id.get()) {
			case RE::CameraState::kFirstPerson:
				return "first_person";
			case RE::CameraState::kIronSights:
				return "iron_sights";
			case RE::CameraState::k3rdPerson:
				return "third_person";
			case RE::CameraState::kAutoVanity:
				return "idle";
			default:
				return "other";
			}
		}

		// A variable of the player's animation graph, as JSON, or null if the graph has none by that name. The game answers
		// from the graph in use, so in third person these are the third-person ones. The first letter gives the type, as the
		// game names them: i for a number, f for a fraction, anything else is true or false. ":i", ":f" or ":b" after the
		// name overrides that.
		std::string Variable(const RE::PlayerCharacter& a_player, std::string_view a_variable)
		{
			const auto              colon = a_variable.find(':');
			const std::string       name{ a_variable.substr(0, colon) };
			const auto              type = colon != a_variable.npos && colon + 1 < a_variable.size() ? a_variable[colon + 1] : name.empty() ? 'b' : name.front();
			const RE::BSFixedString key{ name.c_str() };
			std::string             value{ "null" };
			if (type == 'i') {
				std::int32_t number{ 0 };
				if (a_player.GetGraphVariableInt(key, number)) {
					value = std::to_string(number);
				}
			} else if (type == 'f') {
				float number{ 0.0F };
				if (a_player.GetGraphVariableFloat(key, number) && std::isfinite(number)) {
					value = std::format("{:g}", number);
				}
			} else {
				bool flag{ false };
				if (a_player.GetGraphVariableBool(key, flag)) {
					value = flag ? "true" : "false";
				}
			}
			return std::format("{}:{}", Mailbox::JsonString(name), value);
		}

		// The names are separated by spaces. "active" and "graphs" say which of the player's graphs answered.
		std::string Graph(const RE::PlayerCharacter& a_player, std::string_view a_names)
		{
			RE::BSTSmartPointer<RE::BSAnimationGraphManager> manager;
			if (!a_player.GetAnimationGraphManager(manager) || !manager) {
				return "null";
			}
			auto out = std::format(R"({{"active":{},"graphs":{})", manager->activeGraph, manager->graph.size());
			while (!a_names.empty()) {
				const auto space = a_names.find(' ');
				if (const auto name = a_names.substr(0, space); !name.empty()) {
					out += "," + Variable(a_player, name);
				}
				a_names.remove_prefix(space == a_names.npos ? a_names.size() : space + 1);
			}
			return out + "}";
		}

		// Sends the graph an event, as the game does to start an animation. It can change what the player is doing.
		std::string Notify(RE::PlayerCharacter& a_player, std::string_view a_event)
		{
			const std::string name{ a_event };
			return a_player.NotifyAnimationGraphImpl(RE::BSFixedString{ name.c_str() }) ? "accepted" : "refused";
		}

		std::string State()
		{
			// What decides whether the gun can be raised and reloaded.
			constexpr auto DEGREES = 180.0f / std::numbers::pi_v<float>;
			constexpr auto VARIABLES = "iSyncGunDown iSyncWeaponDrawState iSyncReadyAlertRelaxed iSyncSightedState bEquipOk IsAttackReady bIsSynced";
			const auto player = RE::PlayerCharacter::GetSingleton();
			const auto ui = RE::UI::GetSingleton();
			const auto values = RE::ActorValue::GetSingleton();
			if (!player || !ui || !values) {
				return "{}";
			}
			std::string menus;
			for (const auto& menu : ui->menuStack) {
				menus += std::format("{}{}", menus.empty() ? "" : ",", Mailbox::JsonString(menu ? menu->menuName.c_str() : "?"));
			}
			const auto                 cell = player->GetParentCell();
			const RE::ActorValueOwner& owner = *player;
			return std::format(
				R"({{"time":{:.3f},"paused":{},"menus":[{}],"cell":"{:08X}","place":{},"look":[{:.3f},{:.3f}],"health":{:g},"health_max":{:g},"ap":{:g},"ap_max":{:g},"carry_weight":{:g},"drawn":{},"gun_state":{},"camera":"{}","animation":{},"gun":{}}})",
				Now(), ui->GameIsPaused(), menus, cell ? cell->GetFormID() : 0, Point(player->GetPosition()), player->data.angle.z * DEGREES, player->data.angle.x * DEGREES, owner.GetActorValue(*values->health),
				owner.GetPermanentActorValue(*values->health), owner.GetActorValue(*values->actionPoints), owner.GetPermanentActorValue(*values->actionPoints),
				owner.GetActorValue(*values->carryWeight), player->GetWeaponMagicDrawn(), static_cast<std::uint32_t>(player->gunState), Camera(), Graph(*player, VARIABLES), Gun(*player));
		}

		// Turns the player so that the middle of the screen is on the target's chest, or on the bone that was named.
		std::string Aim(std::string_view a_target)
		{
			const auto    space = a_target.find(' ');
			const auto    number = a_target.substr(0, space);
			std::uint32_t id{ 0 };
			std::from_chars(number.data(), number.data() + number.size(), id, 16);
			const auto target = RE::TESForm::GetFormByID<RE::TESObjectREFR>(id);
			const auto body = target ? target->Get3D() : nullptr;
			const auto camera = RE::PlayerCamera::GetSingleton();
			if (!body || !camera || !camera->cameraRoot) {
				return "no such target nearby";
			}
			const std::string bone{ space == a_target.npos ? "Chest" : a_target.substr(space + 1) };
			const auto        node = body->GetObjectByName(bone.c_str());
			const auto        to = node ? node->world.translate : body->worldBound.center;
			const auto        from = camera->cameraRoot->world.translate;
			const auto        x = to.x - from.x, y = to.y - from.y, z = to.z - from.z;
			constexpr auto    DEGREES = 180.0f / std::numbers::pi_v<float>;
			const auto        flat = std::hypot(x, y);
			auto              heading = std::atan2(x, y) * DEGREES;
			heading += heading < 0.0f ? 360.0f : 0.0f;
			RE::Console::ExecuteCommand(std::format("player.setangle z {:.3f}", heading).c_str());
			RE::Console::ExecuteCommand(std::format("player.setangle x {:.3f}", -std::atan2(z, flat) * DEGREES).c_str());
			return std::format("{} at {:.0f}", node ? bone : "middle", std::hypot(flat, z));
		}

		// "mwiim4.esp 000001": the number this form has with today's load order.
		std::string FullId(std::string_view a_form)
		{
			const auto    space = a_form.rfind(' ');
			const auto    number = space == a_form.npos ? std::string_view{} : a_form.substr(space + 1);
			std::uint32_t id{ 0 };
			std::from_chars(number.data(), number.data() + number.size(), id, 16);
			const auto data = RE::TESDataHandler::GetSingleton();
			const auto full = data && id != 0 ? data->LookupFormID(id, a_form.substr(0, space)) : 0;
			const auto form = full != 0 ? RE::TESForm::GetFormByID(full) : nullptr;
			return form ? std::format("{:08X}", full) : "not in this game";
		}

		// placeatme doesn't say which number the new actor got, so a test compares this list before and after.
		std::string Actors()
		{
			const auto  player = RE::PlayerCharacter::GetSingleton();
			const auto  processes = RE::ProcessLists::GetSingleton();
			const auto  values = RE::ActorValue::GetSingleton();
			std::string list;
			if (!player || !processes || !values) {
				return "[]";
			}
			for (const auto& handle : processes->highActorHandles) {
				const auto actor = handle.get();
				if (!actor || actor.get() == player) {
					continue;
				}
				const RE::ActorValueOwner& owner = *actor;
				const auto                 base = actor->GetObjectReference();
				list += std::format(R"({}{{"id":"{:08X}","base":"{:08X}","name":{},"distance":{:.0f},"health":{:g},"dead":{},"combat":{},"loaded":{}}})", list.empty() ? "" : ",",
					actor->GetFormID(), base ? base->GetFormID() : 0, Mailbox::JsonString(actor->GetDisplayFullName()),
					actor->GetPosition().GetDistance(player->GetPosition()), owner.GetActorValue(*values->health), actor->IsDead(false), actor->IsInCombat(),
					actor->Get3D() != nullptr);
			}
			return "[" + list + "]";
		}
	}

	bool IsProbe(const std::string& a_command) { return a_command.starts_with('!'); }

	bool IsQuestion(const std::string& a_command)
	{
		using namespace std::string_view_literals;
		constexpr std::array QUESTIONS{ "!item"sv, "!render"sv, "!roll"sv, "!id"sv };
		return std::ranges::find(QUESTIONS, std::string_view(a_command).substr(0, a_command.find(' '))) != QUESTIONS.end();
	}

	Mailbox::Result Run(const std::string& a_command, const std::filesystem::path& a_pictures)
	{
		Mailbox::Result  result{ .command = a_command };
		std::string_view text{ a_command };
		text.remove_prefix(1);
		const auto space = text.find(' ');
		const auto verb = text.substr(0, space);
		const auto rest = space == text.npos ? std::string_view{} : text.substr(space + 1);

		if (verb == "wait" || verb == "threads") {
			double     seconds{ 0.0 };
			const auto end = rest.data() + rest.size();
			if (std::from_chars(rest.data(), end, seconds).ptr != end || !(seconds > 0.0) || seconds > 60.0) {
				result.error = std::format("!{} needs a number of seconds up to 60", verb);
			} else if (verb == "threads") {
				result.output = Threads::Measure(seconds);
			} else {
				std::this_thread::sleep_for(std::chrono::duration<double>(seconds));
				result.output = "waited";
			}
			return result;
		}
		if (verb == "state") {
			result.error = Console::OnMainThread([&]() { result.output = State(); });
		} else if (verb == "graph" || verb == "notify") {
			if (rest.empty()) {
				result.error = verb == "graph" ? "!graph needs names of animation variables" : "!notify needs the name of an animation event";
			} else {
				result.error = Console::OnMainThread([&]() {
					const auto player = RE::PlayerCharacter::GetSingleton();
					result.output = !player ? "null" : verb == "graph" ? Graph(*player, rest) : Notify(*player, rest);
				});
			}
		} else if (verb == "aim") {
			result.error = Console::OnMainThread([&]() { result.output = Aim(rest); });
		} else if (verb == "id") {
			result.error = Console::OnMainThread([&]() { result.output = FullId(rest); });
		} else if (verb == "actors") {
			result.error = Console::OnMainThread([&]() { result.output = Actors(); });
		} else if (verb == "press") {
			if (const auto order = Presses::Parse(rest)) {
				result.error = Console::OnMainThread([&]() { result.output = Press(*order); });
			} else {
				result.error = "!press needs buttons and seconds, such as !press Forward+Sprint 3";
			}
		} else if (verb == "turn") {
			if (const auto turn = Presses::ParseTurn(rest)) {
				result.error = Console::OnMainThread([&]() { result.output = Turn(*turn); });
			} else {
				result.error = "!turn needs mouse counts a second to the right and down, and seconds, such as !turn 600 0 0.5";
			}
		} else if (verb == "item" || verb == "render" || verb == "roll") {
			auto [request, error] = Order::Parse(rest);
			if (error.empty()) {
				std::tie(result.output, error) = verb == "item" ? Items::Describe(request) : verb == "render" ? Items::Render(request, a_pictures) : Items::Roll(request);
			}
			result.error = std::move(error);
		} else if (verb == "give") {
			const auto [gifts, error] = Order::ParseGifts(rest);
			if (error.empty()) {
				std::tie(result.output, result.error) = Items::Give(gifts);
			} else {
				result.error = error;
			}
		} else {
			result.error = "there are only !press, !turn, !wait, !state, !graph, !notify, !aim, !id, !actors, !threads, !item, !render, !roll and !give";
		}
		return result;
	}
}
