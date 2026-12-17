#ifndef EQUILANE_COMPAT_EMMINTRIN_H
#define EQUILANE_COMPAT_EMMINTRIN_H

#if defined(__x86_64__) || defined(__i386__)
#include_next <emmintrin.h>
#else
#include "equilane_sse.h"
#endif

#endif
