#include "adapters/common/avx256.h"
#include <assert.h>

#define CHECK_SPLIT(type, L) do { \
    type lanes; \
    for (unsigned i = 0; i < 2 * L; ++i) lanes.lane[i] = 2 * i + 7; \
    type##_pair pair = split_##type(lanes); \
    assert(pair.chunk[0][L-1] == lanes.lane[L-1]); \
    assert(pair.chunk[1][0] == lanes.lane[L]); \
    type roundtrip = join_##type(pair); \
    for (unsigned i = 0; i < 2 * L; ++i) assert(roundtrip.lane[i] == lanes.lane[i]); \
} while (0)

int main(void) {
    CHECK_SPLIT(u8x32, 16);
    CHECK_SPLIT(u32x8, 4);
    CHECK_SPLIT(u64x4, 2);
    CHECK_SPLIT(f32x8, 4);
    u32x8 input = {{10,11,12,13,14,15,16,17}};
    u32x8 indices = {{4,5,6,7,8,9,10,11}};
    u32x8 permuted = power_permute_u32x8(input, indices);
    for (unsigned i = 0; i < 8; ++i) assert(permuted.lane[i] == 10 + ((i + 4) % 8));
    return 0;
}
