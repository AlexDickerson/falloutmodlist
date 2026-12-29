#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <span>

// The damage rule, without any game types.
namespace Rule
{
	enum class Part
	{
		Torso,
		Head,
		LeftArm,
		RightArm,
		LeftLeg,
		RightLeg,
		WholeBody,    // explosions, which hit all of it
		LeastCovered  // burning, which finds the gaps
	};

	const char* Name(Part a_part);

	// a_limb is HitData::damageLimb (BGSBodyPartDefs::LIMB_ENUM). Anything unknown counts as torso.
	Part PartFromLimb(std::uint32_t a_limb);

	// Bit n stands for biped slot 30 + n. Clothing in the body slot covers torso, arms and legs.
	std::uint32_t SlotsCovering(Part a_part);

	// The kinds of damage that follow the rule.
	enum class Kind
	{
		Physical,
		Energy,
		Fire,
		Cold,
		Electric
	};
	inline constexpr std::size_t KIND_COUNT = 5;

	const char* Name(Kind a_kind);

	// One number per kind of damage.
	struct Ratings
	{
		std::array<float, KIND_COUNT> values{};

		float&       operator[](Kind a_kind) { return values[static_cast<std::size_t>(a_kind)]; }
		const float& operator[](Kind a_kind) const { return values[static_cast<std::size_t>(a_kind)]; }

		// Fire, cold and electric damage meet the energy rating where there is no rating of their own.
		float Against(Kind a_kind) const;
	};

	// What to use for a target whose armor could not be read. Its totals include the armor, and nobody knows on which
	// part. a_bases are its values without anything worn, so nothing is counted on a part that may be bare.
	Ratings WithoutArmor(const Ratings& a_totals, const Ratings& a_bases);

	// One worn piece of armor. The slots it fills are bits, as above.
	struct Piece
	{
		std::uint32_t slots{ 0 };
		Ratings       ratings;

		// A suit has a physical rating of its own for each part of the body, in the order of Part, whatever slots it fills.
		// ratings then holds what the game added to the wearer's resistance for the whole suit.
		bool                 byPart{ false };
		std::array<float, 6> physical{};

		float On(Part a_part, Kind a_kind) const;
	};

	struct Threshold
	{
		float armor{ 0.0f };    // on the body part
		float natural{ 0.0f };  // what the target has without its armor: creatures, robots, and perks such as Toughness

		float Total() const { return armor + natural; }
	};

	// a_resistances are the target's totals, which include everything it wears. The whole body has the average of
	// its six parts.
	Threshold ThresholdOf(std::span<const Piece> a_worn, const Ratings& a_resistances, Part a_part, Kind a_kind);

	// Share of the damage that gets through. a_damage is what meets the threshold together, see Together.
	float Through(float a_damage, float a_threshold, float a_minimum);

	// Changes to a hit from other plugins, such as armor-piercing ammo. Negative or non-finite values count as neutral.
	struct Modifiers
	{
		float damageMult{ 1.0f };
		float thresholdMult{ 1.0f };
		float thresholdReduction{ 0.0f };
	};

	Modifiers Cleaned(const Modifiers& a_modifiers);

	// What is left of the threshold after the modifiers.
	float Met(float a_threshold, const Modifiers& a_modifiers);

	// Like Through, with the modifiers applied. The result is a share of the unmodified damage.
	float Through(float a_damage, float a_threshold, const Modifiers& a_modifiers, float a_minimum);

	// What an effect does over its whole time. Meeting the armor with each second's damage would stop nearly all of it.
	float TotalDamage(float a_magnitude, std::int32_t a_seconds, bool a_everySecond);

	// Flamers and the like hit many times a second, each time for little. A second of that meets the armor once, or
	// almost any armor would stop it. The rate was measured in the game: every 100 ms for the Flamer and the Cryolator,
	// whatever delay between shots their records name.
	inline constexpr float SPRAY_HITS_PER_SECOND = 10.0f;

	// Each pellet of a blast has to defeat the armor on its own. a_damage is the whole blast, or one hit of a spray. The
	// result is what meets the threshold together: one pellet, or a second of the spray.
	float Together(float a_damage, float a_hitsPerSecond, std::uint32_t a_pellets);

	// What a hit's damage types add to it. The game reduces typed damage before it knows the body part, and keeps only the
	// sum. Each type can have its own bonuses, so they can't be found from the sum: every type is noted as the game adds it.
	class TypedDamage
	{
	public:
		// a_beforeArmor is one type's damage with its own bonuses. a_added is what the game put in the hit's typed sum: the
		// same while the rule is on, less while it isn't. No kind for poison and the like, which the rule leaves alone.
		// Physical damage doesn't belong here: it goes with the hit's main damage.
		void Add(std::optional<Kind> a_kind, float a_beforeArmor, float a_added);

		// One kind's damage before armor. a_typed is the typed sum when the hit meets the armor, with the bonuses that
		// count for all of it, such as difficulty and sneak attacks.
		float BeforeArmor(Kind a_kind, float a_typed) const;

	private:
		std::array<float, KIND_COUNT> beforeArmor{};
		float                         added{ 0.0f };
	};
}
