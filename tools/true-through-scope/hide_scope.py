"""Changes the True-Through-Scope source so that the scope part's own model is hidden while aimed.
    python hide_scope.py <source folder>"""
import sys
from pathlib import Path
def sub(f, old, new):
    p = Path(sys.argv[1], f); s = p.read_bytes().decode('utf-8'); eol = '\r\n' if '\r\n' in s else '\n'
    old, new = old.replace('\n', eol), new.replace('\n', eol)
    assert s.count(old) == 1, (f, old, s.count(old)); p.write_bytes(s.replace(old, new).encode('utf-8'))
S = 'research/ae-scope-demo/PluginState.h'; E = 'research/ae-scope-demo/PluginEquipment.cpp'
sub(S, '#include <string_view>\n', '#include <string_view>\n#include <tuple>\n')
sub(S, '        uint64_t lensRevision{};\n    };\n\n#ifdef TTS_LIVE_WORLD', '''        uint64_t lensRevision{};
        // The scope part's own shapes, and those of them that are hidden while aimed with their flag from before.
        std::vector<std::tuple<std::string, std::uint32_t, std::uint16_t>> modelShapes;
        std::vector<std::pair<RE::NiPointer<RE::NiAVObject>, bool>> hidden;
    };

#ifdef TTS_LIVE_WORLD''')
sub(E, '    void ReleaseEquipment()\n    {\n', '''    using ShapeKey = std::tuple<std::string, std::uint32_t, std::uint16_t>;

    template <class F>
    void ForEachShape(RE::NiAVObject* object, int depth, F&& visit)
    {
        if (!object || depth > 32 || std::strcmp(object->name.c_str(), "TTSNode") == 0) {
            return;
        }
        if (auto* shape = object->IsTriShape()) {
            visit(shape);
        } else if (auto* node = object->IsNode()) {
            for (auto& child : node->children) {
                ForEachShape(child.get(), depth + 1, visit);
            }
        }
    }

    ShapeKey KeyOf(RE::BSTriShape* shape)
    {
        return { shape->name.c_str(), shape->numTriangles, shape->numVertices };
    }

    // The shapes in the model file of the modification that the settings belong to.
    std::vector<ShapeKey> ScopeModelShapes(RE::TESForm* form)
    {
        std::vector<ShapeKey> shapes;
        if (!form || form->GetFormType() != RE::ENUM_FORM_ID::kOMOD) {
            return shapes;
        }
        const char* model = static_cast<RE::BGSMod::Attachment::Mod*>(form)->GetModel();
        if (!model || !*model) {
            return shapes;
        }
        auto* stream = RE::BSStream::Create();
        if (!stream) {
            return shapes;
        }
        const std::string path = std::string("Meshes\\\\") + model;
        RE::NiPointer<RE::NiNode> root;
        if (stream->Load(path.c_str())) {
            if (auto* object = Compat::FirstStreamObject(*stream)) {
                root.reset(object->IsNode());
            }
        }
        static_cast<RE::NiStream*>(stream)->~NiStream();
        ::operator delete(stream);
        ForEachShape(root.get(), 0, [&](RE::BSTriShape* shape) { shapes.push_back(KeyOf(shape)); });
        spdlog::info("event=scope-model shapes={} model={}", shapes.size(), path);
        return shapes;
    }

    void HideScopeModel(bool hide)
    {
        if (!hide) {
            for (auto& [object, culled] : equipped.hidden) {
                object->SetAppCulled(culled);
            }
            equipped.hidden.clear();
            return;
        }
        if (!equipped.hidden.empty() || equipped.modelShapes.empty()) {
            return;
        }
        ForEachShape(equipped.weapon.get(), 0, [](RE::BSTriShape* shape) {
            if (std::ranges::find(equipped.modelShapes, KeyOf(shape)) != equipped.modelShapes.end()) {
                equipped.hidden.emplace_back(RE::NiPointer<RE::NiAVObject>(shape), shape->GetAppCulled());
                shape->SetAppCulled(true);
            }
        });
        spdlog::info("event=scope-model-hidden shapes={}", equipped.hidden.size());
    }

    void ReleaseEquipment()
    {
''')
sub(E, '        if (equipped.lens && equipped.lens->parent == equipped.weapon.get()) {\n', '        HideScopeModel(false);\n        if (equipped.lens && equipped.lens->parent == equipped.weapon.get()) {\n')
sub(E, '        equipped.zoom = info.instanceData->zoomData;\n', '        equipped.zoom = info.instanceData->zoomData;\n        equipped.modelShapes = ScopeModelShapes(info.selectedModForm);\n')
sub(E, '            equipped.lens->SetAppCulled(!showLensMesh);\n        }\n', '            equipped.lens->SetAppCulled(!showLensMesh);\n        }\n        HideScopeModel(use && !sideAim);\n')
