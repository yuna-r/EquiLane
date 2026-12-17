"""Case pack for _mm_comilt_ss."""

CASE_YAML = """
schema_version: 1
id: sse2.comilt.f32x4.scalar
description: compare low binary32 lanes for ordered less-than and return a scalar flag

intel:
  symbol: intel_mm_comilt_ss
  required_isa: [sse2]

openpower:
  symbol: power_mm_comilt_ss
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_comilt_ss
  required_isa: [neon]

riscv:
  symbol: riscv_mm_comilt_ss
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
    input_id: "f410ebad9af752aef607df2776b1c880084e3470cfd467d98275aff6615eb4b0"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"bits": "0x00000000", "element": "i32"}

tags: [endianness-sensitive, nan-sensitive, signed-zero-sensitive]
"""

from equilane.casepack_families import comi_f32_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = comi_f32_case(
    "sse2.comilt.f32x4.scalar", "lt"
)
