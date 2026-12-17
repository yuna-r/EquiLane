"""Case pack for _mm_add_ss."""

CASE_YAML = """
schema_version: 1
id: sse2.add.f32x4.scalar
description: add the low binary32 lanes while preserving the first operand's upper lanes

intel:
  symbol: intel_mm_add_ss
  required_isa: [sse2]

openpower:
  symbol: power_mm_add_ss
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_add_ss
  required_isa: [neon]

riscv:
  symbol: riscv_mm_add_ss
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
    input_id: "1f8604c677626343bd513bdfe1bf7544b758ee9c364ddcde8afcb0023185cfe7"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f32", "lanes": ["0x7fc00001", "0x00000000", "0x00000000", "0x00000000"]}
  fp-overflow.v1:
    input_id: "db414fcb8ceb34cd3d1106c90475457bb1a7d4aad063550be9070cc1fa6e98af"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [overflow, inexact]
        return: {"element": "f32", "lanes": ["0x7f800000", "0x00000000", "0x00000000", "0x00000000"]}
  fp-inexact.v1:
    input_id: "41324827bf97de199119c26250dd1a94e4c6beaa8dfee3787cbbc6a1bd76b78d"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"element": "f32", "lanes": ["0x3f800001", "0x00000000", "0x00000000", "0x00000000"]}

tags: [lane-order-sensitive, signed-zero-sensitive]
"""

from equilane.casepack_families import float_binary_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_binary_case("sse2.add.f32x4.scalar", "f32x4", "+", scalar_only=True)
