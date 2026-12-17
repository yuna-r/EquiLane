"""Case pack for _mm_cvtsi32_ss."""

CASE_YAML = """
schema_version: 1
id: sse2.cvt.i32.f32x4.scalar
description: convert a signed 32-bit scalar into the low binary32 lane while preserving the upper lanes

intel:
  symbol: intel_mm_cvtsi32_ss
  required_isa: [sse2]

openpower:
  symbol: power_mm_cvtsi32_ss
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_cvtsi32_ss
  required_isa: [neon]

riscv:
  symbol: riscv_mm_cvtsi32_ss
  required_isa: [rvv]

signature:
  arguments:
    - {name: a, type: vector, element: f32, lanes: 4}
    - {name: value, type: scalar, element: i32}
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
    input_id: "b2631cf2e9477e3671604e2a5299dd80cba92e670af625df8caf60d532270790"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"element": "f32", "lanes": ["0x4b800000", "0x00000000", "0x00000000", "0x00000000"]}

tags: [lane-order-sensitive, signedness-sensitive]
"""

from equilane.casepack_families import scalar_conversion_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = scalar_conversion_case("sse2.cvt.i32.f32x4.scalar", "i32", "f32x4")
