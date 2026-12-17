"""Case pack for _mm_cvttps_epi32."""

CASE_YAML = """
schema_version: 1
id: sse2.cvtt.f32x4.i32x4
description: truncate four binary32 lanes to signed 32-bit integers

intel:
  symbol: intel_mm_cvttps_epi32
  required_isa: [sse2]

openpower:
  symbol: power_mm_cvttps_epi32
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_cvttps_epi32
  required_isa: [neon]

riscv:
  symbol: riscv_mm_cvttps_epi32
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
    input_id: "f9e7d66e06d0be1926886f17e7ae5bc81d8697f5a8e3ebf8c2c23285be73ad86"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "i32", "lanes": ["0x80000000", "0x00000000", "0x00000000", "0x00000000"]}
  fp-inexact.v1:
    input_id: "e7e599b2687744b8a0cdd45962d54c55c6118c166bbbe5a19649a109e1133421"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"element": "i32", "lanes": ["0x00000001", "0x00000000", "0x00000000", "0x00000000"]}

tags: []
"""

from equilane.casepack_families import conversion_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = conversion_case("sse2.cvtt.f32x4.i32x4", "f32x4", "i32x4", truncate=True)
