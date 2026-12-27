ScriptName IronManMemories Native Hidden
{Plays a prepared save as a memory and comes back to the player's own game. See f4se/plugins/memories.}

; Saves the game and loads this memory a moment later. False if there is none, it doesn't fit the load order or another one is under way.
Bool Function Enter(String asMemory) Native Global

; Ends the memory as finished. The player gets its reward the first time.
Bool Function Finish() Native Global

; Ends the memory without a reward.
Bool Function Leave() Native Global

; Is the player inside a memory?
Bool Function IsInside() Native Global

; Did the player finish this memory in the game that is loaded?
Bool Function IsFinished(String asMemory) Native Global
