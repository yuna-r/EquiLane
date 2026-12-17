"""Case pack for _mm_mul_ps."""

CASE_YAML = """
schema_version: 1
id: sse2.mul.f32x4.default
description: four-lane IEEE 754 binary32 multiplication

intel:
  symbol: intel_mm_mul_ps
  required_isa: [sse2]

openpower:
  symbol: power_mm_mul_ps
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_mul_ps
  required_isa: [neon]

riscv:
  symbol: riscv_mm_mul_ps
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
    input_id: "fa6f6f24c3ef5ef0fc64b440cfaf74b41889b05cdf25b9f44d72eb586f63660e"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f32", "lanes": ["0x7fc00001", "0x00000000", "0x00000000", "0x00000000"]}
  fp-overflow.v1:
    input_id: "1bf7af58d5a44da15267102dd4c3585bd13badda87122b0f1f079327d49efeb3"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [overflow, inexact]
        return: {"element": "f32", "lanes": ["0x7f800000", "0x00000000", "0x00000000", "0x00000000"]}
  fp-underflow.v1:
    input_id: "b9bf6cd4cb2f55185f93809b16bf3a3044a62494818845dafcd4a96a04483019"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [underflow, inexact]
        return: {"element": "f32", "lanes": ["0x00000000", "0x00000000", "0x00000000", "0x00000000"]}
  fp-inexact.v1:
    input_id: "5987de20de209eb618f50b3e9514b50659dd009022d5815562b4bf7ed65e42b2"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"element": "f32", "lanes": ["0x3f800002", "0x00000000", "0x00000000", "0x00000000"]}

tags: [signed-zero-sensitive]
"""

from equilane.casepack_families import float_binary_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_binary_case("sse2.mul.f32x4.default", "f32x4", "*")
