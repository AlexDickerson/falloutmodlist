#pragma once

namespace Outfit
{
	enum class Action
	{
		standDown,
		refuse,
		install
	};

	constexpr Action Decide(bool a_module, bool a_registered, bool a_originalCall)
	{
		if (a_module || a_registered) {
			return Action::standDown;
		}
		return a_originalCall ? Action::install : Action::refuse;
	}
}
