#include "AmmoCounterDraw.h"

// A replaced counter clip and a new movie at the old address both reach the
// periodic refresh with unchanged state but a newly added, empty sprite.
static_assert(AmmoCounter::NeedsDraw(true, false, true));
static_assert(!AmmoCounter::NeedsDraw(true, false, false));
static_assert(AmmoCounter::NeedsDraw(true, true, false));
static_assert(AmmoCounter::NeedsDraw(true, true, true));
static_assert(!AmmoCounter::NeedsDraw(false, true, false));
static_assert(!AmmoCounter::NeedsDraw(false, false, false));
