#pragma once

namespace ViewRules
{
	using Provider = bool (*)();

	inline bool Locked(Provider a_provider)
	{
		return a_provider && a_provider();
	}

	struct Locks
	{
		bool reload;
		bool prone;

		bool BlockThirdPerson() const { return reload || prone; }
		bool BlockFirstPerson() const { return reload; }
	};

	// The game can register a held frame or even a release as a new toggle.
	// Swallow the rest of a blocked gesture. A fresh down also recovers from
	// a release lost to a menu. ZoomOut only acts on a fresh down.
	class Toggle
	{
	public:
		bool Block(bool a_locked, bool a_justPressed, bool a_pressed)
		{
			const bool block = a_locked || (_discard && !a_justPressed);
			_discard = block && a_pressed;
			return block;
		}

	private:
		bool _discard{ false };
	};
}
