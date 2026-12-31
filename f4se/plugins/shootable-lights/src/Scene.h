#pragma once

#include "Match.h"

namespace lamps
{
	using Ref = RE::TESObjectREFR;

	inline std::string lower(const char* text)
	{
		std::string s = text ? text : "";
		for (auto& ch : s)
			ch = static_cast<char>(std::tolower(static_cast<unsigned char>(ch)));
		return s;
	}

	inline bool contains(const std::string& name, std::initializer_list<const char*> terms)
	{
		return std::ranges::any_of(terms, [&](auto t) { return name.find(t) != std::string::npos; });
	}

	inline bool fixture(const std::string& file)
	{
		if (contains(file, { "off.", "nobulb", "unlit", "broken", "damaged", "beam", "base", "wire", "dest" }))
			return false;
		for (auto prefix : { "ceilinglamp", "desklamp", "floorlamp", "roundlamp", "metalofficelamp",
		         "hoodedlamp", "lightfixture", "lightbulb", "cagebulb", "cagelight", "constructionlight",
		         "fancylight", "flourescentlight", "fluorescentlight", "indcatlight", "tracklighting",
		         "hightechlight", "inslightfixture", "vltlight", "sublight" })
			if (file.starts_with(prefix))
				return true;
		return contains(file, { "streetlamp", "lanternbulbhanging" });
	}

	inline bool clean(Ref& ref)
	{
		using E = RE::EXTRA_DATA_TYPE;
		// UNVERIFIED: placed, nonpersistent, no reset override, enable tree, links or aliases.
		if ((ref.GetFormFlags() & 0x40000C20u) || ref.GetFormID() >= 0xFF000000 || !ref.extraList)
			return false;
		for (auto type : { E::kEnableStateParent, E::kEnableStateChildren, E::kLinkedRef, E::kLinkedRefChildren,
		         E::kAliasInstanceArray, E::kFromAlias, E::kEncounterZone, E::kPersistentCell })
			if (ref.extraList->HasType(type))
				return false;
		return true;
	}

	inline bool scripted(Ref& ref)
	{
		// UNVERIFIED: VM binding query, outside the cell iterator lock.
		auto game = RE::GameVM::GetSingleton();
		auto vm = game ? game->GetVM() : nullptr;
		if (!vm)
			return true;
		for (auto form : std::array<RE::TESForm*, 2>{ &ref, ref.GetObjectReference() }) {
			if (!form)
				return true;
			const auto handle = vm->GetObjectHandlePolicy().GetHandleForObject(static_cast<ID>(form->GetFormType()), form);
			bool bound = false;
			vm->ForEachBoundObject(handle, [&](RE::BSScript::Object*) {
				bound = true;
				return RE::BSContainer::ForEachResult::kContinue;
			});
			if (bound)
				return true;
		}
		return false;
	}

	inline Point position(const Ref& ref)
	{
		const auto& p = ref.data.location;  // UNVERIFIED: OBJ_REFR
		return { p.x, p.y, p.z };
	}

	inline Panel bounds(const Ref& ref)
	{
		// UNVERIFIED: local OBND, hundredths scale and negative extrinsic XYZ.
		const auto& b = ref.GetObjectReference()->boundData;
		const auto& a = ref.data.angle;
		const float scale = ref.refScale / 100.0f;
		const float x = std::sin(-a.x), y = std::sin(-a.y), z = std::sin(-a.z);
		const float u = std::cos(a.x), v = std::cos(a.y), w = std::cos(a.z);
		Panel p{ ref.GetFormID(), position(ref), {}, { Point{ w*v, z*v, -y },
			Point{ w*y*x-z*u, z*y*x+w*u, v*x }, Point{ w*y*u+z*x, z*y*u-w*x, v*u } } };
		const int lo[]{ b.boundMin.x, b.boundMin.y, b.boundMin.z };
		const int hi[]{ b.boundMax.x, b.boundMax.y, b.boundMax.z };
		for (int i = 0; i < 3; ++i) {
			p.half[i] = (hi[i] - lo[i]) * scale * 0.5f;
			for (int j = 0; j < 3; ++j)
				p.center[j] += (hi[i] + lo[i]) * scale * 0.5f * p.axes[i][j];
		}
		return p;
	}

	inline Fixture box(const Ref& ref, bool ceiling)
	{
		auto p = bounds(ref);
		Fixture f{ p.id, position(ref), p.center, p.center, ceiling };
		for (int i = 0; i < 3; ++i)
			for (int j = 0; j < 3; ++j) {
				const float h = std::abs(p.axes[i][j]) * p.half[i];
				f.low[j] -= h;
				f.high[j] += h;
			}
		return f;
	}

	inline std::map<ID, std::string> editorNames;
	inline std::mutex namesLock;
	// UNVERIFIED: the engine can discard editor IDs after loading a form.
	// Keep the name on the exact live base, never a list of numeric IDs.
	inline std::map<const RE::TESForm*, std::string> loadedNames;
	struct EditorName
	{
		static bool Hook(RE::TESObjectLIGH* base, const char* name)
		{
			if (name && *name) {
				std::scoped_lock lock{ namesLock };
				loadedNames[base] = lower(name);
			}
			return original(base, name);
		}
		static inline REL::Relocation<decltype(&Hook)> original;
	};

	inline void indexLights()
	{
		// UNVERIFIED: some base classes return an empty virtual editor ID.
		auto [forms, mutex] = RE::TESForm::GetAllFormsByEditorID();
		if (!forms)
			return;
		const RE::BSAutoReadLock lock{ mutex.get() };
		for (const auto& [name, form] : *forms)
			if (form && form->GetFormType() == RE::ENUM_FORM_ID::kLIGH)
				editorNames.emplace(form->GetFormID(), lower(name.c_str()));
		std::scoped_lock names{ namesLock };
		REX::INFO("indexed {} light editor names, captured {}", editorNames.size(), loadedNames.size());
	}

	inline bool source(Ref& ref, Source& out)
	{
		using F = RE::OBJ_LIGH::Flag;
		auto base = ref.GetObjectReference();
		auto light = base ? base->As<RE::TESObjectLIGH>() : nullptr;
		if (!light || !clean(ref) || !ref.extraList->HasType(RE::EXTRA_DATA_TYPE::kLightData))
			return false;
		// UNVERIFIED: LIGH record fields and availability of editor IDs.
		const auto& data = light->data;
		auto name = lower(base->GetFormEditorID());
		if (name.empty() && editorNames.contains(base->GetFormID()))
			name = editorNames.at(base->GetFormID());
		if (name.empty()) {
			std::scoped_lock lock{ namesLock };
			if (auto it = loadedNames.find(base); it != loadedNames.end())
				name = it->second;
		}
		const auto model = light->GetModel();
		if ((model && *model) || name.empty() || !data.radius || data.radius >= 1024 ||
			data.flags.any(F::kCanBeCarried, F::kNegative, F::kOffByDefault, F::kAmbientOnly,
				F::kFlicker, F::kPulse, F::kAttenuationOnly) ||
			contains(name, { "fire", "candl", "oillamp", "torch", "flame", "bounce", "fill", "ambient",
				"window", "screen", "effect", "caustic", "glow", "explosion", "fx", "water", "spark",
				"projectile", "muzzle", "pipboy", "fog", "sun", "moonlight", "large", "huge", "giant",
				"1024", "2048", "4096", "sky" }))
			return false;
		out = { ref.GetFormID(), position(ref), name.find("spot") != std::string::npos };
		return true;
	}

	inline std::vector<Candidate> select(RE::TESObjectCELL& cell, ID hit)
	{
		std::vector<Panel> panels;
		std::vector<Fixture> owners;
		std::vector<Source> sources;
		Fixture target{};
		const auto lamp = RE::TESForm::GetFormByID<Ref>(hit);
		if (!lamp)
			return {};
		const auto origin = position(*lamp);
		cell.ForEachReference([&](Ref* ref) {
			constexpr auto next = RE::BSContainer::ForEachResult::kContinue;
			if (!ref || ref->IsDeleted() || ref->IsDisabled() || !ref->GetObjectReference())
				return next;
			const auto type = ref->GetObjectReference()->GetFormType();
			if (type == RE::ENUM_FORM_ID::kLIGH) {
				const auto p = position(*ref);
				if (std::abs(p[0]-origin[0]) > 550 || std::abs(p[1]-origin[1]) > 550 || std::abs(p[2]-origin[2]) > 550)
					return next;
				Source s{};
				const bool ok = source(*ref, s);
				if (ok)
					sources.push_back(s);
				if (std::abs(p[0]-origin[0]) < 96 && std::abs(p[1]-origin[1]) < 96 && std::abs(p[2]-origin[2]) < 250) {
					const auto l = ref->GetObjectReference()->As<RE::TESObjectLIGH>();
					REX::INFO("near {:08X} clean {} XLIG {} radius {} flags {:X} eligible {} 3D {}",
						ref->GetFormID(), clean(*ref), ref->extraList && ref->extraList->HasType(RE::EXTRA_DATA_TYPE::kLightData),
						l->data.radius, static_cast<ID>(*l->data.flags), ok, ref->Get3D() != nullptr);
				}
				return next;
			}
			const auto model = ref->GetTESModel();  // UNVERIFIED
			const auto path = lower(model ? model->GetModel() : nullptr);
			const auto file = path.substr(path.find_last_of("\\/") + 1);
			if (fixture(file)) {
				auto f = box(*ref, file.starts_with("ceilinglamp"));
				owners.push_back(f);
				if (f.id == hit && clean(*ref) && (file == "ceilinglampon.nif" || file == "ceilinglampshorton.nif"))
					target = f;
			} else if (type == RE::ENUM_FORM_ID::kSTAT && contains(path, { "wall", "floor", "ceiling" })) {
				auto p = bounds(*ref);
				auto h = p.half;
				std::sort(h.begin(), h.end());
				if (h[0] > 0 && h[0] <= 16 && h[1] >= 48 && h[2] <= 384)
					panels.push_back(p);
			}
			return next;
		});
		REX::INFO("target {:08X} owners {} sources {} panels {}", target.id, owners.size(), sources.size(), panels.size());
		return match(target, sources, owners, panels, [](ID id, Candidate c) {
			REX::INFO("lamp {:08X} light {:08X} obstructing panel {:08X} shared with {:08X}", id, c.light, c.panel, c.sharedWith);
		});
	}
}
