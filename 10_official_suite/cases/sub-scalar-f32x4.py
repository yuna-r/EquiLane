"""Case pack for _mm_sub_ss."""

CASE_YAML = """
schema_version: 1
id: sse2.sub.f32x4.scalar
description: subtract the low binary32 lanes while preserving the first operand's upper lanes

intel:
  symbol: intel_mm_sub_ss
  required_isa: [sse2]

openpower:
  symbol: power_mm_sub_ss
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_sub_ss
  required_isa: [neon]

riscv:
  symbol: riscv_mm_sub_ss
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
    input_id: "542e5fd8c56f58c30881612e0b41154cf284f7a9acef1633c182447eb975c399"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f32", "lanes": ["0x7fc00001", "0x00000000", "0x00000000", "0x00000000"]}
  fp-overflow.v1:
    input_id: "236c458c818686e2a2b04701b1c17202a2e8a7d71c6b7f62af9347196f5f5e8b"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [overflow, inexact]
        return: {"element": "f32", "lanes": ["0x7f800000", "0x00000000", "0x00000000", "0x00000000"]}
  fp-inexact.v1:
    input_id: "51d74193723e6f3c2924b274dc792ee9985ec77b40eab99425a056abd3c6637d"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"element": "f32", "lanes": ["0x3f800001", "0x00000000", "0x00000000", "0x00000000"]}

tags: [lane-order-sensitive, signed-zero-sensitive]
"""

from equilane.casepack_families import float_binary_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_binary_case("sse2.sub.f32x4.scalar", "f32x4", "-", scalar_only=True)
