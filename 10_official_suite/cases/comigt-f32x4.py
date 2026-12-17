"""Case pack for _mm_comigt_ss."""

CASE_YAML = """
schema_version: 1
id: sse2.comigt.f32x4.scalar
description: compare low binary32 lanes for ordered greater-than and return a scalar flag

intel:
  symbol: intel_mm_comigt_ss
  required_isa: [sse2]

openpower:
  symbol: power_mm_comigt_ss
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_comigt_ss
  required_isa: [neon]

riscv:
  symbol: riscv_mm_comigt_ss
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
    input_id: "1996d71f595b37f29c56c49c0c18dd27e92a833774d90a4514a72ba8ba7327b2"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"bits": "0x00000000", "element": "i32"}

tags: [endianness-sensitive, nan-sensitive, signed-zero-sensitive]
"""

from equilane.casepack_families import comi_f32_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = comi_f32_case(
    "sse2.comigt.f32x4.scalar", "gt"
)
