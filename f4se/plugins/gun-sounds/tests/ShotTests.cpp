#include "Rounds.h"

#include <cstdio>

namespace
{
	int failed = 0;

	void Check(bool a_ok, const char* a_what)
	{
		if (!a_ok) {
			std::printf("FAILED: %s\n", a_what);
			++failed;
		}
	}

	bool Near(float a_left, float a_right, float a_by) { return std::abs(a_left - a_right) <= a_by; }

	Shot::Sound Tone(float a_hz, float a_seconds = 0.5f, int a_rate = 48000)
	{
		Shot::Sound out{ a_rate, { std::vector<float>(static_cast<std::size_t>(a_seconds * static_cast<float>(a_rate))) } };
		for (std::size_t i = 0; i < out.Length(); ++i) {
			out.channels[0][i] = 0.5f * std::sin(2.0f * std::numbers::pi_v<float> * a_hz * static_cast<float>(i) / static_cast<float>(a_rate));
		}
		return out;
	}

	// How much louder the end of a tone comes out than it went in, in dB. The end, so that the filters have settled.
	float Change(const Shot::Sound& a_in, const Shot::Sound& a_out)
	{
		const auto level = [&](const Shot::Sound& a_sound) {
			double sum = 0.0;
			for (std::size_t i = a_in.Length() / 2; i < a_in.Length(); ++i) {
				sum += static_cast<double>(a_sound.channels[0][i]) * a_sound.channels[0][i];
			}
			return 10.0 * std::log10(sum);
		};
		return static_cast<float>(level(a_out) - level(a_in));
	}

	Shot::Settings Quiet()
	{
		Shot::Settings settings;
		settings.actionOn = false;
		settings.crackOn = false;
		return settings;
	}

	float At(float a_hz, const Shot::Gun& a_gun, float a_seedGrains = 5.5f)
	{
		const auto tone = Tone(a_hz);
		return Change(tone, Shot::Make(tone, a_seedGrains, {}, {}, a_gun, Quiet()));
	}

	void SeedIsUnchanged()
	{
		Check(Near(At(100.0f, {}), 0.0f, 0.01f) && Near(At(3000.0f, {}), 0.0f, 0.01f), "the seed's own gun plays the seed as it is");
	}

	void Load()
	{
		const Shot::Gun gun{ .round = { .grains = 11.0f } };
		Check(Near(At(40.0f, gun), 3.3f, 0.3f), "twice the powder adds 3.3 dB of bass");
		Check(Near(At(1000.0f, gun), -0.8f, 0.3f), "twice the powder takes 0.8 dB around 1 kHz");
	}

	void Barrel()
	{
		Check(Near(At(3000.0f, { .barrel = 0.5f }), 4.0f, 0.3f), "half the barrel is 4 dB louder");
		Check(Near(At(3000.0f, { .barrel = 2.0f }), -4.0f, 0.1f), "twice the barrel is 4 dB quieter");
		Check(At(3000.0f, { .barrel = 0.01f }) < 6.1f, "a tiny barrel stays within the limit");
	}

	void Devices()
	{
		using enum Shot::Muzzle;
		Check(At(6000.0f, { .muzzle = kBrake }) > At(6000.0f, { .muzzle = kCompensator }), "a brake is sharper than a compensator");
		Check(At(6000.0f, { .muzzle = kCompensator }) > 1.5f, "a compensator is louder");
		Check(At(700.0f, { .muzzle = kSuppressor }) < At(80.0f, { .muzzle = kSuppressor }) - 8.0f, "a suppressor takes mostly the middle");
		auto settings = Quiet();
		settings.suppressor = 26.0f;
		const auto tone = Tone(700.0f);
		const auto more = Change(tone, Shot::Make(tone, 5.5f, {}, {}, { .muzzle = kSuppressor }, settings));
		Check(Near(At(700.0f, { .muzzle = kSuppressor }) - more, 10.0f, 0.01f), "the suppressor setting counts in dB");
	}

	void Extras()
	{
		Shot::Sound silent = Tone(100.0f);
		Shot::Sound click{ 48000, { std::vector<float>(4800) } };
		click.channels[0][2400] = 0.25f;
		const auto hit = Shot::Cut(click, 40.0f, 80.0f);
		Check(Near(hit.Peak(), 1.0f, 0.001f) && hit.Length() == 1920, "a hit is cut out and its loudest point is 1");
		Check(Shot::Cut(click, 200.0f, 300.0f).channels.empty(), "a part past the end of the file is left out");
		const auto bolt = Shot::Bolt(true, 48000);
		Check(bolt.Length() == 5760 && Near(bolt.Peak(), 1.0f, 0.001f), "the computed action is 120 ms long and its loudest point is 1");

		Shot::Settings settings;
		settings.crackOn = false;
		const auto with = Shot::Make(silent, 5.5f, hit, hit, {}, settings);
		const auto without = Shot::Make(silent, 5.5f, hit, hit, {}, Quiet());
		float      most = 0.0f;
		for (std::size_t i = 0; i < with.Length(); ++i) {
			most = std::max(most, std::abs(with.channels[0][i] - without.channels[0][i]));
		}
		Check(Near(most, 0.5f * Shot::Gain(settings.action), 0.0005f), "the action has the set level against the plain shot");

		Check(Shot::Crack({ .mach = 0.8f }, 300.0f, 48000).channels.empty(), "a slow bullet doesn't crack");
		const auto crack = Shot::Crack({ .grains = 25.0f, .mach = 2.75f, .width = 5.7f, .length = 23.0f }, 300.0f, 48000);
		Check(crack.channels.size() == 2 && Near(crack.Peak(), 1.0f, 0.001f), "a fast bullet cracks");
	}

	void Keys()
	{
		using GunParts::Device;
		const GunParts::Gun rifle{ .ammo = "Ammo556", .cm = 40.0f, .usual = 40.0f, .device = Device::kFlashHider };
		Check(Rounds::KeyOf(rifle, false) == Rounds::Key{ "Ammo556", 0, Shot::Muzzle::kBare }, "a flash hider sounds like a bare muzzle");
		auto shorter = rifle;
		shorter.cm = 20.0f;
		Check(Rounds::KeyOf(shorter, false).barrel == -4 && Near(Rounds::GunOf(Rounds::KeyOf(shorter, false))->barrel, 0.5f, 0.001f), "half the barrel is four steps");
		auto close = rifle;
		close.cm = 41.0f;
		Check(Rounds::KeyOf(close, false) == Rounds::KeyOf(rifle, false), "two guns that are nearly the same share a sound");
		Check(Rounds::Find("Ammo556") && !Rounds::Find("AmmoFusionCell"), "energy weapons keep their own sound");
		Check(Rounds::GunOf(Rounds::KeyOf(rifle, true))->round.mach < 1.0f, "a subsonic load doesn't crack");
	}

	void Seeds()
	{
		const auto low = Tone(80.0f);
		auto       raised = low;
		Shot::Equalize(raised, { 6.0f });
		Check(Near(Change(low, raised), 3.0f, 0.3f), "a shelf is halfway at its frequency");
		auto       middle = Tone(1000.0f);
		const auto before = middle;
		Shot::Equalize(middle, { 0.0f, 0.0f, 0.0f, 0.0f, -6.0f });
		Check(Near(Change(before, middle), -6.0f, 0.1f), "a bell has its full level at its frequency");
		auto top = Tone(20000.0f);
		const auto high = top;
		Shot::Equalize(top, { 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 6.0f });
		Check(Near(Change(high, top), 6.0f, 0.3f), "the upper shelf raises what is above it");

		Check(Near(Shot::Loudness(Tone(440.0f)), 0.5f / std::numbers::sqrt2_v<float>, 0.001f), "loudness is the RMS of the loudest stretch");
		const auto both = Shot::Mix({ Tone(440.0f, 0.1f), Tone(440.0f, 0.2f) });
		Check(both.Length() == 9600 && Near(both.Peak(), 1.0f, 0.001f), "layers play together");
		Shot::Sound late{ 48000, { std::vector<float>(4800) } };
		late.channels[0][2400] = 1.0f;
		Shot::TrimLead(late);
		Check(late.Length() == 4800 - (2400 - 480), "silence before the shot is taken off");

		std::istringstream rounds{
			"# Optional presets\n\nExtraA Ammo556\r\nExtraB Ammo556 6.0 # local\n"
			"Bad Unknown\nAmmo556 Ammo10mm\nExtraA Ammo10mm\nNested ExtraA\n"
			"Zero Ammo556 0\nBig Ammo556 999\nJunk Ammo556 6 trailing\nBroken Ammo556 oops\n" };
		Check(Rounds::LoadExtra(rounds) == 8 && Rounds::extra.size() == 2, "reject bad lines and preserve earlier entries");
		const auto alias = Rounds::Lookup("ExtraA");
		const auto custom = Rounds::Lookup("ExtraB");
		Check(alias && alias->ammo == "ExtraA" && alias->family == Rounds::Family::kRifle &&
				  alias->round.width == Rounds::Find("Ammo556")->width, "inherit a preset");
		Check(custom && custom->ammo == "ExtraB" && custom->round.width == 6.0f &&
				  Rounds::Find("Ammo556")->width != 6.0f, "change only the local round");
		std::istringstream profiles{
			"@Test 123 Ammo556 35\n@Test 456 Ammo10mm 15\n@Test 456 Ammo556 11\n"
			"@Test 01000001 Ammo10mm 10\n@Test 111 Unknown 20\n@Test 222 Ammo556 -1\n" };
		Check(Rounds::LoadExtra(profiles) == 4, "reject duplicate, load-order dependent or unknown rounds and bad lengths");
		GunParts::Gun first{ "@Test", 19.0f, 21.0f };
		auto second = first;
		Check(!Rounds::SelectLoaded(first, 0) && Rounds::SelectLoaded(first, 0x123) && first.ammo == "Ammo556" &&
				  first.usual == 35.0f && first.cm == 19.0f, "use the loaded round and retain the fitted barrel");
		Check(Rounds::SelectLoaded(second, 0x456) && second.ammo == "Ammo10mm" && second.usual == 15.0f &&
				  Rounds::SelectLoaded(second, 0x123) && second.ammo == "Ammo10mm", "only profile rows follow the loaded round");
		using enum Rounds::Family;
		Check(Rounds::Lookup("Munitions_Ammo9mm")->family == kPistol && Rounds::Lookup("Ammo556")->family == kRifle &&
				  Rounds::Lookup("Ammo50Caliber")->family == kFifty && Rounds::Lookup("AmmoShotgunShell")->family == kShotgun,
			"rounds belong to their families");
		Check(Rounds::Lookup("MAC_Ammo_338lapua")->family == kFullRifle && Rounds::Lookup("Munitions_Ammo4GaugeShell")->family == kShotgun,
			".338 and 4 gauge have sounds");
		Check(Near(Rounds::FamilyLevel(12.0f), 0.6f, 0.001f), "a family with twice the powder is 0.6 dB louder");
	}

	void Wav()
	{
		const auto tone = Tone(440.0f, 0.1f);
		const auto back = Shot::ReadWav(Shot::WriteWav(tone));
		Check(back && back->rate == 48000 && back->Length() == tone.Length(), "a written file reads back");
		Check(back && Near(back->channels[0][100], tone.channels[0][100], 0.0001f), "with the same samples");
		const std::array<std::uint8_t, 12> other{ 'R', 'I', 'F', 'F', 4, 0, 0, 0, 'X', 'W', 'M', 'A' };
		Check(!Shot::ReadWav(other), "a compressed file is refused");

		auto loud = tone;
		for (auto& sample : loud.channels[0]) {
			sample *= 4.0f;
		}
		Shot::Fit(loud, 1.0f);
		Check(loud.Peak() < 1.0f && loud.Peak() > 0.9f, "a loud sound stays below the top of a file");
		auto quiet = tone;
		Shot::Fit(quiet, 0.5f);
		Check(Near(quiet.Peak(), tone.Peak() * 0.5f, 0.0001f), "a quiet one only gets its volume");
		Check(Shot::Resample(tone, 2.0, 48000).Length() == tone.Length() / 2, "twice as fast is half as long");
	}
}

int main()
{
	SeedIsUnchanged();
	Load();
	Barrel();
	Devices();
	Extras();
	Keys();
	Wav();
	Seeds();
	std::printf(failed ? "%d failed\n" : "all passed\n", failed);
	return failed ? 1 : 0;
}
