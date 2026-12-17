"""Case pack for _mm_cvtepi32_ps."""

CASE_YAML = """
schema_version: 1
id: sse2.cvt.i32x4.f32x4
description: convert four signed 32-bit lanes to nearest-even binary32 values

intel:
  symbol: intel_mm_cvtepi32_ps
  required_isa: [sse2]

openpower:
  symbol: power_mm_cvtepi32_ps
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_cvtepi32_ps
  required_isa: [neon]

riscv:
  symbol: riscv_mm_cvtepi32_ps
  required_isa: [rvv]

signature:
  arguments:
    - {name: a, type: vector, element: i32, lanes: 4}
  return: {type: vector, element: f32, lanes: 4}

input_domain:
  exclude: []

comparison:
  mode: bit_exact

environment:
  fp_rounding_modes: [nearest_even]
  observe_fp_exceptions: true

regressions:
  fp-inexact.v1:
    input_id: "4eaba093f2a77c432d494cc15d0ed13b5a648ed00df93a5e455bf65c5aa6ee8c"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"element": "f32", "lanes": ["0x4b800000", "0x00000000", "0x00000000", "0x00000000"]}

tags: []
"""

from equilane.casepack_families import conversion_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = conversion_case("sse2.cvt.i32x4.f32x4", "i32x4", "f32x4")
