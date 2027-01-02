#pragma once

// F4SE gives a DLL one place in the save. This lets several features share it: each feature's records come after a marker
// that names it. No game dependency, so it is tested without the game.

#include <cstdint>
#include <utility>

namespace SaveSections
{
	// A feature's records must use other types than this.
	inline constexpr std::uint32_t MARKER{ 'FEAT' };
	inline constexpr std::uint32_t MARKER_VERSION{ 1 };

	// One feature's part of the save. Works like F4SE's own interface, and has no more records where the next feature starts.
	template <class IO>
	class Section
	{
	public:
		explicit Section(const IO& a_io) :
			io(a_io)
		{}

		template <class... Args>
		bool OpenRecord(Args&&... a_args) const { return io.OpenRecord(std::forward<Args>(a_args)...); }
		template <class... Args>
		bool WriteRecord(Args&&... a_args) const { return io.WriteRecord(std::forward<Args>(a_args)...); }
		template <class... Args>
		bool WriteRecordData(Args&&... a_args) const { return io.WriteRecordData(std::forward<Args>(a_args)...); }
		template <class... Args>
		std::uint32_t ReadRecordData(Args&&... a_args) const { return io.ReadRecordData(std::forward<Args>(a_args)...); }
		template <class... Args>
		auto ResolveFormID(Args&&... a_args) const { return io.ResolveFormID(std::forward<Args>(a_args)...); }

		bool GetNextRecordInfo(std::uint32_t& a_type, std::uint32_t& a_version, std::uint32_t& a_length) const
		{
			if (done) {
				return false;
			}
			if (!io.GetNextRecordInfo(a_type, a_version, a_length)) {
				done = true;
				return false;
			}
			if (a_type == MARKER) {
				done = atMarker = true;
				return false;
			}
			return true;
		}

		// Goes past what is left of it. True if another feature's part follows.
		bool Finish() const
		{
			std::uint32_t type = 0, version = 0, length = 0;
			while (GetNextRecordInfo(type, version, length)) {}
			return atMarker;
		}

	private:
		const IO&    io;
		mutable bool done{ false };
		mutable bool atMarker{ false };
	};

	// Starts a feature's part.
	template <class IO>
	bool Begin(const IO& a_io, std::uint32_t a_id)
	{
		return a_io.OpenRecord(MARKER, MARKER_VERSION) && a_io.WriteRecordData(a_id);
	}

	// Calls a_load(id, section) for each part. The parts of features that are gone or switched off can be ignored.
	template <class IO, class F>
	void Load(const IO& a_io, F a_load)
	{
		for (bool more = Section<IO>{ a_io }.Finish(); more;) {
			std::uint32_t     id = 0;
			const bool        known = a_io.ReadRecordData(id) == sizeof(id);
			const Section<IO> section{ a_io };
			if (known) {
				a_load(id, section);
			}
			more = section.Finish();
		}
	}
}
