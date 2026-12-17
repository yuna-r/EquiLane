"""Case pack for _mm_min_ss."""

CASE_YAML = """
schema_version: 1
id: sse2.min.f32x4.scalar
description: select the low binary32 minimum while preserving the first operand's upper lanes

intel:
  symbol: intel_mm_min_ss
  required_isa: [sse2]

openpower:
  symbol: power_mm_min_ss
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_min_ss
  required_isa: [neon]

riscv:
  symbol: riscv_mm_min_ss
  required_isa: [rvv]

signature:
  arguments:
    - {name: a, type: vector, element: f32, lanes: 4}
    - {name: b, type: vector, element: f32, lanes: 4}
  return: {type: vector, element: f32, lanes: 4}

input_domain:
  exclude: []

comparison:
  mode: bit_exact

environment:
  fp_rounding_modes: [nearest_even]
  observe_fp_exceptions: true

regressions:
  fp-invalid.v1:
    input_id: "98e28a9cf1d5a4568a2aa1e2289ae2a47d0ef771511ac4faa29cc4d87e06871d"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f32", "lanes": ["0x3f800000", "0x00000000", "0x00000000", "0x00000000"]}

tags: [lane-order-sensitive, nan-sensitive, signed-zero-sensitive]
"""

from equilane.casepack_families import minmax_float_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = minmax_float_case("sse2.min.f32x4.scalar", "f32x4", "min", scalar_only=True)
