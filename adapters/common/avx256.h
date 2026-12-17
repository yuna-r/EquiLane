#ifndef EQUILANE_AVX256_H
#define EQUILANE_AVX256_H

/* The encoded ABI carries canonical lanes only. Do not pass YMM values
   between baseline code and target-specific functions. */
#include <stdint.h>
typedef struct { uint8_t lane[32]; } u8x32;
typedef struct { uint32_t lane[8]; } u32x8;
typedef struct { uint64_t lane[4]; } u64x4;
typedef struct { float lane[8]; } f32x8;

#if defined(__x86_64__)
#include <immintrin.h>

__attribute__((target("avx"), noinline))
static f32x8 intel_add_f32x8(f32x8 a, f32x8 b) {
    f32x8 result;
    _mm256_storeu_ps(result.lane, _mm256_add_ps(_mm256_loadu_ps(a.lane), _mm256_loadu_ps(b.lane)));
    return result;
}

#define AVX2_BINARY(name, type, intrinsic) \
__attribute__((target("avx2"), noinline)) \
static type intel_##name(type a, type b) { \
    type result; \
    __m256i left = _mm256_loadu_si256((const __m256i_u *)a.lane); \
    __m256i right = _mm256_loadu_si256((const __m256i_u *)b.lane); \
    _mm256_storeu_si256((__m256i_u *)result.lane, intrinsic(left, right)); \
    return result; \
}
AVX2_BINARY(add_u8x32, u8x32, _mm256_add_epi8)
AVX2_BINARY(add_u32x8, u32x8, _mm256_add_epi32)
AVX2_BINARY(add_u64x4, u64x4, _mm256_add_epi64)
AVX2_BINARY(permute_u32x8, u32x8, _mm256_permutevar8x32_epi32)
#undef AVX2_BINARY
#endif

/* Logical element indices use the compiler's little-endian vector semantics.
   The same split and join are compiled in the host round-trip test. */
#define POWER_CHUNKS(type, scalar, L) \
typedef scalar type##_half __attribute__((vector_size(16))); \
typedef struct { type##_half chunk[2]; } type##_pair; \
static inline type##_pair split_##type(type value) { \
    type##_pair result = {0}; \
    for (unsigned i = 0; i < 2 * L; ++i) \
        result.chunk[i / L][i % L] = value.lane[i]; \
    return result; \
} \
static inline type join_##type(type##_pair value) { \
    type result; \
    for (unsigned i = 0; i < 2 * L; ++i) \
        result.lane[i] = value.chunk[i / L][i % L]; \
    return result; \
} \
static inline type power_add_##type(type a, type b) { \
    type##_pair x = split_##type(a), y = split_##type(b); \
    for (unsigned k = 0; k < 2; ++k) x.chunk[k] += y.chunk[k]; \
    return join_##type(x); \
}
POWER_CHUNKS(u8x32, uint8_t, 16)
POWER_CHUNKS(u32x8, uint32_t, 4)
POWER_CHUNKS(u64x4, uint64_t, 2)
POWER_CHUNKS(f32x8, float, 4)
#undef POWER_CHUNKS

static inline u32x8 power_permute_u32x8(u32x8 a, u32x8 indices) {
    u32x8_pair source = split_u32x8(a), selectors = split_u32x8(indices), result = {0};
    for (unsigned i = 0; i < 8; ++i) {
        unsigned j = selectors.chunk[i / 4][i % 4] & 7u;
        result.chunk[i / 4][i % 4] = source.chunk[j / 4][j % 4];
    }
    return join_u32x8(result);
}
#endif
