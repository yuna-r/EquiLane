#ifndef EQUILANE_COMPAT_XMMINTRIN_H
#define EQUILANE_COMPAT_XMMINTRIN_H

#if defined(__x86_64__) || defined(__i386__)
#include_next <xmmintrin.h>
#else
#include "equilane_sse.h"
#endif

#endif
