"""Case pack for _mm_add_pd."""

CASE_YAML = """
schema_version: 1
id: sse2.add.f64x2.default
description: two-lane IEEE 754 binary64 addition

intel:
  symbol: intel_mm_add_pd
  required_isa: [sse2]

openpower:
  symbol: power_mm_add_pd
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_add_pd
  required_isa: [neon]

riscv:
  symbol: riscv_mm_add_pd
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
    input_id: "d164d8fc92e2aafd32e8120156de4295ef8f9eb7dd5777c7bc611c5e1bbb5c43"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f64", "lanes": ["0x7ff8000000000001", "0x0000000000000000"]}
  fp-overflow.v1:
    input_id: "1b5c76a9a5ace318d4fce89e3edca2dd5e4c0c3212896246ee4c12de0021f84e"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [overflow, inexact]
        return: {"element": "f64", "lanes": ["0x7ff0000000000000", "0x0000000000000000"]}
  fp-inexact.v1:
    input_id: "582d84d018297cb3f9ea05e501bd3f2139bb8763a6b0d23d6e3c5f6acc25fc7c"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"element": "f64", "lanes": ["0x3ff0000000000001", "0x0000000000000000"]}

tags: []
"""

from equilane.casepack_families import float_binary_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_binary_case("sse2.add.f64x2.default", "f64x2", "+")
