#pragma once

#include <cstddef>
#include <vector>

// The next ammo after a_current, in list order and wrapping around, for which a_inStock is true.
// Null if there is no other. A current ammo that is null or not listed starts from the top.
template <class T, class F>
T* NextAmmo(const std::vector<T*>& a_group, const T* a_current, F a_inStock)
{
	std::size_t start = 0;
	for (std::size_t i = 0; i < a_group.size(); ++i) {
		if (a_current && a_group[i] == a_current) {
			start = i + 1;
			break;
		}
	}
	for (std::size_t i = 0; i < a_group.size(); ++i) {
		const auto ammo = a_group[(start + i) % a_group.size()];
		if (ammo && ammo != a_current && a_inStock(ammo)) {
			return ammo;
		}
	}
	return nullptr;
}
