"""Case pack for _mm_cmpnle_ss."""

CASE_YAML = """
schema_version: 1
id: sse2.cmpnle.f32x4.scalar
description: compare the low binary32 lanes for not-less-than-or-equal, including unordered operands, while preserving upper lanes

intel:
  symbol: intel_mm_cmpnle_ss
  required_isa: [sse2]

openpower:
  symbol: power_mm_cmpnle_ss
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_cmpnle_ss
  required_isa: [neon]

riscv:
  symbol: riscv_mm_cmpnle_ss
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
    input_id: "de6d94b8396e9c5b5c9d537e78421310ccb0e91975fb1eb95334d6ba80aa6e5e"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f32", "lanes": ["0xffffffff", "0x00000000", "0x00000000", "0x00000000"]}

tags: [lane-order-sensitive, nan-sensitive, signed-zero-sensitive]
"""

from equilane.casepack_families import float_compare_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_compare_case("sse2.cmpnle.f32x4.scalar", "f32x4", "!<=", scalar_only=True)
