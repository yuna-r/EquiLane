"""Case pack for _mm_comile_ss."""

CASE_YAML = """
schema_version: 1
id: sse2.comile.f32x4.scalar
description: compare low binary32 lanes for ordered less-or-equal and return a scalar flag

intel:
  symbol: intel_mm_comile_ss
  required_isa: [sse2]

openpower:
  symbol: power_mm_comile_ss
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_comile_ss
  required_isa: [neon]

riscv:
  symbol: riscv_mm_comile_ss
  required_isa: [rvv]

signature:
  arguments:
    - {name: a, type: vector, element: f32, lanes: 4}
    - {name: b, type: vector, element: f32, lanes: 4}
  return: {type: scalar, element: i32}

input_domain:
  exclude: []

comparison:
  mode: bit_exact

environment:
  fp_rounding_modes: [nearest_even]
  observe_fp_exceptions: true

regressions:
  fp-invalid.v1:
    input_id: "64bea1b3d2a5afc5a4ff396f749f0638d0178f122bd1f5aa44f28111baeb12fb"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"bits": "0x00000000", "element": "i32"}

tags: [endianness-sensitive, nan-sensitive, signed-zero-sensitive]
"""

from equilane.casepack_families import comi_f32_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = comi_f32_case(
    "sse2.comile.f32x4.scalar", "le"
)
