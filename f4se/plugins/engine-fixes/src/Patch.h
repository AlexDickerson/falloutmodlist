#pragma once

// Changes the game's code only where it looks as expected. Addresses are Address Library numbers of 1.10.163 plus an offset.

namespace Patch
{
	using Bytes = std::initializer_list<std::uint8_t>;

	inline bool Matches(std::uintptr_t a_address, Bytes a_expected)
	{
		return std::equal(a_expected.begin(), a_expected.end(), reinterpret_cast<const std::uint8_t*>(a_address));
	}

	// Replaces bytes with as many others.
	inline bool Replace(std::uintptr_t a_address, Bytes a_expected, Bytes a_new)
	{
		return a_expected.size() == a_new.size() && Matches(a_address, a_expected) && REL::WriteSafe(a_address, a_new.begin(), a_new.size());
	}

	// Points a 5-byte call at another function. Works on top of another mod's hook too.
	template <class F>
	bool Call(std::uintptr_t a_address, F* a_hook, F*& a_original)
	{
		if (!Matches(a_address, { 0xE8 })) {
			return false;
		}
		a_original = reinterpret_cast<F*>(REL::GetTrampoline().write_call<5>(a_address, a_hook));
		return true;
	}

	// Machine code of our own, for places where the compiler can't be told which registers have to survive.
	class Code
	{
	public:
		Code& operator<<(Bytes a_bytes)
		{
			_bytes.insert(_bytes.end(), a_bytes);
			return *this;
		}

		Code& operator<<(std::uintptr_t a_value)
		{
			const auto from = reinterpret_cast<const std::uint8_t*>(&a_value);
			_bytes.insert(_bytes.end(), from, from + sizeof(a_value));
			return *this;
		}

		// Puts a call to this code over an instruction and fills up what is left of it.
		bool CallFrom(std::uintptr_t a_address, Bytes a_expected) const
		{
			if (a_expected.size() < CALL_SIZE || !Matches(a_address, a_expected) || !Write(a_address)) {
				return false;
			}
			return a_expected.size() == CALL_SIZE || REL::WriteSafeFill(a_address + CALL_SIZE, 0x90, a_expected.size() - CALL_SIZE);
		}

		// Puts a call to this code in place of the game's call, which it has to make by itself.
		bool InPlaceOfCall(std::uintptr_t a_address) const
		{
			return Matches(a_address, { 0xE8 }) && Write(a_address);
		}

	private:
		static constexpr std::size_t CALL_SIZE{ 5 };

		bool Write(std::uintptr_t a_address) const
		{
			const auto memory = REL::GetTrampoline().allocate(_bytes.size());
			if (!memory) {
				return false;
			}
			std::memcpy(memory, _bytes.data(), _bytes.size());
			REL::GetTrampoline().write_call<CALL_SIZE>(a_address, reinterpret_cast<std::uintptr_t>(memory));
			return true;
		}

		std::vector<std::uint8_t> _bytes;
	};

	// Where a 5-byte call goes.
	inline std::uintptr_t Target(std::uintptr_t a_call)
	{
		return a_call + 5 + *reinterpret_cast<const std::int32_t*>(a_call + 1);
	}
}
