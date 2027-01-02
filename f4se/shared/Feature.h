#pragma once

// One feature of a DLL that holds several, such as Magazines in IronManGunplay.dll. Group.h loads them.
//
// Each feature has a function in the namespace Features that installs its hooks, and says here what else it wants:
//
//   void Features::Magazines(Feature& a_feature)
//   {
//       InstallHooks();
//       a_feature.Listen(OnMessage);
//   }
//
// F4SE gives each DLL one listener and one place in the save, so a feature must not register its own.

#include "SaveSections.h"

#include <F4SE/F4SE.h>

using SaveFile = SaveSections::Section<F4SE::SerializationInterface>;

class Feature
{
public:
	using Listener = void (*)(F4SE::MessagingInterface::Message*);
	using SaveFunction = void (*)(const SaveFile*);

	void Listen(Listener a_listener) { listener = a_listener; }

	// a_id marks the feature's records in the save, so it must never change. a_revert gets a null pointer.
	void Keep(std::uint32_t a_id, SaveFunction a_save, SaveFunction a_load, SaveFunction a_revert)
	{
		id = a_id;
		save = a_save;
		load = a_load;
		revert = a_revert;
	}

	Listener      listener{ nullptr };
	std::uint32_t id{ 0 };
	SaveFunction  save{ nullptr };
	SaveFunction  load{ nullptr };
	SaveFunction  revert{ nullptr };
};
