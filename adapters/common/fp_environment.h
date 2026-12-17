#ifndef EQUILANE_FP_ENVIRONMENT_H
#define EQUILANE_FP_ENVIRONMENT_H

/* The preflight, generated cases and example adapters must use the same
 * control readbacks and sticky-flag mapping. */
#include "framework/case_abi.h"
#include <fenv.h>
#include <stdint.h>
#include <string.h>
#if defined(__x86_64__)
#include <xmmintrin.h>
#endif

#if defined(__powerpc64__) && defined(__ALTIVEC__)
typedef unsigned int ns_vscr __attribute__((vector_size(16)));
#endif

typedef struct {
    fenv_t env;
#if defined(__x86_64__)
    unsigned mxcsr;
#elif defined(__aarch64__)
    uint64_t fpcr;
#elif defined(__powerpc64__) && defined(__ALTIVEC__)
    double fpscr;
    ns_vscr vscr;
#endif
} ns_fp_state;

static inline int ns_fp_save(ns_fp_state *state) {
    if (fegetenv(&state->env)) return 0;
#if defined(__x86_64__)
    state->mxcsr = _mm_getcsr();
#elif defined(__aarch64__)
    __asm__ volatile("mrs %0,fpcr" : "=r"(state->fpcr));
#elif defined(__powerpc64__) && defined(__ALTIVEC__)
    __asm__ volatile("mffs %0" : "=f"(state->fpscr));
    __asm__ volatile("mfvscr %0" : "=v"(state->vscr));
#endif
    return 1;
}

static inline int ns_fp_restore(const ns_fp_state *state) {
    int status = fesetenv(&state->env);
#if defined(__x86_64__)
    _mm_setcsr(state->mxcsr);
#elif defined(__aarch64__)
    __asm__ volatile("msr fpcr,%0" :: "r"(state->fpcr));
#elif defined(__powerpc64__) && defined(__ALTIVEC__)
    __asm__ volatile("mtfsf 255,%0" :: "f"(state->fpscr));
    __asm__ volatile("mtvscr %0" :: "v"(state->vscr));
#endif
    return status == 0;
}

static inline int ns_fp_read(uint32_t *flags) {
    __asm__ volatile("" ::: "memory");
    int observed = fetestexcept(FE_INVALID | FE_DIVBYZERO | FE_OVERFLOW | FE_UNDERFLOW | FE_INEXACT);
    if (observed < 0) return 0;
    *flags = ((observed & FE_INVALID) ? IOITF_FP_INVALID : 0)
           | ((observed & FE_DIVBYZERO) ? IOITF_FP_DIVIDE_BY_ZERO : 0)
           | ((observed & FE_OVERFLOW) ? IOITF_FP_OVERFLOW : 0)
           | ((observed & FE_UNDERFLOW) ? IOITF_FP_UNDERFLOW : 0)
           | ((observed & FE_INEXACT) ? IOITF_FP_INEXACT : 0);
    return 1;
}

static inline int ns_fp_clear(void) {
    uint32_t flags;
    return feclearexcept(FE_ALL_EXCEPT) == 0 && ns_fp_read(&flags) && flags == 0;
}

#if defined(__aarch64__)
/* FZ, DN, FZ16, exception enables and optional AH/FIZ controls. */
#define NS_FPCR_NON_IEEE ((UINT64_C(3) << 24) | (UINT64_C(1) << 19) | UINT64_C(0x9f03))
#endif

static inline int ns_fp_controls_match(uint32_t rounding) {
    static const int modes[] = {FE_TONEAREST, FE_TOWARDZERO, FE_UPWARD, FE_DOWNWARD};
    if (rounding > IOITF_ROUND_TOWARD_NEGATIVE || fegetround() != modes[rounding]) return 0;
    /* Read the SIMD controls independently. On x86 fegetround can report x87
     * even if the MXCSR rounding bits differ. Encodings are in ABI order. */
#if defined(__x86_64__)
    static const unsigned rc[] = {0, 3, 2, 1};
    unsigned mxcsr = _mm_getcsr();
    unsigned short cw;
    __asm__ volatile("fnstcw %0" : "=m"(cw));
    return (cw & 0x3fU) == 0x3fU && ((cw >> 10) & 3U) == rc[rounding]
        && (mxcsr & 0x9fc0U) == 0x1f80U && ((mxcsr >> 13) & 3U) == rc[rounding];
#elif defined(__aarch64__)
    static const unsigned rc[] = {0, 3, 1, 2};
    uint64_t fpcr;
    __asm__ volatile("mrs %0,fpcr" : "=r"(fpcr));
    return !(fpcr & NS_FPCR_NON_IEEE) && ((fpcr >> 22) & 3U) == rc[rounding];
#elif defined(__powerpc64__) && defined(__ALTIVEC__)
    double fpscr;
    uint64_t control;
    ns_vscr vscr;
    __asm__ volatile("mffs %0" : "=f"(fpscr));
    memcpy(&control, &fpscr, sizeof(control));
    __asm__ volatile("mfvscr %0" : "=v"(vscr));
    /* FPSCR enables + NI + RN, and VSCR.NJ (independent of element order). */
    return (control & 0xffU) == rounding
        && !((vscr[0] | vscr[1] | vscr[2] | vscr[3]) & 0x10000U);
#elif defined(__riscv)
    static const unsigned rc[] = {0, 1, 3, 2};
    unsigned long frm;
    __asm__ volatile("frrm %0" : "=r"(frm));
    return frm == rc[rounding];
#else
    return 1; /* Development-only portable adapter. */
#endif
}

static inline int ns_fp_prepare(uint32_t rounding) {
    static const int modes[] = {FE_TONEAREST, FE_TOWARDZERO, FE_UPWARD, FE_DOWNWARD};
    if (rounding > IOITF_ROUND_TOWARD_NEGATIVE || fesetenv(FE_DFL_ENV)
        || fesetround(modes[rounding])) return 0;
#if defined(__x86_64__)
    _mm_setcsr(_mm_getcsr() & ~0x8040U); /* FTZ and DAZ */
#elif defined(__aarch64__)
    uint64_t fpcr;
    __asm__ volatile("mrs %0,fpcr" : "=r"(fpcr));
    __asm__ volatile("msr fpcr,%0" :: "r"(fpcr & ~NS_FPCR_NON_IEEE));
#elif defined(__powerpc64__) && defined(__ALTIVEC__)
    __asm__ volatile("mtfsb0 29"); /* FPSCR.NI */
    ns_vscr vscr = {0,0,0,0};
    __asm__ volatile("mtvscr %0" :: "v"(vscr));
#endif
    /* No SUT invocation is permitted unless all controls agree and the
     * sticky flags have been observed clear on the collection path. */
    return ns_fp_controls_match(rounding) && ns_fp_clear();
}

#endif
