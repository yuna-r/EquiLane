"""Case pack for _mm_sqrt_pd."""

CASE_YAML = """
schema_version: 1
id: sse2.sqrt.f64x2.default
description: two-lane IEEE 754 binary64 square root with SSE special-value results

intel:
  symbol: intel_mm_sqrt_pd
  required_isa: [sse2]

openpower:
  symbol: power_mm_sqrt_pd
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_sqrt_pd
  required_isa: [neon]

riscv:
  symbol: riscv_mm_sqrt_pd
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
    input_id: "2023b924258bb52b4e8bdff5992a2ee862fd72249991b8d4d57851e518a41cc3"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f64", "lanes": ["0xfff8000000000000", "0x0000000000000000"]}
  fp-inexact.v1:
    input_id: "2fd1ab4262ba59c2686ed191a80f44b830066b0aaa87424904a29ab8d6925eb4"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"element": "f64", "lanes": ["0x3ff6a09e667f3bcd", "0x0000000000000000"]}

tags: [nan-sensitive, signed-zero-sensitive]
"""

from equilane.casepack_families import sqrt_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = sqrt_case("sse2.sqrt.f64x2.default", "f64x2")
