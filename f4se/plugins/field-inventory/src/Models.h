#pragma once

// Gets the game's model files ready for the pages: what PrismaUI needs to show an item as the game does, and faint
// pictures for empty places. Main thread only.
namespace Models
{
	std::vector<std::uint8_t> ReadGameFile(const std::string& a_path);

	// The answer to a page that wants one of the game's interface files, to show the drawings in it (swf.js). Empty for other files.
	std::string Art(std::string_view a_file);

	// The path of a file as the game looks it up. Records leave the first folder out, and most model files don't.
	std::string GamePath(std::string_view a_folder, std::string a_path);

	// The points that a part's model plugs into, by Parts::PointName, such as "scope". a_file as the record has it. Any thread.
	std::vector<std::string> Needs(const std::string& a_file);

	// True if a cut-out texture leaves nothing that a_limit lets through. Any thread.
	bool SeeThrough(const std::string& a_texture, std::uint8_t a_limit);

	// The page asks how to show an item, by its model files and, after a ">", its material swap records. A second ">" with
	// "standing" after it asks for a person or a creature: posed by its bones, and facing the camera. "built" is for a robot,
	// whose first file is its skeleton and the others its parts, which are put together too. The answer has
	// the files for PrismaUI and the materials to swap. Some of those are our own copies, because PrismaUI doesn't
	// color from palettes. Where a copy can't be made, metal comes out nearly white, so then the answer says to darken
	// the picture. A part ">also:path|path" asks where each file of a gun shows in the picture ("at" in the answer), and
	// where these other files would show if they were on it.
	std::string Prepare(std::string_view a_text);

	// The model files of the Rig tab's character and its pouches (RigFigure.h), made from the installed models, as JSON:
	// {"figure":[..],"empty":[..],..}. What a mod that isn't installed would bring is left out.
	std::string Rig();

	// The character again for the game to draw, as plain meshes (Static.h), by their paths under meshes.
	const std::vector<std::string>& RigStatic();

	// A copy of a game mesh under a name of our own, so that it is loaded apart from the original. By its path under
	// meshes, or empty if the game's file can't be read.
	std::string Apart(const std::string& a_file);

	// The page wants a faint picture of a model for an empty place: its name, "side", "front" or "top", how large, and then one
	// or more sets of model files. The first set that is installed is drawn.
	// Empty if the request can't be read.
	std::string Faint(std::string_view a_text);
}
