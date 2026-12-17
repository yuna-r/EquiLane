"""Case pack for _mm_sub_sd."""

CASE_YAML = """
schema_version: 1
id: sse2.sub.f64x2.scalar
description: subtract the low binary64 lanes while preserving the first operand's high lane

intel:
  symbol: intel_mm_sub_sd
  required_isa: [sse2]

openpower:
  symbol: power_mm_sub_sd
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_sub_sd
  required_isa: [neon]

riscv:
  symbol: riscv_mm_sub_sd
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
    input_id: "68be24c5482b924367293de23029126d35d5152e6c2051fe85bd0c0dc6355de2"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f64", "lanes": ["0x7ff8000000000001", "0x0000000000000000"]}
  fp-overflow.v1:
    input_id: "a7ddeb14eb2a303ebf25cf11a0e9a82bdae2c100c0bdc7ea787ffadf640e4e30"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [overflow, inexact]
        return: {"element": "f64", "lanes": ["0x7ff0000000000000", "0x0000000000000000"]}
  fp-inexact.v1:
    input_id: "e819b14df1c144ac4d8c7d32365bea0963558299f3e32a59336fb84be9273ad1"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"element": "f64", "lanes": ["0x3ff0000000000001", "0x0000000000000000"]}

tags: [lane-order-sensitive, signed-zero-sensitive]
"""

from equilane.casepack_families import float_binary_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_binary_case("sse2.sub.f64x2.scalar", "f64x2", "-", scalar_only=True)
