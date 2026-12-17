/* Same caller for the installed GCC PowerPC headers and EquiLane's headers.
 * Binary input: lane width in bytes, then two 16-byte little-endian vectors.
 * Output: five exception indicators in EquiLane order, then 16 result bytes.
 */
#include <xmmintrin.h>
#include <emmintrin.h>
#include <fenv.h>
#include <stdio.h>
#include <string.h>

#ifdef __clang__
#pragma STDC FENV_ACCESS ON
#endif

/* Keep the division behind a call boundary between the two fenv probes. */
__attribute__((noinline)) __m128 divide_ps(__m128 a, __m128 b)
{
    return _mm_div_ps(a, b);
}

__attribute__((noinline)) __m128d divide_pd(__m128d a, __m128d b)
{
    return _mm_div_pd(a, b);
}

int main(void)
{
    if (fesetenv(FE_DFL_ENV) || fesetround(FE_TONEAREST) || fegetround() != FE_TONEAREST)
        return 2;
    int width;
    while ((width = getchar()) != EOF) {
        unsigned char input[32], output[16];
        if (fread(input, 1, sizeof input, stdin) != sizeof input)
            return 2;
        if (feclearexcept(FE_ALL_EXCEPT) || fetestexcept(FE_ALL_EXCEPT))
            return 2;
        if (width == 4) {
            __m128 a, b;
            memcpy(&a, input, 16);
            memcpy(&b, input + 16, 16);
            __m128 result = divide_ps(a, b);
            memcpy(output, &result, 16);
        } else if (width == 8) {
            __m128d a, b;
            memcpy(&a, input, 16);
            memcpy(&b, input + 16, 16);
            __m128d result = divide_pd(a, b);
            memcpy(output, &result, 16);
        } else {
            return 2;
        }

        int flags = fetestexcept(FE_ALL_EXCEPT);
        if (flags < 0)
            return 2;
        const unsigned char observed[] = {
            !!(flags & FE_INVALID), !!(flags & FE_DIVBYZERO), !!(flags & FE_OVERFLOW),
            !!(flags & FE_UNDERFLOW), !!(flags & FE_INEXACT)
        };
        if (fwrite(observed, 1, sizeof observed, stdout) != sizeof observed ||
            fwrite(output, 1, sizeof output, stdout) != sizeof output)
            return 2;
    }
    return ferror(stdin) || fflush(stdout) ? 2 : 0;
}
