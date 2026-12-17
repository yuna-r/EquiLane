#ifndef EQUILANE_COMPAT_IMMINTRIN_H
#define EQUILANE_COMPAT_IMMINTRIN_H

#if defined(__x86_64__) || defined(__i386__)
#include_next <immintrin.h>
#else
#include "equilane_sse.h"
#endif

#endif
