"""Case pack for _mm_cvtps_epi32."""

CASE_YAML = """
schema_version: 1
id: sse2.cvt.f32x4.i32x4
description: round four binary32 lanes to signed 32-bit integers using nearest-even

intel:
  symbol: intel_mm_cvtps_epi32
  required_isa: [sse2]

openpower:
  symbol: power_mm_cvtps_epi32
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_cvtps_epi32
  required_isa: [neon]

riscv:
  symbol: riscv_mm_cvtps_epi32
  required_isa: [rvv]

signature:
  arguments:
    - {name: a, type: vector, element: f32, lanes: 4}
  return: {type: vector, element: i32, lanes: 4}

input_domain:
  exclude: []

comparison:
  mode: bit_exact

environment:
  fp_rounding_modes: [nearest_even]
  observe_fp_exceptions: true

regressions:
  fp-invalid.v1:
    input_id: "dc79ef39939b7ee16f22e1b8d206df3a94b19281a1e91a458e872351ae1d3ac0"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "i32", "lanes": ["0x80000000", "0x00000000", "0x00000000", "0x00000000"]}
  fp-inexact.v1:
    input_id: "3401c9ee2c3d17b32a6ff0d6b8d8e7c7e5383e9a65ed218856512594dbebc958"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"element": "i32", "lanes": ["0x00000002", "0x00000000", "0x00000000", "0x00000000"]}

tags: []
"""

from equilane.casepack_families import conversion_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = conversion_case("sse2.cvt.f32x4.i32x4", "f32x4", "i32x4")
