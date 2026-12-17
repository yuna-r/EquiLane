"""Case pack for _mm_mul_pd."""

CASE_YAML = """
schema_version: 1
id: sse2.mul.f64x2.default
description: two-lane IEEE 754 binary64 multiplication

intel:
  symbol: intel_mm_mul_pd
  required_isa: [sse2]

openpower:
  symbol: power_mm_mul_pd
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_mul_pd
  required_isa: [neon]

riscv:
  symbol: riscv_mm_mul_pd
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
    input_id: "a70dd503377c4b0c98c023cae9b3e82a362d1810a5984cc8c31abc7a74d236c7"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f64", "lanes": ["0x7ff8000000000001", "0x0000000000000000"]}
  fp-overflow.v1:
    input_id: "4b625b34007c3fad7afe32635168dd7fb40ee2435104fbb2254e7c96177bfefa"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [overflow, inexact]
        return: {"element": "f64", "lanes": ["0x7ff0000000000000", "0x0000000000000000"]}
  fp-underflow.v1:
    input_id: "19e6bdf08836b0e9336d7c5e787df3e596b1eec7b71c81019436cbc187946342"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [underflow, inexact]
        return: {"element": "f64", "lanes": ["0x0000000000000000", "0x0000000000000000"]}
  fp-inexact.v1:
    input_id: "2635fc5afcfaf6e0fbaf9bddc7c91802caca30d21a92d1bd6f0a23dcea249b79"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"element": "f64", "lanes": ["0x3ff0000000000002", "0x0000000000000000"]}

tags: []
"""

from equilane.casepack_families import float_binary_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_binary_case("sse2.mul.f64x2.default", "f64x2", "*")
