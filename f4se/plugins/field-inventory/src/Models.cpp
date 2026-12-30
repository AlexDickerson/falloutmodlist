#include "Models.h"
#include "RigFigure.h"
#include "Static.h"

#include "Bake.h"
#include "Ghost.h"
#include "Json.h"
#include "Palette.h"
#include "Parts.h"
#include "Pose.h"

#include <fstream>
#include <map>
#include <mutex>
#include <set>

namespace
{
	using Models::GamePath;
	using Models::ReadGameFile;

	constexpr float GLOW = 0.12f;  // how much of the HUD color a hovered part gives off

	std::uint64_t Hash(std::span<const std::uint8_t> a_data)
	{
		std::uint64_t hash = 14695981039346656037u;
		for (const auto byte : a_data) {
			hash = (hash ^ byte) * 1099511628211u;
		}
		return hash;
	}

	// The bench draws the same parts again and again, and reading and parsing them holds up the game. So what was read is
	// kept, up to a limit. Only one thread asks for models.
	struct Cached
	{
		std::vector<std::uint8_t>   bytes;
		std::optional<Parts::Model> model;  // of a mesh as it is in the file
		bool                        parsed = false;
	};
	constexpr std::size_t         CACHE_LIMIT = 96 << 20;  // of file bytes
	std::map<std::string, Cached> cache;
	std::size_t                   cacheSize = 0;

	// What the cache holds for a file of the game. A file that can't be read is looked for again the next time.
	Cached& Read(const std::string& a_path)
	{
		static Cached none;
		if (const auto found = cache.find(a_path); found != cache.end()) {
			return found->second;
		}
		auto bytes = ReadGameFile(a_path);
		if (bytes.empty()) {
			none = {};
			return none;
		}
		cacheSize += bytes.size();
		auto& entry = cache[a_path];
		entry.bytes = std::move(bytes);
		return entry;
	}

	const std::optional<Parts::Model>& ReadMesh(const std::string& a_path)
	{
		auto& entry = Read(a_path);
		if (!entry.parsed && !entry.bytes.empty()) {
			entry.model = Parts::ReadModel(entry.bytes);
			entry.parsed = true;
		}
		return entry.model;
	}

	// Writes a file for PrismaUI into the Data folder, unless it is there already. False if the game can't read it.
	bool Store(const std::string& a_path, const std::vector<std::uint8_t>& a_data)
	{
		if (ReadGameFile(a_path) == a_data) {
			return true;
		}
		const std::filesystem::path file{ "Data\\" + a_path };
		std::error_code             error;
		std::filesystem::create_directories(file.parent_path(), error);
		// Under another name first, so that a crash or a full disk never leaves half a file under this one.
		auto part = file;
		part += ".part";
		bool whole = false;
		{
			std::ofstream out{ part, std::ios::binary | std::ios::trunc };
			out.write(reinterpret_cast<const char*>(a_data.data()), static_cast<std::streamsize>(a_data.size()));
			out.close();
			whole = out.good();
		}
		if (whole) {
			std::filesystem::rename(part, file, error);
		}
		if (ReadGameFile(a_path) == a_data) {
			return true;
		}
		REX::WARN("the game can't read {}, which was just written", file.string());
		return false;
	}

	// Stores the model that tells PrismaUI where the parts go, named after what is in it. Empty if that fails.
	std::string StorePlaces(const std::vector<Parts::Point>& a_places)
	{
		const auto data = Parts::WriteModel(a_places);
		const auto name = std::format("FieldInventory\\{:016x}.nif", Hash(data));
		return Store("meshes\\" + name, data) ? name : std::string{};
	}

	// Stores a copy of a material with the colors that the game would take from a palette, and returns its name.
	// The first time takes a moment, because the texture has to be made. Empty if that fails.
	std::string StoreColored(const std::vector<std::uint8_t>& a_material)
	{
		static std::map<std::uint64_t, std::string> done;  // failures too, so that they aren't tried forever
		static std::map<std::uint64_t, int>         missed;
		const auto                                  hash = Hash(a_material);
		if (const auto found = done.find(hash); found != done.end()) {
			return found->second;
		}
		auto&      name = done[hash];
		const auto material = Palette::Read(a_material);
		if (!material) {
			REX::WARN("colors: a material uses a palette in a way that the panel can't read");
			return name;
		}
		// Named after what goes into it too, so that a changed color texture or palette makes a new one.
		auto from = a_material;
		for (const auto& source : { material->color, material->palette }) {
			const auto bytes = ReadGameFile(GamePath("textures\\", source));
			from.insert(from.end(), bytes.begin(), bytes.end());
		}
		const auto made = Hash(from);
		const auto texture = std::format("FieldInventory/{:016x}.dds", made);
		const auto texturePath = GamePath("textures\\", texture);
		if (ReadGameFile(texturePath).empty()) {
			auto picture = BakeColors(GamePath("textures\\", material->color), GamePath("textures\\", material->palette), material->row);
			if (!picture) {
				// The texture may only not be there yet, so the next two askers try again.
				if (++missed[hash] < 3) {
					done.erase(hash);
					return {};
				}
				return name;
			}
			std::array<std::uint64_t, 4> sum{};
			for (std::size_t i = 0; i < picture->pixels.size(); ++i) {
				sum[i % 4] += picture->pixels[i];
			}
			const auto count = std::max<std::size_t>(picture->pixels.size() / 4, 1);
			REX::INFO("colors: made {} from {}, average {} {} {}", texture, material->color, sum[0] / count, sum[1] / count, sum[2] / count);
			if (!Store(texturePath, Palette::WriteDds(std::move(picture->pixels), picture->width, picture->height))) {
				return name;
			}
		}
		const auto copy = std::format("FieldInventory/{:016x}.bgsm", made);
		if (Store(GamePath("materials\\", copy), Palette::WithColor(a_material, texture))) {
			name = copy;
		}
		return name;
	}

	// What someone's own hair and skin look like. Figure.cpp writes it next to the material swaps.
	struct Looks
	{
		std::optional<float>                       hair;  // the row of the hair's palette
		std::optional<std::array<std::uint8_t, 3>> skin;
	};

	// "h0.530" and "sE0B090"
	Looks ReadLooks(std::string_view a_swaps)
	{
		Looks out;
		for (const auto piece : std::views::split(a_swaps, ',')) {
			const std::string_view text{ piece.begin(), piece.end() };
			const auto             end = text.data() + text.size();
			if (text.starts_with('h')) {
				float row = -1;
				std::from_chars(text.data() + 1, end, row);
				if (row >= 0 && row <= 1) {
					out.hair = row;
				}
			} else if (text.starts_with('s')) {
				std::uint32_t color = 0;
				if (std::from_chars(text.data() + 1, end, color, 16).ptr == end) {
					out.skin = { static_cast<std::uint8_t>(color >> 16), static_cast<std::uint8_t>(color >> 8), static_cast<std::uint8_t>(color) };
				}
			}
		}
		return out;
	}

	// Stores a copy of a skin material in someone's skin color, and returns its name. Empty if that fails.
	// The game lays the color over the bare texture while drawing. This is the soft light formula of Skyrim's
	// shader for faces; that Fallout 4 does the same is a guess, so compare with the game.
	std::string StoreTinted(const std::vector<std::uint8_t>& a_material, const std::array<std::uint8_t, 3>& a_color)
	{
		static std::map<std::uint64_t, std::string> done;
		auto                                        both = a_material;
		both.insert(both.end(), a_color.begin(), a_color.end());
		const auto hash = Hash(both);
		if (const auto found = done.find(hash); found != done.end()) {
			return found->second;
		}
		auto&         name = done[hash];
		Parts::Reader in{ a_material, Palette::NAMES };
		const auto    skin = in.text();
		if (!in.ok || skin.empty() || a_material.size() < 8 || a_material[4] > 2) {
			return name;
		}
		const auto bytes = ReadGameFile(GamePath("textures\\", skin));
		both.insert(both.end(), bytes.begin(), bytes.end());
		const auto made = Hash(both);
		const auto texture = std::format("FieldInventory/{:016x}.dds", made);
		if (ReadGameFile(GamePath("textures\\", texture)).empty()) {
			auto picture = ReadPicture(GamePath("textures\\", skin), 1024);
			if (!picture) {
				return name;
			}
			for (std::size_t i = 0; i < picture->pixels.size(); ++i) {
				if (i % 4 != 3) {
					const float bare = picture->pixels[i] / 255.0f;
					const float over = a_color[i % 4] / 255.0f;
					picture->pixels[i] = static_cast<std::uint8_t>(std::clamp(bare * bare + 2 * over * bare * (1 - bare), 0.0f, 1.0f) * 255.0f + 0.5f);
				}
			}
			REX::INFO("skin: made {} from {} with color {} {} {}", texture, skin, a_color[0], a_color[1], a_color[2]);
			if (!Store(GamePath("textures\\", texture), Palette::WriteDds(std::move(picture->pixels), picture->width, picture->height))) {
				return name;
			}
		}
		const auto copy = std::format("FieldInventory/{:016x}.bgsm", made);
		if (Store(GamePath("materials\\", copy), Palette::WithColor(a_material, texture))) {
			name = copy;
		}
		return name;
	}

	struct Swap
	{
		std::string material;
		float       row;  // of the palette, if it is from 0 to 1
	};

	// What the material swap records with these form IDs put in place of each material.
	std::map<std::string, Swap> ReadSwaps(std::string_view a_forms)
	{
		std::map<std::string, Swap> out;
		for (const auto piece : std::views::split(a_forms, ',')) {
			const std::string_view text{ piece.begin(), piece.end() };
			std::uint32_t          id = 0;
			std::from_chars(text.data(), text.data() + text.size(), id, 16);
			const auto form = RE::TESForm::GetFormByID(id);
			if (!form || !form->Is(RE::ENUM_FORM_ID::kMSWP)) {
				continue;
			}
			for (const auto& [from, to] : static_cast<const RE::BGSMaterialSwap*>(form)->swapMap) {
				if (!from.empty() && !to.swapMaterial.empty()) {
					out.insert_or_assign(Palette::SwapKey(from.c_str()), Swap{ to.swapMaterial.c_str(), to.colorRemappingIndex });
				}
			}
		}
		return out;
	}

	// True if the game shows nothing of what has this material: its texture is see-through all over. Some guns hide
	// the parts that don't belong to the fitted barrel this way. PrismaUI would show them.
	bool Invisible(const std::vector<std::uint8_t>& a_material)
	{
		const auto limit = Parts::CutOut(a_material);
		if (!limit) {
			return false;
		}
		Parts::Reader in{ a_material, a_material[4] < 10 ? Palette::NAMES : Palette::NAMES - 4 };
		in.take(a_material[4] >= 6 ? 1 : 0);
		const auto texture = in.text();
		return in.ok && !texture.empty() && Models::SeeThrough(texture, limit);
	}
}

namespace Models
{
	std::string Art(std::string_view a_file)
	{
		if (!a_file.ends_with(".swf")) {
			return {};
		}
		const auto file = ReadGameFile(GamePath("interface\\", std::string{ a_file }));
		REX::INFO("drawing {}: {} bytes", a_file, file.size());
		// Without the file the page leaves the drawing out.
		return std::format("{{\"name\":{},\"file\":\"{}\"}}", JsonText(a_file), Base64(file.data(), file.size()));
	}

	std::vector<std::uint8_t> ReadGameFile(const std::string& a_path)
	{
		const auto drain = [](RE::BSResourceNiBinaryStream& a_stream) {
			std::vector<std::uint8_t>     out;
			std::array<std::uint8_t, 8192> buffer;
			while (a_stream && out.size() < 64 << 20) {
				const auto got = a_stream.DoRead(buffer.data(), buffer.size());
				if (got == 0) {
					break;
				}
				out.insert(out.end(), buffer.begin(), buffer.begin() + got);
			}
			return out;
		};
		RE::BSResourceNiBinaryStream stream{ a_path.c_str() };
		auto                         out = drain(stream);
		if (out.empty()) {
			// The game may not know yet about a file that was written after it started.
			const std::unique_ptr<RE::BSResourceNiBinaryStream> again{ RE::BSResourceNiBinaryStream::BinaryStreamWithRescan(a_path.c_str()) };
			if (again) {
				out = drain(*again);
			}
		}
		return out;
	}

	std::string GamePath(std::string_view a_folder, std::string a_path)
	{
		std::ranges::replace(a_path, '/', '\\');
		const auto start = std::ranges::search(a_path, a_folder, [](char a_left, char a_right) { return std::tolower(static_cast<unsigned char>(a_left)) == a_right; });
		return start.empty() ? std::format("{}{}", a_folder, a_path) : std::string{ start.begin(), a_path.end() };
	}

	std::vector<std::string> Needs(const std::string& a_file)
	{
		static std::mutex                                      lock;
		static std::map<std::string, std::vector<std::string>> known;
		const std::scoped_lock                                 guard{ lock };
		const auto                                             path = GamePath("meshes\\", a_file);
		const auto [entry, added] = known.try_emplace(path);
		if (added) {
			if (auto model = Parts::ReadModel(ReadGameFile(path))) {
				entry->second = std::move(model->needs);
			} else {
				REX::WARN("models: can't tell what {} plugs into", path);
			}
		}
		return entry->second;
	}

	bool SeeThrough(const std::string& a_texture, std::uint8_t a_limit)
	{
		static std::mutex                          lock;
		static std::map<std::string, std::uint8_t> strongest;  // by path
		const auto                                 path = GamePath("textures\\", a_texture);
		std::optional<std::uint8_t>                most;
		{
			const std::scoped_lock guard{ lock };
			if (const auto found = strongest.find(path); found != strongest.end()) {
				most = found->second;
			}
		}
		if (!most) {
			most = std::uint8_t{ 255 };
			if (const auto picture = ReadPicture(path, 256)) {
				most = std::uint8_t{ 0 };
				for (std::size_t i = 3; i < picture->pixels.size(); i += 4) {
					most = std::max(*most, picture->pixels[i]);
				}
			}
			REX::INFO("cut-out texture {}: strongest spot {}, limit {}", path, *most, a_limit);
			const std::scoped_lock guard{ lock };
			strongest.insert_or_assign(path, *most);
		}
		return *most * 4 < a_limit;  // well below, because the picture is a smaller copy that evens out small spots
	}

	namespace
	{
		std::vector<std::string> rigStatic[2];  // by sex, the female second
	}

	bool Female()
	{
		const auto* const player = RE::PlayerCharacter::GetSingleton();
		auto* const       npc = player ? player->GetNPC() : nullptr;
		return npc && npc->GetSex() == RE::SEX::kFemale;
	}

	const std::vector<std::string>& RigStatic()
	{
		Rig();
		return rigStatic[Female()];
	}

	std::string Rig()
	{
		const bool         female = Female();
		static std::string cache[2];  // the same every time
		auto&              made = cache[female];
		if (!made.empty()) {
			return made;
		}
		std::string out;
		for (const auto& [name, items] : RigFigure::Sets(female)) {
			std::string files;
			for (const auto& item : items) {
				const auto found = RigFigure::Make(ReadGameFile(GamePath("meshes\\", item.file)), item);
				if (!found) {
					REX::WARN("rig: {} is missing or can't be read", item.file);
					continue;
				}
				const auto stored = std::format("FieldInventory\\{:016x}.nif", Hash(*found));
				if (Store("meshes\\" + stored, *found)) {
					files += (files.empty() ? "" : ",") + JsonText(stored);
				}
				if (std::string_view{ name } != "figure") {
					continue;
				}
				auto plain = *found;
				if (!Static::Apply(plain)) {
					REX::WARN("rig: {} can't be made a plain mesh", item.file);
					continue;
				}
				const auto copy = std::format("FieldInventory\\{:016x}.nif", Hash(plain));
				if (Store("meshes\\" + copy, plain)) {
					rigStatic[female].push_back(copy);
				}
			}
			out += std::format("{}\"{}\":[{}]", out.empty() ? "{" : ",", name, files);
		}
		made = out + "}";
		return made;
	}

	std::string Prepare(std::string_view a_text)
	{
		const auto                start = std::chrono::steady_clock::now();
		std::vector<std::string>  files;
		std::vector<Parts::Model> parts;
		std::vector<std::string>  from;  // the file the page asked for, by part
		std::vector<std::pair<std::string, std::size_t>> drawn;  // the file that is drawn for it, and its place among the files
		std::string               swaps;
		std::size_t               pale = 0;
		std::size_t               shapes = 0;
		std::size_t               hidden = 0;
		const auto                asked = a_text;
		if (cacheSize > CACHE_LIMIT) {  // only here, so that nothing in use goes away
			cache.clear();
			cacheSize = 0;
		}
		const bool                worn = a_text.starts_with('*');
		a_text.remove_prefix(worn);
		const auto                split = a_text.find('>');
		const auto                rest = split == a_text.npos ? std::string_view{} : a_text.substr(split + 1);
		const auto                changes = ReadSwaps(rest.substr(0, rest.find('>')));
		const bool                built = rest.ends_with(">built");
		const bool                standing = built || rest.ends_with(">standing");
		const auto                looks = worn ? ReadLooks(rest) : Looks{};
		// ">also:path|path" asks where each file shows, and where these would, if they were on the gun.
		const auto                alsoAt = rest.find(">also:");
		const bool                spots = alsoAt != rest.npos;
		std::vector<std::string_view> ownSwaps;  // by file, empty for most
		for (const auto piece : std::views::split(a_text.substr(0, split), '|')) {
			// "path^swaps": a piece of power armor. Its swaps are its own, and other pieces have materials of the same
			// names, so what changes is written into its copy of the model instead of being asked of PrismaUI.
			const std::string_view token{ piece.begin(), piece.end() };
			const auto             mark = token.find('^');
			files.emplace_back(token.substr(0, mark));
			ownSwaps.emplace_back(mark == token.npos ? std::string_view{} : token.substr(mark + 1));
		}
		std::vector<std::vector<std::uint8_t>> models;
		for (const auto& file : files) {
			models.push_back(Read(GamePath("meshes\\", file)).bytes);  // a copy, which a pose may change
		}
		const auto places = built ? Pose::Build(models) : std::vector<std::optional<Parts::Transform>>(files.size(), Parts::Transform{});
		const auto inputs = files;
		for (std::size_t i = 0; i < files.size(); ++i) {
			auto& file = files[i];
			auto& model = models[i];
			if (!places[i]) {
				if (i != 0) {
					REX::INFO("model {} isn't shown, because it goes nowhere or something else took its place", file);
				}
				file.clear();
				continue;
			}
			bool changed = false;
			if (standing) {
				constexpr Parts::Transform turned{ { { { -1, 0, 0 }, { 0, -1, 0 }, { 0, 0, 1 } } } };  // to face the camera
				changed = Pose::Apply(model, Parts::Join(turned, *places[i]));
				if (!changed) {
					REX::WARN("model {} can't be put in its pose", file);
				}
			}
			const bool apart = !ownSwaps[i].empty();
			const auto own = ReadSwaps(ownSwaps[i]);
			std::vector<std::pair<std::string, std::string>> renamed;
			bool       settled = worn && Parts::Settle(model);
			// Only a pose and worn things change the copy.
			auto       part = worn || standing ? Parts::ReadModel(model) : ReadMesh(GamePath("meshes\\", inputs[i]));
			if (!part) {
				REX::WARN("model {} can't be read", file);
				continue;
			}
			if (worn && part->hangs == "PipboyBone") {
				const auto skeleton = ReadGameFile("meshes\\actors\\character\\characterassets\\skeleton.nif");
				if (Parts::Hang(model, skeleton)) {
					settled = true;
				} else {
					REX::WARN("{} has no place on the wrist: the skeleton can't be read", file);
				}
			}
			if (changed) {
				const auto count = part->shapes.size();
				for (const auto& piece : part->pieces) {
					const auto shape = std::ranges::find(part->shapes, piece.flags, &Parts::Shape::flags);
					if (Pose::Gore(file, piece.name, shape == part->shapes.end() ? std::string{} : shape->material)) {
						model[piece.flags] |= 1;
						if (shape != part->shapes.end()) {
							part->shapes.erase(shape);
						}
					}
				}
				hidden += count - part->shapes.size();
			}
			bool                  palette = false;
			std::set<std::string> unseen;
			for (const auto& material : part->materials) {
				const auto key = Palette::SwapKey(material);
				auto       data = Read(GamePath("materials\\", material)).bytes;
				auto       kind = Parts::ReadMaterial(data);
				std::string instead;
				const auto& chosen = own.contains(key) ? own : changes;
				if (const auto change = chosen.find(key); change != chosen.end()) {
					auto       other = Read(GamePath("materials\\", change->second.material)).bytes;
					const auto otherKind = Parts::ReadMaterial(other);
					if (otherKind != Parts::Material::kUnreadable) {
						data = std::move(other);
						kind = otherKind;
						instead = change->second.material;
						if (kind == Parts::Material::kPalette && change->second.row >= 0 && change->second.row <= 1 && Palette::Read(data)) {
							Palette::SetRow(data, change->second.row);
						}
					} else {
						REX::WARN("material {}, which replaces {}, is missing or in a format that PrismaUI doesn't read", change->second.material, material);
					}
				}
				const bool person = key.starts_with("actors/character/");
				if (looks.hair && person && key.contains("hair") && kind == Parts::Material::kPalette && Palette::Read(data)) {
					Palette::SetRow(data, *looks.hair);
				}
				if (Invisible(data)) {
					unseen.insert(key);
				} else if (looks.skin && person && key.contains("skin") && kind == Parts::Material::kPlain) {
					if (auto copy = StoreTinted(data, *looks.skin); !copy.empty()) {
						instead = std::move(copy);
					}
				} else if (kind == Parts::Material::kPalette) {
					if (auto copy = StoreColored(data); !copy.empty()) {
						instead = std::move(copy);
					} else {
						palette = true;
					}
				}
				if (!instead.empty() && apart) {
					// with the folder in front if the name it replaces had it
					const bool prefixed = key.size() < material.size() && Palette::SwapKey(instead).size() == instead.size();
					renamed.emplace_back(material, prefixed ? "Materials\\" + instead : instead);
				} else if (!instead.empty()) {
					swaps += std::format("{}{}|{}", swaps.empty() ? "" : ";", key, instead);
				}
				if (kind == Parts::Material::kUnreadable) {
					REX::WARN("material {} is missing or in a format that PrismaUI doesn't read", material);
				}
			}
			const auto gone = std::erase_if(part->shapes, [&](const Parts::Shape& a_shape) {
				if (!unseen.contains(Palette::SwapKey(a_shape.material))) {
					return false;
				}
				model[a_shape.flags] |= 1;
				return true;
			});
			hidden += gone;
			for (const auto& [from, to] : renamed) {
				settled = Parts::Rename(model, from, to) || settled;
			}
			if (gone || changed || settled) {
				const auto name = std::format("FieldInventory\\{:016x}.nif", Hash(model));
				if (Store("meshes\\" + name, model)) {
					file = name;
				}
			}
			shapes += part->shape;
			pale += part->shape && palette;
			parts.push_back(std::move(*part));
			from.push_back(inputs[i]);
			drawn.emplace_back(file, i);
		}

		std::string at;
		std::string framed;  // how large PrismaUI takes the gun to be, and where its middle is, to the right and up
		if (const auto frame = spots ? Parts::Framed(parts) : std::nullopt) {
			const auto outline = Parts::Outline(*frame, parts);
			std::array<float, 3> middle{};
			for (std::size_t to = 0; to < 3; ++to) {
				for (std::size_t axis = 0; axis < 3; ++axis) {
					middle[to] += frame->orient[to][axis] * frame->middle[axis];
				}
			}
			framed = std::format("{:.4f},{:.4f},{:.4f}", frame->radius, middle[0], middle[2]);
			const auto add = [&](const std::string& a_file, const std::optional<Parts::Rect>& a_rect) {
				if (a_rect) {
					// How far up and down the gun reaches there. Past that a mark isn't covered by the gun.
					const auto  gun = Parts::Cross(outline, a_rect->high[0]);
					const float above = gun ? (std::min)((*gun)[0], a_rect->high[1]) : a_rect->high[1];
					const float below = gun ? (std::max)((*gun)[1], a_rect->low[1]) : a_rect->low[1];
					at += std::format("{}{}:[{:.4f},{:.4f},{:.4f},{:.4f},{:.4f},{:.4f},{:.4f},{:.4f},{:.4f},{:.4f}]", at.empty() ? "" : ",", JsonText(a_file), a_rect->left, a_rect->top, a_rect->right, a_rect->bottom,
						a_rect->high[0], a_rect->high[1], a_rect->low[0], a_rect->low[1], above, below);
				}
			};
			const auto placed = Parts::Assemble(parts);
			// What each part plugs into, to explain a line that goes to the wrong place.
			for (std::size_t i = 1; i < parts.size(); ++i) {
				const auto spot = placed[i] ? placed[i]->move : parts[i].own.move;
				REX::INFO("part {}: needs {}, {} at {:.1f} {:.1f} {:.1f}, {} shapes", from[i], parts[i].needs.empty() ? std::string{ "nothing" } : parts[i].needs.front(),
					placed[i] ? "placed" : "not placed", spot[0], spot[1], spot[2], parts[i].shapes.size());
			}
			for (std::size_t i = 0; i < parts.size(); ++i) {
				// A part that nothing offers a place is drawn in the middle of the gun, out of sight. No line goes there.
				if (i == 0 || parts[i].needs.empty() || placed[i]) {
					add(from[i], Parts::OnScreen(*frame, parts[i], Parts::Start(parts[i], placed[i])));
				}
			}
			for (const auto piece : std::views::split(rest.substr(alsoAt + 6), '|')) {
				const std::string file{ piece.begin(), piece.end() };
				static const std::optional<Parts::Model> nothing;
				const auto&       other = file.empty() ? nothing : ReadMesh(GamePath("meshes\\", file));
				if (!other || std::ranges::contains(from, file)) {
					continue;
				}
				auto with = parts;
				with.push_back(*other);
				// Without a place of its own it shows nowhere.
				if (const auto where = Parts::Assemble(with).back()) {
					add(file, Parts::Spare(*frame, *other, Parts::Start(*other, where), outline));
				}
			}
		}

		// A copy of each part of a gun on the bench that glows, for the page to draw while the mouse is on it.
		std::string lit;
		if (spots) {
			std::array<float, 3> color{};
			const std::array     names{ "iHUDColorR:Interface", "iHUDColorG:Interface", "iHUDColorB:Interface" };
			const std::array     usual{ 18, 255, 21 };
			for (std::size_t i = 0; i < color.size(); ++i) {
				const auto setting = RE::GetINISetting(names[i]);
				color[i] = std::clamp(setting ? setting->GetInt() : usual[i], 0, 255) / 255.0f * GLOW;
			}
			for (std::size_t i = 0; i < parts.size(); ++i) {
				const auto& [file, place] = drawn[i];
				// Made once for each file and color. It stays on the disk, under a name after what is in it.
				static std::map<std::pair<std::string, std::array<float, 3>>, std::string> made;  // empty if it can't glow
				const auto [entry, first] = made.try_emplace({ file, color });
				if (first) {
					auto copy = models[place];
					if (Parts::Glow(copy, color)) {
						const auto name = std::format("FieldInventory\\{:016x}.nif", Hash(copy));
						if (Store("meshes\\" + name, copy)) {
							entry->second = name;
						}
					}
				}
				if (!entry->second.empty()) {
					lit += std::format("{}{}:[{},{}]", lit.empty() ? "" : ",", JsonText(from[i]), JsonText(file), JsonText(entry->second));
				}
			}
		}

		std::string list;
		if (shapes > 1 && !standing) {  // what stands is in its place already
			if (const auto joints = Parts::Places(parts); !joints.empty()) {
				if (const auto file = StorePlaces(joints); !file.empty()) {
					list = JsonText(file);
				}
			}
		}
		std::erase(files, std::string{});
		for (const auto& file : files) {
			list += (list.empty() ? "" : ",") + JsonText(file);
		}
		const auto fill = Parts::Filled(parts);
		auto       json = std::format("{{\"key\":{},\"files\":[{}],\"swaps\":{},\"dim\":{},\"along\":{:.3f},\"across\":{:.3f},\"at\":{{{}}},\"frame\":[{}],\"lit\":{{{}}}}}",
			JsonText(asked), list, JsonText(swaps), pale * 2 > shapes, fill.along, fill.across, at, framed, lit);
		REX::INFO("models: {} parts, {} pale, {} hidden, {} materials swapped, fills {:.2f} x {:.2f}, {} ms, {}", shapes, pale, hidden, std::ranges::count(swaps, '|'), fill.along, fill.across,
			std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now() - start).count(), list);
		return json;
	}

	std::string Faint(std::string_view a_text)
	{
		const auto               start = std::chrono::steady_clock::now();
		std::vector<std::string> fields;
		for (const auto field : std::views::split(a_text, '>')) {
			fields.emplace_back(field.begin(), field.end());
		}
		if (fields.size() < 4) {
			return {};
		}
		const auto    size = static_cast<std::uint32_t>(std::clamp(std::atoi(fields[2].c_str()), 16, 1024));
		Ghost::Mask   mask;
		std::string   used;
		for (std::size_t i = 3; i < fields.size() && mask.strength.empty(); ++i) {
			std::vector<std::vector<std::uint8_t>> files;
			for (const auto file : std::views::split(fields[i], '|')) {
				files.push_back(ReadGameFile(GamePath("meshes\\", std::string(file.begin(), file.end()))));
				if (files.back().empty()) {
					break;
				}
			}
			mask = Ghost::Draw(files, fields[1] == "side" ? Ghost::View::kSide : fields[1] == "top" ? Ghost::View::kTop : Ghost::View::kFront, size, size);
			used = fields[i];
		}
		// Without a picture the page keeps its own drawing.
		auto json = std::format("{{\"name\":{},\"width\":{},\"height\":{},\"mask\":\"{}\"}}", JsonText(fields[0]), mask.width, mask.height, Base64(mask.strength.data(), mask.strength.size()));
		REX::INFO("ghost {}: {} x {}, {} ms, {}", fields[0], mask.width, mask.height,
			std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now() - start).count(), mask.strength.empty() ? "no model found" : used);
		return json;
	}
}
