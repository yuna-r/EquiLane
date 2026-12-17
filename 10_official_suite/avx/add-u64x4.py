"""Case pack for _mm256_add_epi64."""

CASE_YAML = """
schema_version: 1
id: avx2.add.u64x4.default
description: Packed u64x4 addition

intel:
  symbol: intel_mm256_add_epi64
  required_isa: [avx2]

openpower:
  symbol: power_mm256_add_epi64
  required_isa: [power8, vsx]

signature:
  arguments:
    - {name: a, type: vector, element: u64, lanes: 4}
    - {name: b, type: vector, element: u64, lanes: 4}
  return: {type: vector, element: u64, lanes: 4}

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


CASE_ID, MINIMUM_COUNTS, candidates, execute = binary_case("avx2.add.u64x4.default", "u64x4", "+")
