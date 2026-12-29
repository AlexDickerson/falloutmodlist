#include "Mix.h"
#include <cstdio>
#include <limits>

#define REQUIRE(expr) do { if (!(expr)) { std::printf("failed line %d\n", __LINE__); return 1; } } while (false)

int main()
{
    using namespace live;
    auto right = position(100, 0, 0, 0, 1, 1);
    REQUIRE(right.right > .9 && right.left == 0);
    auto turned = position(100, 0, 0, 3.14159265f, 1, 1);
    REQUIRE(turned.left > .9 && turned.right < .001);
    auto near = position(0, 0, 0, 0, 1, 1);
    REQUIRE(near.left == near.right && near.right > .7);
    REQUIRE(position(0, 0, 0, 0, .5f, .5f).left == near.left * .25f);
    REQUIRE(!position(0, 0, 1800, 0, 1, 1));
    REQUIRE(!position(0, 0, 100, 0, 1, 0));
    REQUIRE(!position(0, 0, 100, 0, 0, 1));
    REQUIRE(!position(std::numeric_limits<float>::quiet_NaN(), 0, 0, 0, 1, 1));

    Buffer b;
    REQUIRE(b.next() == 0);
    for (int i = 0; i < 7000; ++i) b.push(1);
    REQUIRE(b.size() == 5760);
    for (int i = 0; i < 7000; ++i) (void)b.next();
    REQUIRE(b.next() == 0);

    for (int drift : {-1, 1}) {
        Buffer stream;
        for (int i = 0; i < 2160; ++i) stream.push(.5f);
        for (int tick = 0; tick < 12000; ++tick) {
            // One extra or missing frame every 20 ms, about +/-1042 ppm.
            int frames = 480 + drift * (tick % 2);
            for (int i = 0; i < frames; ++i) stream.push(.5f);
            for (int i = 0; i < 480; ++i) REQUIRE(stream.next() == .5f);
            REQUIRE(stream.size() > 1200 && stream.size() < 3100);
        }
        std::printf("drift %d, ending depth %u frames\n", drift, stream.size());
    }
}
