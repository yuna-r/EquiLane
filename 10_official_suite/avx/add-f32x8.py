"""Case pack for _mm256_add_ps."""

CASE_YAML = """
schema_version: 1
id: avx.add.f32x8.default
description: Packed f32x8 addition

intel:
  symbol: intel_mm256_add_ps
  required_isa: [avx]

openpower:
  symbol: power_mm256_add_ps
  required_isa: [power8, vsx]

signature:
  arguments:
    - {name: a, type: vector, element: f32, lanes: 8}
    - {name: b, type: vector, element: f32, lanes: 8}
  return: {type: vector, element: f32, lanes: 8}

input_domain:
  exclude: []

comparison:
  mode: bit_exact

environment:
  fp_rounding_modes: [nearest_even]
  observe_fp_exceptions: true

regressions:
  fp-invalid.v1:
    input_id: "77d36baa6ead0fe2de2e880ffb5fb64974e9dec203ce73539abf06042d69c325"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f32", "lanes": ["0x7fc00001", "0x00000000", "0x00000000", "0x00000000", "0x00000000", "0x00000000", "0x00000000", "0x00000000"]}
  fp-overflow.v1:
    input_id: "7ead8f649869e727ddd4cb5aef7b66c15d41a0ca13b3c0200f785f53fe31d1bc"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [overflow, inexact]
        return: {"element": "f32", "lanes": ["0x7f800000", "0x00000000", "0x00000000", "0x00000000", "0x00000000", "0x00000000", "0x00000000", "0x00000000"]}
  fp-inexact.v1:
    input_id: "7516304981869219759a8652290a2bde9829dbbce043b08e08e0ba8010c12189"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"element": "f32", "lanes": ["0x3f800001", "0x00000000", "0x00000000", "0x00000000", "0x00000000", "0x00000000", "0x00000000", "0x00000000"]}

tags: [endianness-sensitive, lane-order-sensitive]
"""

from equilane.casepack_families import float_binary_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_binary_case("avx.add.f32x8.default", "f32x8", "+")
