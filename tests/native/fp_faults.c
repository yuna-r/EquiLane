/* The Linux encoded-ABI tests link these wrappers around the two paths that
 * prepare the FP environment. Fail silently, as a broken fenv can do. */
#define _GNU_SOURCE
#include <fenv.h>

int __real_fesetround(int);
int __real_fegetround(void);
int __real_fesetexcept(int);
int __real_feclearexcept(int);

static int fault;

void inject_fp_fault(int mode) { fault = mode; }

int __wrap_fesetround(int mode) {
    return __real_fesetround(fault == 1 ? FE_DOWNWARD : mode);
}

int __wrap_fegetround(void) {
    /* A passing libc check must not hide a wrong hardware control word. */
    return fault == 1 ? FE_TONEAREST : __real_fegetround();
}

int __wrap_fesetexcept(int flags) {
    return __real_fesetexcept(fault == 2 ? flags | FE_INEXACT : flags);
}

int __wrap_feclearexcept(int flags) {
    int status = __real_feclearexcept(flags);
    if (fault == 3) __real_fesetexcept(FE_INVALID);
    return status;
}
