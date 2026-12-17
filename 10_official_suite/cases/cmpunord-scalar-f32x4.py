"""Case pack for _mm_cmpunord_ss."""

CASE_YAML = """
schema_version: 1
id: sse2.cmpunord.f32x4.scalar
description: test the low binary32 lanes for unordered operands while preserving the first operand's upper lanes

intel:
  symbol: intel_mm_cmpunord_ss
  required_isa: [sse2]

openpower:
  symbol: power_mm_cmpunord_ss
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_cmpunord_ss
  required_isa: [neon]

riscv:
  symbol: riscv_mm_cmpunord_ss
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
    input_id: "dc0e7562abdc82b06291e04e79a7d5b56423f97e18b8458de3ced8b8198ae50a"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f32", "lanes": ["0xffffffff", "0x00000000", "0x00000000", "0x00000000"]}

tags: [lane-order-sensitive, nan-sensitive]
"""

from equilane.casepack_families import float_compare_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_compare_case("sse2.cmpunord.f32x4.scalar", "f32x4", "unord", scalar_only=True)
