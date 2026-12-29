#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>

namespace live {
struct Gains {
    float left{}, right{};
    explicit operator bool() const { return left > 0 || right > 0; }
};

inline Gains position(float x, float y, float z, float yaw, float master, float radio)
{
    float distance = std::sqrt(x*x + y*y + z*z);
    float level = master * radio;
    if (!std::isfinite(distance + yaw + level) || distance >= 1800 || master <= 0 || radio <= 0)
        return {};
    float pan = (x * std::cos(yaw) - y * std::sin(yaw)) / std::max(70.f, distance);
    pan = std::clamp(pan, -1.f, 1.f);
    float gain = std::min(1.f, level) * (1800 - std::max(70.f, distance)) / 1730;
    return {gain * std::sqrt(.5f - .5f*pan), gain * std::sqrt(.5f + .5f*pan)};
}

// Single audio worker. Target 50 ms of mono input, hard limit 120 ms.
// Adjust fractional read speed to drain a fast source or stretch a slow one.
class Buffer {
    std::array<float, 5760> data{};
    unsigned head{}, count{};
    double phase{};
    double rate = 1;
    bool primed{};
public:
    unsigned size() const { return count; }

    void push(float sample)
    {
        if (count == data.size()) {
            head = (head + 1) % data.size();
            --count;
        }
        data[(head + count++) % data.size()] = sample;
    }

    float next()
    {
        if (count < 3) {
            primed = false;
            phase = 0;
        }
        if (!primed && count < 2400) return 0;
        primed = true;
        double correction = std::clamp((double(count) - 2400) / 240000., -.01, .01);
        rate += (1 + correction - rate) / 4800;
        auto value = std::lerp(data[head], data[(head+1) % data.size()], float(phase));
        phase += rate;
        unsigned step = unsigned(phase);
        phase -= step;
        count -= step;
        head = (head + step) % data.size();
        return value;
    }
};
}
