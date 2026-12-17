"""Case pack for _mm256_add_epi8."""

CASE_YAML = """
schema_version: 1
id: avx2.add.u8x32.default
description: Packed u8x32 addition

intel:
  symbol: intel_mm256_add_epi8
  required_isa: [avx2]

openpower:
  symbol: power_mm256_add_epi8
  required_isa: [power8, vsx]

signature:
  arguments:
    - {name: a, type: vector, element: u8, lanes: 32}
    - {name: b, type: vector, element: u8, lanes: 32}
  return: {type: vector, element: u8, lanes: 32}

input_domain:
  exclude: []

comparison:
  mode: bit_exact

environment:
  fp_rounding_modes: [nearest_even]
  observe_fp_exceptions: false

tags: [endianness-sensitive, lane-order-sensitive]
"""

from equilane.casepack_families import binary_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = binary_case("avx2.add.u8x32.default", "u8x32", "+")
