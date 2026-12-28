"""Changes the True-Through-Scope source so that the scope part's own model is hidden while aimed.
    python hide_scope.py <source folder>"""
import sys
from pathlib import Path
def sub(f, old, new):
    p = Path(sys.argv[1], f); s = p.read_bytes().decode('utf-8'); eol = '\r\n' if '\r\n' in s else '\n'
    old, new = old.replace('\n', eol), new.replace('\n', eol)
    assert s.count(old) == 1, (f, old, s.count(old)); p.write_bytes(s.replace(old, new).encode('utf-8'))
S = 'research/ae-scope-demo/PluginState.h'; E = 'research/ae-scope-demo/PluginEquipment.cpp'
sub(E, '#include <RE/E/EquippedWeaponData.h>\n', '#include <RE/E/EquippedWeaponData.h>\n#include <RE/B/BSResourceNiBinaryStream.h>\n')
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

    // The shapes in the model file of the modification that the settings belong to. The file is only read here, never
    // loaded as a model: a model loaded by the plugin stays in the game's model cache without its textures, and the
    // next weapon the game builds from it comes out purple or with parts missing.
    std::vector<ShapeKey> ShapesInFile(const std::vector<char>& bytes)
    {
        std::size_t at = 0;
        bool good = true;
        const auto skip = [&](std::size_t count) {
            good = good && count <= bytes.size() - at;
            if (good) { at += count; }
        };
        const auto read = [&]<class T>(T value) {
            const std::size_t from = at;
            skip(sizeof(T));
            if (good) { std::memcpy(&value, bytes.data() + from, sizeof(T)); }
            return value;
        };
        const auto text = [&](std::size_t length) {
            const std::size_t from = at;
            skip(length);
            std::string value = good ? std::string(bytes.data() + from, length) : std::string();
            return value.substr(0, value.find('\\0'));
        };
        // A count of things that take at least `each` bytes, so that a broken file can't ask for more than it holds.
        const auto count = [&](std::size_t value, std::size_t each) {
            good = good && value <= (bytes.size() - at) / each;
            return good ? value : std::size_t{ 0 };
        };

        while (good && read(char{}) != '\\n') {}
        read(std::uint32_t{});  // version
        read(std::uint8_t{});   // byte order
        read(std::uint32_t{});  // user version
        const std::size_t blocks = count(read(std::uint32_t{}), 6);
        const auto stream = read(std::uint32_t{});
        if (!good || stream != 130) {
            return {};  // not a Fallout 4 model
        }
        for (int i = 0; i < 4; ++i) {
            skip(read(std::uint8_t{}));  // export texts
        }
        std::vector<std::string> types(count(read(std::uint16_t{}), 4));
        for (auto& type : types) { type = text(read(std::uint32_t{})); }
        std::vector<std::uint16_t> typeOf(blocks);
        for (auto& type : typeOf) { type = read(std::uint16_t{}); }
        std::vector<std::uint32_t> sizes(blocks);
        for (auto& size : sizes) { size = read(std::uint32_t{}); }
        std::vector<std::string> strings(count(read(std::uint32_t{}), 4));
        read(std::uint32_t{});  // longest string
        for (auto& value : strings) { value = text(read(std::uint32_t{})); }
        skip(count(read(std::uint32_t{}), 4) * 4);  // groups

        std::vector<ShapeKey> shapes;
        for (std::size_t i = 0; good && i < blocks; ++i) {
            const std::size_t start = at;
            const std::size_t type = typeOf[i] & 0x7fff;
            if (type < types.size() && types[type].ends_with("TriShape")) {
                const auto name = read(std::int32_t{});
                skip(count(read(std::uint32_t{}), 4) * 4 + 4);  // extra data, controller
                skip(4 + 12 + 36 + 4 + 4);                      // flags, placement, collision
                skip(16 + 12 + 8);                              // bounds, skin/shader/alpha, vertex layout
                const auto triangles = read(std::uint32_t{});
                const auto vertices = read(std::uint16_t{});
                if (good && name >= 0 && static_cast<std::size_t>(name) < strings.size()) {
                    shapes.emplace_back(strings[name], triangles, vertices);
                }
            }
            at = start;
            skip(sizes[i]);
        }
        return shapes;
    }

    std::vector<ShapeKey> ScopeModelShapes(RE::TESForm* form)
    {
        if (!form || form->GetFormType() != RE::ENUM_FORM_ID::kOMOD) {
            return {};
        }
        const char* model = static_cast<RE::BGSMod::Attachment::Mod*>(form)->GetModel();
        if (!model || !*model) {
            return {};
        }
        const std::string path = std::string("Meshes\\\\") + model;
        RE::BSResourceNiBinaryStream file(path.c_str());
        if (!file || !file.stream || file.stream->totalSize == 0 || file.stream->totalSize > 64u * 1024 * 1024) {
            spdlog::warn("event=scope-model unreadable model={}", model);
            return {};
        }
        std::vector<char> bytes(file.stream->totalSize);
        std::uint64_t got{};
        if (file.stream->DoRead(bytes.data(), bytes.size(), got) != RE::BSResource::ErrorCode::kNone || got != bytes.size()) {
            spdlog::warn("event=scope-model short-read model={}", model);
            return {};
        }
        auto shapes = ShapesInFile(bytes);
        spdlog::info("event=scope-model shapes={} model={}", shapes.size(), model);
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
