#include "SaveSections.h"
#include "SourceFolder.h"

#include <cstdio>
#include <cstring>
#include <vector>

#define CHECK(expr) do { if (!(expr)) { std::fprintf(stderr, "Failed at line %d: %s\n", __LINE__, #expr); return 1; } } while (false)

namespace
{
	// Keeps records as F4SE does: reading a record again starts after what was read, and going on skips the rest.
	struct Saved
	{
		struct Record
		{
			std::uint32_t          type, version;
			std::vector<std::byte> data;
		};
		mutable std::vector<Record> records;
		mutable std::size_t         next{ 0 };
		mutable std::size_t         read{ 0 };

		bool OpenRecord(std::uint32_t a_type, std::uint32_t a_version) const
		{
			records.push_back({ a_type, a_version, {} });
			return true;
		}
		bool WriteRecordData(const std::uint32_t& a_value) const
		{
			const auto bytes = reinterpret_cast<const std::byte*>(&a_value);
			records.back().data.insert(records.back().data.end(), bytes, bytes + sizeof(a_value));
			return true;
		}
		bool GetNextRecordInfo(std::uint32_t& a_type, std::uint32_t& a_version, std::uint32_t& a_length) const
		{
			if (next == records.size()) {
				return false;
			}
			read = 0;
			const auto& record = records[next++];
			a_type = record.type;
			a_version = record.version;
			a_length = static_cast<std::uint32_t>(record.data.size());
			return true;
		}
		std::uint32_t ReadRecordData(std::uint32_t& a_value) const
		{
			const auto& data = records[next - 1].data;
			if (data.size() - read < sizeof(a_value)) {
				return 0;
			}
			std::memcpy(&a_value, data.data() + read, sizeof(a_value));
			read += sizeof(a_value);
			return sizeof(a_value);
		}
	};
	using Section = SaveSections::Section<Saved>;

	void Write(const Saved& a_save, std::uint32_t a_type, std::uint32_t a_value)
	{
		const Section section{ a_save };
		section.OpenRecord(a_type, 1u);
		section.WriteRecordData(a_value);
	}

	std::vector<std::uint32_t> ReadAll(const Section& a_section)
	{
		std::vector<std::uint32_t> values;
		std::uint32_t              type = 0, version = 0, length = 0, value = 0;
		while (a_section.GetNextRecordInfo(type, version, length)) {
			if (a_section.ReadRecordData(value) == sizeof(value)) {
				values.push_back(value);
			}
		}
		return values;
	}
}

int main()
{
	using Values = std::vector<std::uint32_t>;

	Saved save;
	Write(save, 'OLD1', 9);  // records before any marker belong to nobody
	SaveSections::Begin(save, 'AAAA');
	Write(save, 'RECO', 1);
	Write(save, 'RECO', 2);
	SaveSections::Begin(save, 'BBBB');  // nothing to save
	SaveSections::Begin(save, 'CCCC');
	Write(save, 'RECO', 3);

	Values ids, a, b, c;
	SaveSections::Load(save, [&](std::uint32_t a_id, const Section& a_section) {
		ids.push_back(a_id);
		(a_id == 'AAAA' ? a : a_id == 'BBBB' ? b : c) = ReadAll(a_section);
		std::uint32_t type = 0, version = 0, length = 0;
		if (a_section.GetNextRecordInfo(type, version, length)) {
			ids.push_back(0);  // it went past its own end
		}
	});
	CHECK((ids == Values{ 'AAAA', 'BBBB', 'CCCC' }));
	CHECK((a == Values{ 1, 2 }));
	CHECK(b.empty());
	CHECK((c == Values{ 3 }));

	// A feature that is off, or stops early, doesn't shift the next one.
	save.next = 0;
	c.clear();
	SaveSections::Load(save, [&](std::uint32_t a_id, const Section& a_section) {
		std::uint32_t type = 0, version = 0, length = 0;
		if (a_id == 'AAAA') {
			a_section.GetNextRecordInfo(type, version, length);
		} else if (a_id == 'CCCC') {
			c = ReadAll(a_section);
		}
	});
	CHECK((c == Values{ 3 }));

	int calls = 0;
	SaveSections::Load(Saved{}, [&](std::uint32_t, const Section&) { ++calls; });
	CHECK(calls == 0);

	CHECK(SourceFolder::Of("plugins\\gunplay\\ammo-switch\\src\\main.cpp") == "ammo-switch");
	CHECK(SourceFolder::Of("D:\\a\\src\\list\\f4se/plugins/ui/hud/src/Draw.h") == "hud");
	CHECK(SourceFolder::Of("shared\\AmmoCounter.h") == "");
	CHECK(SourceFolder::Of("main.cpp") == "");
	CHECK(SourceFolder::Of("") == "");
	return 0;
}
