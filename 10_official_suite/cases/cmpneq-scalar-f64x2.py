"""Case pack for _mm_cmpneq_sd."""

CASE_YAML = """
schema_version: 1
id: sse2.cmpneq.f64x2.scalar
description: compare the low binary64 lanes for unordered-or-not-equal while preserving the first operand's high lane

intel:
  symbol: intel_mm_cmpneq_sd
  required_isa: [sse2]

openpower:
  symbol: power_mm_cmpneq_sd
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_cmpneq_sd
  required_isa: [neon]

riscv:
  symbol: riscv_mm_cmpneq_sd
  required_isa: [rvv]

signature:
  arguments:
    - {name: a, type: vector, element: f64, lanes: 2}
    - {name: b, type: vector, element: f64, lanes: 2}
  return: {type: vector, element: f64, lanes: 2}

input_domain:
  exclude: []

comparison:
  mode: bit_exact

environment:
  fp_rounding_modes: [nearest_even]
  observe_fp_exceptions: true

regressions:
  fp-invalid.v1:
    input_id: "20ee1bf38c26da0a3e4f1c0621fa996f5a73d4da6e466ea9120c845d2d6b2b72"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f64", "lanes": ["0xffffffffffffffff", "0x0000000000000000"]}

tags: [lane-order-sensitive, nan-sensitive, signed-zero-sensitive]
"""

from equilane.casepack_families import float_compare_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_compare_case("sse2.cmpneq.f64x2.scalar", "f64x2", "!=", scalar_only=True)
