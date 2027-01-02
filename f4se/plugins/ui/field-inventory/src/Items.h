#pragma once

// What the pages show of an item: its name, numbers, attachments and models, as JSON. It takes any inventory, so the
// player's own list and the screens for containers and vendors show the same rows and cards. Main thread only.
namespace Items
{
	// What a row on the page stands for. The stack may be gone, so look it up before reading it.
	struct Row
	{
		RE::TESBoundObject*                object;
		const RE::BGSInventoryItem::Stack* stack;
	};

	// Once, after the game has loaded its data.
	void Start();

	// The game's own weapon type keywords. Attachments can change them, a stock turning a pistol into a rifle for one.
	bool HasType(const RE::TESObjectWEAP& a_weapon, const RE::TESObjectWEAP::InstanceData& a_data, RE::TESFormID a_keyword);

	// The damage of the explosion a projectile ends in, 0 for one that doesn't explode.
	float BlastOf(const RE::BGSProjectile* a_projectile);

	// The same for what a weapon fires: a projectile of its own, or a part's, else its round's.
	float Blast(const RE::TESObjectWEAP::InstanceData& a_data);

	// For one list. It reads the settings once, when it is made.
	class Writer
	{
	public:
		explicit Writer(RE::PlayerCharacter& a_player);

		// The fields of one stack, without the braces around them, so that a page can add its own. Empty for what the
		// game doesn't show either. Hold the inventory's lock.
		std::string Describe(RE::BGSInventoryItem& a_item, std::uint32_t a_stackID, const RE::BGSInventoryItem::Stack& a_stack) const;

		// The same for something that isn't in any inventory yet, as a new one would be.
		std::string Describe(RE::TESBoundObject& a_object) const;

	private:
		void AppendCredit(std::string& a_json, const RE::TESBoundObject& a_object) const;

		RE::PlayerCharacter& player;
		bool                 credits;
	};

	// For a record that no copy stands for, such as in the encyclopedia: its kinds of damage or armor, the rows of Item Card
	// Info and its author, as fields without the braces around them.
	std::string DescribeRecord(const RE::TESBoundObject& a_object);

	// What a chem, food or drink does to the player, by its form: the effects that would work on them now. Many aid
	// items list one effect for each perk rank, and conditions pick between those.
	std::string AidEffects(std::span<const Row> a_rows, RE::PlayerCharacter& a_player);
}
