"""Case pack for _mm_cmpunord_sd."""

CASE_YAML = """
schema_version: 1
id: sse2.cmpunord.f64x2.scalar
description: test the low binary64 lanes for unordered operands while preserving the first operand's high lane

intel:
  symbol: intel_mm_cmpunord_sd
  required_isa: [sse2]

openpower:
  symbol: power_mm_cmpunord_sd
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_cmpunord_sd
  required_isa: [neon]

riscv:
  symbol: riscv_mm_cmpunord_sd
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
    input_id: "a316386ac1f5ef67a38fc4dbdb3f9b6d75051ad23bdf06ca854f0fa2005ec579"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f64", "lanes": ["0xffffffffffffffff", "0x0000000000000000"]}

tags: [lane-order-sensitive, nan-sensitive]
"""

from equilane.casepack_families import float_compare_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_compare_case("sse2.cmpunord.f64x2.scalar", "f64x2", "unord", scalar_only=True)
