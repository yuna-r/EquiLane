"""Case pack for _mm_sqrt_sd."""

CASE_YAML = """
schema_version: 1
id: sse2.sqrt.f64x2.scalar
description: square-root the low binary64 lane while preserving the first operand's high lane

intel:
  symbol: intel_mm_sqrt_sd
  required_isa: [sse2]

openpower:
  symbol: power_mm_sqrt_sd
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_sqrt_sd
  required_isa: [neon]

riscv:
  symbol: riscv_mm_sqrt_sd
  required_isa: [rvv]

signature:
  arguments:
    - {name: a, type: vector, element: f64, lanes: 2}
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
    input_id: "2decf46f120f7c1f14b40b116d045bc7c090d5d1ff84081a897590fc31eca51a"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f64", "lanes": ["0xfff8000000000000", "0x0000000000000000"]}
  fp-inexact.v1:
    input_id: "8a665abf7f5a45f611d69c14d6d574fc60a6ad7400f64a13b4d8185e36eb20d9"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"element": "f64", "lanes": ["0x3ff6a09e667f3bcd", "0x0000000000000000"]}

tags: [lane-order-sensitive, nan-sensitive, signed-zero-sensitive]
"""

from equilane.casepack_families import sqrt_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = sqrt_case("sse2.sqrt.f64x2.scalar", "f64x2", scalar_only=True)
