#pragma once

namespace Outfit
{
	enum class Action
	{
		standDown,
		refuse,
		install
	};

	constexpr Action Decide(bool a_module, bool a_registered, unsigned char a_opcode, bool a_targetMatches)
	{
		if (a_module || a_registered) {
			return Action::standDown;
		}
		return a_opcode == 0xE9 && a_targetMatches ? Action::install : Action::refuse;
	}
}
