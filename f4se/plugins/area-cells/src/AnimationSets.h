#pragma once

// More than 127 sets of animations at once. A set is what one kind of actor needs for one kind of gun. The game numbers the
// sets from 1 to 127 and each of their nodes with set * 512 + n in 16 bits. With no number left it crashes. The numbers
// only have to be different, nothing takes them apart again. Most sets need far fewer than 512, so here each gets a run
// that fits, once it has loaded and its nodes can be counted.
namespace AnimationSets
{
	bool Install();

	std::uint32_t Used();  // sets the game has loaded or is loading
	std::string   Status();
}
