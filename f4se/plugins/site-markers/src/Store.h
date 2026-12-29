#pragma once

// The markers of one worldspace or interior, and their file. No game code.

#include <nlohmann/json.hpp>

#include <algorithm>
#include <array>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

class Store
{
public:
	using Json = nlohmann::ordered_json;

	static constexpr const char* FORMAT{ "site-markers" };
	static constexpr int         VERSION{ 1 };

	Store() = default;

	// a_place describes the worldspace or interior. A file that can't be read is moved aside, never overwritten.
	// Returns false if that happened. Throws if it can't even be moved.
	bool Open(std::filesystem::path a_file, Json a_place)
	{
		file = std::move(a_file);
		place = std::move(a_place);
		state = {};
		history.clear();
		if (!std::filesystem::exists(file)) {
			return true;
		}
		try {
			std::ifstream in{ file, std::ios::binary };
			const auto    json = Json::parse(in);
			if (json.at("format") != FORMAT || json.at("version") != VERSION) {
				throw std::runtime_error("another format");
			}
			State read{ json.at("next").get<std::uint32_t>(), {} };
			for (const auto& marker : json.at("markers")) {
				// Everything that is used later, so that a bad file is noticed here.
				const auto id = marker.at("id").get<std::uint32_t>();
				(void)marker.at("note").get<std::string>();
				if (marker.at("points").empty()) {
					throw std::runtime_error("a marker without a point");
				}
				for (const auto& point : marker.at("points")) {
					(void)point.at("pos").get<std::array<float, 3>>();
				}
				read.next = std::max(read.next, id + 1);
				read.markers.push_back(marker);
			}
			state = std::move(read);
			return true;
		} catch (const std::exception&) {
			auto aside = file;
			for (int i = 1; std::filesystem::exists(aside); ++i) {
				aside = file;
				aside += ".unreadable-" + std::to_string(i);
			}
			std::filesystem::rename(file, aside);
			return false;
		}
	}

	// Returns the new marker's number. Numbers are never used twice in a file, also not after a marker is deleted.
	std::uint32_t Add(Json a_point, const std::string& a_time)
	{
		Remember();
		const auto id = state.next++;
		state.markers.push_back({ { "id", id }, { "note", "" }, { "created", a_time }, { "changed", a_time }, { "points", Json::array({ std::move(a_point) }) } });
		return id;
	}

	bool Extend(std::uint32_t a_id, Json a_point, const std::string& a_time)
	{
		if (!Find(a_id)) {
			return false;
		}
		Remember();
		auto& marker = *Find(a_id);
		marker["points"].push_back(std::move(a_point));
		marker["changed"] = a_time;
		return true;
	}

	// a_new: the note belongs to placing the marker, so both are undone together.
	bool SetNote(std::uint32_t a_id, const std::string& a_note, const std::string& a_time, bool a_new)
	{
		const auto found = Find(a_id);
		if (!found || (*found)["note"] == a_note) {
			return false;
		}
		if (!a_new) {
			Remember();
		}
		auto& marker = *Find(a_id);
		marker["note"] = a_note;
		marker["changed"] = a_time;
		return true;
	}

	bool Delete(std::uint32_t a_id)
	{
		if (!Find(a_id)) {
			return false;
		}
		Remember();
		std::erase_if(state.markers, [&](const Json& a_marker) { return a_marker["id"] == a_id; });
		return true;
	}

	bool Undo()
	{
		if (history.empty()) {
			return false;
		}
		const auto next = state.next;
		state = std::move(history.back());
		state.next = next;
		history.pop_back();
		return true;
	}

	// Through a second file, so a crash leaves either the old list or the new one. Throws if it fails.
	void Save() const
	{
		const Json json{ { "format", FORMAT }, { "version", VERSION }, { "place", place }, { "next", state.next }, { "markers", state.markers } };
		std::filesystem::create_directories(file.parent_path());
		auto fresh = file;
		fresh += ".new";
		{
			std::ofstream out{ fresh, std::ios::binary | std::ios::trunc };
			out.exceptions(std::ios::failbit | std::ios::badbit);
			// Text that is not UTF-8, such as a path in an old mod, must not stop the file from being written.
			out << json.dump(1, '\t', false, Json::error_handler_t::replace) << '\n';
		}
		std::filesystem::rename(fresh, file);
	}

	Json* Find(std::uint32_t a_id)
	{
		for (auto& marker : state.markers) {
			if (marker["id"] == a_id) {
				return &marker;
			}
		}
		return nullptr;
	}

	const std::vector<Json>&     Markers() const { return state.markers; }
	const std::filesystem::path& File() const { return file; }

private:
	struct State
	{
		std::uint32_t     next{ 1 };
		std::vector<Json> markers;
	};

	void Remember()
	{
		constexpr std::size_t MOST{ 50 };
		if (history.size() == MOST) {
			history.erase(history.begin());
		}
		history.push_back(state);
	}

	std::filesystem::path file;
	Json                  place;
	State                 state;
	std::vector<State>    history;
};
