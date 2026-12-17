#ifndef EQUILANE_COMPAT_TYPES_H
#define EQUILANE_COMPAT_TYPES_H

/* Fixed-size types at the six C blocks' ABI boundary. Keep backend helper
 * headers, generic operation macros and unprefixed typedefs out of callers. */
#if !defined(__clang__) || !defined(__linux__) || !defined(__LP64__)
#error "EquiLane ports require Linux Clang with a 64-bit LP64 target"
#elif __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__
#error "EquiLane ports require little-endian lane order"
#elif defined(__aarch64__) && defined(__ARM_NEON)
#define EQUILANE_NATIVE(name) arm_##name
#define EQUILANE_VECTOR(type, n) type __attribute__((__neon_vector_type__(n)))
/* AArch64 Linux defines int64x2_t using long, not long long. */
typedef EQUILANE_VECTOR(long, 2) equilane_i64x2;
typedef EQUILANE_VECTOR(unsigned long, 2) equilane_u64x2;
#elif defined(__powerpc64__) && defined(__VSX__) && defined(__ALTIVEC__)
#define EQUILANE_NATIVE(name) power_##name
#define EQUILANE_VECTOR(type, n) __vector type
#elif defined(__riscv) && __riscv_xlen == 64 && defined(__riscv_vector) && __riscv_flen >= 64
#define EQUILANE_NATIVE(name) riscv_##name
#define EQUILANE_VECTOR(type, n) type __attribute__((__vector_size__(16)))
#else
#error "Compile for ARM64 NEON, little-endian OpenPOWER VSX or RV64GCV"
#endif

typedef EQUILANE_VECTOR(signed char, 16) equilane_i8x16;
typedef EQUILANE_VECTOR(unsigned char, 16) equilane_u8x16;
typedef EQUILANE_VECTOR(short, 8) equilane_i16x8;
typedef EQUILANE_VECTOR(unsigned short, 8) equilane_u16x8;
typedef EQUILANE_VECTOR(int, 4) equilane_i32x4;
typedef EQUILANE_VECTOR(unsigned int, 4) equilane_u32x4;
#if !defined(__aarch64__)
typedef EQUILANE_VECTOR(long long, 2) equilane_i64x2;
typedef EQUILANE_VECTOR(unsigned long long, 2) equilane_u64x2;
#endif
typedef EQUILANE_VECTOR(float, 4) equilane_f32x4;
typedef EQUILANE_VECTOR(double, 2) equilane_f64x2;
#undef EQUILANE_VECTOR

typedef long long __m64   __attribute__((__vector_size__(8), __aligned__(8), __may_alias__));
typedef long long __m128i __attribute__((__vector_size__(16), __aligned__(16), __may_alias__));
typedef equilane_f32x4 __m128  __attribute__((__aligned__(16), __may_alias__));
typedef equilane_f64x2 __m128d __attribute__((__aligned__(16), __may_alias__));
typedef __m128i __m128i_u __attribute__((__aligned__(1)));
typedef __m128 __m128_u __attribute__((__aligned__(1)));
typedef __m128d __m128d_u __attribute__((__aligned__(1)));

#define _MM_SHUFFLE(z,y,x,w) (((z) << 6) | ((y) << 4) | ((x) << 2) | (w))
#define _MM_SHUFFLE2(x,y) (((x) << 1) | (y))

#endif
