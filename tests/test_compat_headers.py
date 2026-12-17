"""The same Linux C source must type-check against each public SSE header."""
from __future__ import annotations

import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import unittest

from equilane.compat_headers import generate_header
from equilane.native_codegen import BLOCKS, PREFIXES, native_compile_flags

ROOT = Path(__file__).resolve().parents[1]
INCLUDE = ROOT / "include/equilane/compat"
TARGETS = {
    "intel": "x86_64-linux-gnu",
    "arm": "aarch64-linux-gnu",
    "openpower": "powerpc64le-linux-gnu",
    "riscv": "riscv64-linux-gnu",
}
ROLE = {"x86_64": "intel", "amd64": "intel", "aarch64": "arm", "arm64": "arm",
        "powerpc64le": "openpower", "ppc64le": "openpower", "riscv64": "riscv"}.get(platform.machine())
HEADERS = """
#include <xmmintrin.h>
#include <emmintrin.h>
#include <immintrin.h>
#include <emmintrin.h>
_Static_assert(sizeof(__m128d) == 16 && sizeof(__m128) == 16 && sizeof(__m128i) == 16, "vector size");
_Static_assert(sizeof(__m64) == 8 && _Alignof(__m128i) == 16, "integer ABI");
int i32x4, f64x2, u8x16, u64x2, rvv_add, arm_adds;
#ifdef EQUILANE_NATIVE
#error "backend macro leaked into the application"
#endif
"""


def catalog_calls() -> str:
    """Exercise each Guide signature as an application call, including immediates."""
    catalog = json.loads((ROOT / "src/equilane/data/intel-intrinsics.json").read_bytes())["intrinsics"]
    lines = []
    for entry in catalog.values():
        name = entry["name"]
        signature = entry["prototype"].replace("__int64", "long long")
        result, params = signature.removesuffix(");").split(" " + name + "(")
        params = [] if params == "void" else params.split(", ")
        args = [arg.rsplit(" ", 1)[1] for arg in params]
        params = [arg for arg in params if not arg.endswith(" imm8")]
        values = ", ".join("1" if arg == "imm8" else arg for arg in args)
        statement = "" if result == "void" else "return "
        lines.append(f"{result} app{name}({', '.join(params) or 'void'}) {{ {statement}{name}({values}); }}")
    return "\n".join(lines)


class CompatibilityHeaderTests(unittest.TestCase):
    def test_checked_in_header_is_reproducible(self):
        header = generate_header(ROOT)
        self.assertEqual((INCLUDE / "equilane_sse.h").read_bytes(), header.encode())
        self.assertEqual(len(catalog_calls().splitlines()), 268)

    def compile_syntax(self, role, source):
        command = ["clang", "--target=" + TARGETS[role], *native_compile_flags(role),
                   "-Wall", "-Wextra", "-Werror", "-ffreestanding", "-fsyntax-only",
                   "-I", str(INCLUDE), "-x", "c", "-"]
        return subprocess.run(command, input=source, text=True, capture_output=True, timeout=90)

    @unittest.skipUnless(shutil.which("clang"), "requires Clang")
    def test_guide_calls_compile_on_all_targets(self):
        calls = HEADERS + catalog_calls() + """
        __m128i shift(__m128i a, int n) { return _mm_slli_epi32(a, n); }
        __m128i shift_bytes(__m128i a) { return _mm_bsrli_si128(a, 255); }
        __m128d doubles(__m128d a) { return _mm_shuffle_pd(a, a, _MM_SHUFFLE2(1, 1)); }
        __m128 floats(__m128 a) { return _mm_shuffle_ps(a, a, _MM_SHUFFLE(0, 1, 2, 3)); }
        __m128i lanes(long long hi, long long lo) { return _mm_set_epi64x(hi, lo); }
        """
        for role in TARGETS:
            with self.subTest(role=role):
                compiled = self.compile_syntax(role, calls)
                self.assertEqual(compiled.returncode, 0, compiled.stderr)

    @unittest.skipUnless(shutil.which("clang"), "requires Clang")
    def test_constant_controls_match_clang_restrictions(self):
        # Variable lane-shift counts above are legal. Byte shifts, shuffles,
        # insert and extract need an in-range constant even at low optimization.
        invalid = HEADERS + """
        void invalid(__m128 a, __m128d b, __m128i c, int n) {
            (void)_mm_shuffle_ps(a, a, n);
            (void)_mm_shuffle_pd(b, b, 4);
            (void)_mm_slli_si128(c, -1);
            (void)_mm_srli_si128(c, 256);
            (void)_mm_extract_epi16(c, 8);
            (void)_mm_insert_epi16(c, 7, n);
            (void)_mm_shuffle_epi32(c, n);
            (void)_mm_shufflelo_epi16(c, n);
            (void)_mm_shufflehi_epi16(c, n);
        }
        """
        compiled = self.compile_syntax("arm", invalid)
        self.assertNotEqual(compiled.returncode, 0)
        self.assertEqual(compiled.stderr.count("error: expected a constant immediate"), 5, compiled.stderr)
        self.assertEqual(compiled.stderr.count("error: immediate outside valid range"), 4, compiled.stderr)

    @unittest.skipUnless(sys.platform == "linux" and ROLE and shutil.which("clang"), "requires a native Linux target")
    def test_link_and_execute_sse_callers(self):
        # Exercise every sub-16 byte shift, then controls that must zero all lanes.
        shifts = "\n".join(f"    CHECK_SHIFT({i});" for i in [*range(18), 31, 127, 254, 255])
        port = PREFIXES[ROLE]
        source = HEADERS + catalog_calls() + f"""
#define raw_sqrt_ss {port}_sqrt_scalar_f32x4
#define raw_sqrt_sd {port}_sqrt_scalar_f64x2
""" + """
#include <assert.h>
#include <fenv.h>
#include <string.h>
extern __m128 raw_sqrt_ss(__m128);
extern __m128d raw_sqrt_sd(__m128d);

#define CHECK_SQRT(expr, expected) do { \\
    assert(feclearexcept(FE_ALL_EXCEPT) == 0); \\
    __auto_type result = (expr); \\
    assert(fetestexcept(FE_ALL_EXCEPT) == 0); \\
    assert(memcmp(&result, &(expected), sizeof(result)) == 0); \\
} while (0)
static void check_scalar_sqrt(double unused) {
    // sqrt(9) is exact. Inactive lanes must neither raise flags nor lose -0.
    __m128 x = _mm_set_ps(-0.0f, 4.0f, (float)unused, 9.0f);
    __m128 ss = _mm_set_ps(-0.0f, 4.0f, (float)unused, 3.0f);
    CHECK_SQRT(_mm_sqrt_ss(x), ss);
    CHECK_SQRT(raw_sqrt_ss(x), ss);

    // SSE2 copies a[1]. The suite's unary port instead preserves b[1].
    __m128d a = _mm_set_pd(-0.0, -1.0), b = _mm_set_pd(unused, 9.0);
    __m128d sd = _mm_set_pd(-0.0, 3.0), unary = _mm_set_pd(unused, 3.0);
    CHECK_SQRT(_mm_sqrt_sd(a, b), sd);
    CHECK_SQRT(_mm_sqrt_sd(b, b), unary);
    CHECK_SQRT(raw_sqrt_sd(b), unary);
}
static void check_shift(__m128i left, __m128i right, unsigned n) {
    unsigned char l[16], r[16];
    memcpy(l, &left, 16);
    memcpy(r, &right, 16);
    for (unsigned i = 0; i < 16; ++i) {
        assert(l[i] == (i >= n ? i + 1 - n : 0));
        assert(r[i] == (i + n < 16 ? i + n + 1 : 0));
    }
}
#define CHECK_SHIFT(n) check_shift(_mm_slli_si128(v,n), _mm_srli_si128(v,n), n)
int main(void) {
    __m128i v = _mm_setr_epi8(1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16);
""" + shifts + """
    __m128i x = _mm_set_epi64(_mm_cvtsi64_m64(-123), _mm_cvtsi64_m64(42));
    __m128i y = _mm_set_epi64x(-123, 42);
    assert(memcmp(&x, &y, 16) == 0);
    assert(_mm_cvtsi128_si64(x) == 42);
    assert(_mm_extract_epi16(_mm_insert_epi16(x, 65535, 4), 4) == 65535);
    check_scalar_sqrt(-16.0);  // FE_INVALID if evaluated
    check_scalar_sqrt(2.0);    // FE_INEXACT if evaluated
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            caller = Path(tmp) / "app.c"
            caller.write_text(source)
            exe = Path(tmp) / "app"
            impl = ROOT / "10_official_suite" / ROLE
            required = ("f32x4", "f64x2") if ROLE == "intel" else BLOCKS
            blocks = [str(impl / f"{block}.c") for block in required]
            compiled = subprocess.run(["clang", *native_compile_flags(ROLE), "-I", str(INCLUDE),
                                       str(caller), *blocks, "-lm", "-o", str(exe)],
                                      text=True, capture_output=True, timeout=240)
            self.assertEqual(compiled.returncode, 0, compiled.stderr)
            subprocess.run([str(exe)], check=True, timeout=30)
