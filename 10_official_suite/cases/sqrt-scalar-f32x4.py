"""Case pack for _mm_sqrt_ss."""

CASE_YAML = """
schema_version: 1
id: sse2.sqrt.f32x4.scalar
description: square-root the low binary32 lane while preserving the upper lanes

intel:
  symbol: intel_mm_sqrt_ss
  required_isa: [sse2]

openpower:
  symbol: power_mm_sqrt_ss
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_sqrt_ss
  required_isa: [neon]

riscv:
  symbol: riscv_mm_sqrt_ss
  required_isa: [rvv]

signature:
  arguments:
    - {name: a, type: vector, element: f32, lanes: 4}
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
    input_id: "9db72275ec357af4a58cc0b8ba162f71e81bd421de047fc893dcf9290de10f58"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f32", "lanes": ["0xffc00000", "0x00000000", "0x00000000", "0x00000000"]}
  fp-inexact.v1:
    input_id: "29ccd7e9859f3c5c05c6d25ffb9b853512e3b82c9197e417a04d7fa19362b6a3"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"element": "f32", "lanes": ["0x3fb504f3", "0x00000000", "0x00000000", "0x00000000"]}

tags: [lane-order-sensitive, nan-sensitive, signed-zero-sensitive]
"""

from equilane.casepack_families import sqrt_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = sqrt_case("sse2.sqrt.f32x4.scalar", "f32x4", scalar_only=True)
