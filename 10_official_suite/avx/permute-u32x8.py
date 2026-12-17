"""Case pack for _mm256_permutevar8x32_epi32."""

CASE_YAML = """
schema_version: 1
id: avx2.permute.u32x8.default
description: Index across both 128-bit halves using the low three selector bits

intel:
  symbol: intel_mm256_permutevar8x32_epi32
  required_isa: [avx2]

openpower:
  symbol: power_mm256_permutevar8x32_epi32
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
from equilane.development import vector


CASE_ID, MINIMUM_COUNTS, candidates, _ = binary_case(
    "avx2.permute.u32x8.default", "u32x8", "+",
    examples=[(tuple(range(8)), (4, 5, 6, 7, 8, 9, 10, 11))],
)


def execute(record):
    a, b = (record["operands"][name]["lanes"] for name in ("a", "b"))
    return {"return": vector("u32", tuple(int(a[int(i, 16) & 7], 16) for i in b))}
