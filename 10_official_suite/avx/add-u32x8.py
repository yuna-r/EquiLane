"""Case pack for _mm256_add_epi32."""

CASE_YAML = """
schema_version: 1
id: avx2.add.u32x8.default
description: Packed u32x8 addition

intel:
  symbol: intel_mm256_add_epi32
  required_isa: [avx2]

openpower:
  symbol: power_mm256_add_epi32
  required_isa: [power8, vsx]

signature:
  arguments:
    - {name: a, type: vector, element: u32, lanes: 8}
    - {name: b, type: vector, element: u32, lanes: 8}
  return: {type: vector, element: u32, lanes: 8}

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


CASE_ID, MINIMUM_COUNTS, candidates, execute = binary_case("avx2.add.u32x8.default", "u32x8", "+")
