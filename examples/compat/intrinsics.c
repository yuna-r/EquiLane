/* Compile this same translation unit against the compiler or EquiLane headers. */
#include <xmmintrin.h>
#include <emmintrin.h>
#include <immintrin.h>

#include <fenv.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#pragma STDC FENV_ACCESS ON

static void begin_operation(void)
{
    if (feclearexcept(FE_ALL_EXCEPT) || fetestexcept(FE_ALL_EXCEPT))
        exit(2);
}

/* Preserve NaN payloads and signed zero without printing floating-point values. */
static void observe(const char *operation, const void *result, int lanes)
{
    int flags = fetestexcept(FE_INVALID | FE_DIVBYZERO | FE_OVERFLOW | FE_UNDERFLOW | FE_INEXACT);
    if (flags < 0)
        exit(2);
    printf("%s %d%d%d%d%d", operation, !!(flags & FE_INVALID), !!(flags & FE_DIVBYZERO),
           !!(flags & FE_OVERFLOW), !!(flags & FE_UNDERFLOW), !!(flags & FE_INEXACT));
    for (int i = 0; i < lanes; ++i) {
        if (lanes == 4) {
            uint32_t bits;
            memcpy(&bits, (const char *)result + 4 * i, sizeof(bits));
            printf(" 0x%08" PRIx32, bits);
        } else {
            uint64_t bits;
            memcpy(&bits, (const char *)result + 8 * i, sizeof(bits));
            printf(" 0x%016" PRIx64, bits);
        }
    }
    putchar('\n');
}

int main(void)
{
    if (fesetenv(FE_DFL_ENV) || fesetround(FE_TONEAREST) || fegetround() != FE_TONEAREST)
        return 2;

    /* Offset each address by one float. The destination has guards on both sides. */
    volatile float one = 1.0f;
    _Alignas(16) float a[] = {31, 8, one, -0.0f, one, 37};
    _Alignas(16) float b[] = {41, 2, 0, 2, 3, 43};
    _Alignas(16) float dst[] = {47, 0, 0, 0, 0, 53};
    begin_operation();
    __m128 x = _mm_loadu_ps(a + 1), y = _mm_loadu_ps(b + 1);
    _mm_storeu_ps(dst + 1, _mm_div_ps(x, y));
    observe("div_ps", dst + 1, 4);
    if (dst[0] != 47 || dst[5] != 53)
        return 3;

    begin_operation();
    _mm_storeu_ps(dst + 1, _mm_shuffle_ps(x, y, _MM_SHUFFLE(3, 0, 2, 0)));
    observe("shuffle_ps", dst + 1, 4);
    if (dst[0] != 47 || dst[5] != 53)
        return 3;

    /* Only +0 and -0 participate. The untouched high lane holds a signaling NaN. */
    volatile uint64_t snan = UINT64_C(0x7ff0000000000042);
    uint64_t left_bits[] = {0, snan};
    double left[2], right[] = {-0.0, 5.0}, result[2];
    memcpy(left, left_bits, sizeof(left));
    begin_operation();
    _mm_storeu_pd(result, _mm_cmpeq_sd(_mm_loadu_pd(left), _mm_loadu_pd(right)));
    observe("cmpeq_sd", result, 2);

    /* The low result comes from B and the high result comes from A. */
    double first[] = {25.0, 101.0}, second[] = {9.0, -16.0};
    begin_operation();
    _mm_storeu_pd(result, _mm_sqrt_sd(_mm_loadu_pd(first), _mm_loadu_pd(second)));
    observe("sqrt_sd", result, 2);

    _Alignas(16) uint32_t u[] = {UINT32_MAX, INT32_MAX, 0x80000000u, 17};
    _Alignas(16) uint32_t v[] = {1, 1, UINT32_MAX, 30}, sum[4];
    begin_operation();
    __m128i p = _mm_loadu_si128((const __m128i *)u);
    __m128i q = _mm_loadu_si128((const __m128i *)v);
    _mm_storeu_si128((__m128i *)sum, _mm_add_epi32(p, q));
    observe("add_epi32", sum, 4);
    return 0;
}
