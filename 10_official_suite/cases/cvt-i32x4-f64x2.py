"""Case pack for _mm_cvtepi32_pd."""

CASE_YAML = """
schema_version: 1
id: sse2.cvt.i32x4.f64x2
description: convert the low two signed 32-bit lanes to exact binary64 values

intel:
  symbol: intel_mm_cvtepi32_pd
  required_isa: [sse2]

openpower:
  symbol: power_mm_cvtepi32_pd
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_cvtepi32_pd
  required_isa: [neon]

riscv:
  symbol: riscv_mm_cvtepi32_pd
  required_isa: [rvv]

signature:
  arguments:
    - {name: a, type: vector, element: i32, lanes: 4}
  return: {type: vector, element: f64, lanes: 2}

input_domain:
  exclude: []

comparison:
  mode: bit_exact

environment:
  fp_rounding_modes: [nearest_even]
  observe_fp_exceptions: true

regressions:
  fp-exact.v1:
    input_id: "97bda1f3f5f4212afff48feb1a20d0ca03c8672c717e09f5fb159b25e112d196"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: []
        return: {"element": "f64", "lanes": ["0x41dfffffffc00000", "0x0000000000000000"]}

tags: [endianness-sensitive]
"""

from equilane.casepack_families import conversion_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = conversion_case("sse2.cvt.i32x4.f64x2", "i32x4", "f64x2")
