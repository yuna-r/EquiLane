"""Case pack for _mm_cvtsi32_sd."""

CASE_YAML = """
schema_version: 1
id: sse2.cvt.i32.f64x2.scalar
description: convert a signed 32-bit scalar into the low binary64 lane while preserving the high lane

intel:
  symbol: intel_mm_cvtsi32_sd
  required_isa: [sse2]

openpower:
  symbol: power_mm_cvtsi32_sd
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_cvtsi32_sd
  required_isa: [neon]

riscv:
  symbol: riscv_mm_cvtsi32_sd
  required_isa: [rvv]

signature:
  arguments:
    - {name: a, type: vector, element: f64, lanes: 2}
    - {name: value, type: scalar, element: i32}
  return: {type: vector, element: f64, lanes: 2}

input_domain:
  exclude: []

comparison:
  mode: bit_exact

environment:
  fp_rounding_modes: [nearest_even]
  observe_fp_exceptions: true

regressions:
  fp-exact.v1:
    input_id: "46adf4049e965e931c35d8c2655848b07cff8fe67ae7f9e9479ee24d51a2e220"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: []
        return: {"element": "f64", "lanes": ["0x41dfffffffc00000", "0x0000000000000000"]}

tags: [lane-order-sensitive, signedness-sensitive]
"""

from equilane.casepack_families import scalar_conversion_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = scalar_conversion_case("sse2.cvt.i32.f64x2.scalar", "i32", "f64x2")
