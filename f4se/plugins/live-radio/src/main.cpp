#include "Worker.h"
#include <Startup.h>
#include <RE/B/BGSDefaultObject.h>
#include <RE/B/BGSSoundCategory.h>
#include <RE/B/BSAudioManager.h>

namespace {
std::atomic<bool> loading{};

live::Gains readGame(unsigned id)
{
    if (loading) return {};
    auto ui = RE::UI::GetSingleton();
    auto player = RE::PlayerCharacter::GetSingleton();
    if (!ui || ui->GameIsPaused() || !player) return {};

    auto form = RE::TESForm::GetFormByNumericID(id); // UNVERIFIED 796114
    if (!form || form->GetFormType() != RE::ENUM_FORM_ID::kREFR || // UNVERIFIED +1A
        form->IsDisabled() || form->IsDeleted()) return {}; // UNVERIFIED +10
    auto ref = static_cast<RE::TESObjectREFR*>(form);
    if (!ref->loadedData || !ref->extraList || !ref->data.objectReference || // UNVERIFIED F0,100,E0
        !ref->parentCell || ref->parentCell != player->parentCell) return {}; // UNVERIFIED B8

    // UNVERIFIED reads both changed receivers and their base activator defaults.
    constexpr REL::Offset query{0x47D990}; // UNVERIFIED
    using IsOn = bool (*)(RE::TESObjectREFR*);
    if (!reinterpret_cast<IsOn>(query.address())(ref)) return {};

    auto audio = RE::BSAudioManager::GetSingleton(); // UNVERIFIED 1321158
    constexpr REL::Offset world{0x5A58B60}; // UNVERIFIED WorldRadioCategory_DO
    auto category = reinterpret_cast<RE::BGSDefaultObject*>(world.address())->form; // UNVERIFIED +20
    if (!audio || !category || category->GetFormType() != RE::ENUM_FORM_ID::kSNCT) return {};
    auto sound = static_cast<RE::BGSSoundCategory*>(category);
    auto slider = sound->GetCategoryVolume(); // UNVERIFIED BSISoundCategory +30, slot 2
    auto delta = ref->GetPosition() - player->GetPosition(); // UNVERIFIED +D0
    return live::position(delta.x, delta.y, delta.z, player->GetAngleZ(), // UNVERIFIED +C8
        audio->masterVolume, slider); // UNVERIFIED +210
}

std::atomic_flag pending{};
void onMessage(F4SE::MessagingInterface::Message* message)
{
    if (message->type == F4SE::MessagingInterface::kPreLoadGame) {
        loading = true;
        live::publish({});
    }
    if (message->type == F4SE::MessagingInterface::kPostLoadGame) loading = false;
    static std::atomic_flag started{};
    if (message->type == F4SE::MessagingInterface::kGameDataReady && message->data &&
        !started.test_and_set()) {
        try {
            std::thread(live::run).detach();
        } catch (...) { live::unavailable(); }
    }
}
}

void live::sampleGame(unsigned reference)
{
    if (!pending.test_and_set()) {
        F4SE::GetTaskInterface()->AddTask([reference] {
            publish(readGame(reference));
            pending.clear();
        });
    }
}

void live::unavailable()
{
    static std::atomic_flag warned{};
    if (!warned.test_and_set()) REX::WARN("LiveRadio unavailable. Check settings, Windows audio and source session.");
}

F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* f4se, F4SE::PluginInfo* info)
{
    info->infoVersion = F4SE::PluginInfo::kVersion;
    info->name = "LiveRadio";
    info->version = 1;
    return !f4se->IsEditor() && f4se->RuntimeVersion() == F4SE::RUNTIME_1_10_163;
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* f4se)
{
    if (f4se->IsEditor() || f4se->RuntimeVersion() != F4SE::RUNTIME_1_10_163) return false;
    Startup::Init(f4se);
    if (!F4SE::GetMessagingInterface()->RegisterListener(onMessage)) live::unavailable();
    return true;
}
