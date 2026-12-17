"""Case pack for _mm_cmpunord_ps."""

CASE_YAML = """
schema_version: 1
id: sse2.cmpunord.f32x4.default
description: test four binary32 lanes for unordered operands

intel:
  symbol: intel_mm_cmpunord_ps
  required_isa: [sse2]

openpower:
  symbol: power_mm_cmpunord_ps
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_cmpunord_ps
  required_isa: [neon]

riscv:
  symbol: riscv_mm_cmpunord_ps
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
    input_id: "2c0eef0ab0c2cdce77c4b5fb3b77d0e9afd1127fb941f6f469681c2ccaeb6d4b"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f32", "lanes": ["0xffffffff", "0x00000000", "0x00000000", "0x00000000"]}

tags: []
"""

from equilane.casepack_families import float_compare_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_compare_case("sse2.cmpunord.f32x4.default", "f32x4", "unord")
