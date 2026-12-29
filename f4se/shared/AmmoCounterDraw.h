#pragma once

namespace AmmoCounter
{
	constexpr bool NeedsDraw(bool a_show, bool a_redraw, bool a_added)
	{
		return a_show && (a_redraw || a_added);
	}
}
