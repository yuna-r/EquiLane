"""Case pack for _mm_sub_ps."""

CASE_YAML = """
schema_version: 1
id: sse2.sub.f32x4.default
description: four-lane IEEE 754 binary32 subtraction

intel:
  symbol: intel_mm_sub_ps
  required_isa: [sse2]

openpower:
  symbol: power_mm_sub_ps
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_sub_ps
  required_isa: [neon]

riscv:
  symbol: riscv_mm_sub_ps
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
    input_id: "2043620c8a761aec245900ccc89157b581eae9bb5a9942a74ab7da363b56afc1"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f32", "lanes": ["0x7fc00001", "0x00000000", "0x00000000", "0x00000000"]}
  fp-overflow.v1:
    input_id: "b2ec90c643238de583e29952eecdbef55474c7568d3efa7752795634f31eb97c"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [overflow, inexact]
        return: {"element": "f32", "lanes": ["0x7f800000", "0x00000000", "0x00000000", "0x00000000"]}
  fp-inexact.v1:
    input_id: "0449a1ce0eeab2d443ab86a3657d00d0f574a7e690fe5b1095a733d76a29e121"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"element": "f32", "lanes": ["0x3f800001", "0x00000000", "0x00000000", "0x00000000"]}

tags: [signed-zero-sensitive]
"""

from equilane.casepack_families import float_binary_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_binary_case("sse2.sub.f32x4.default", "f32x4", "-")
