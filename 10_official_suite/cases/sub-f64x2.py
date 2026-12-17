"""Case pack for _mm_sub_pd."""

CASE_YAML = """
schema_version: 1
id: sse2.sub.f64x2.default
description: two-lane IEEE 754 binary64 subtraction

intel:
  symbol: intel_mm_sub_pd
  required_isa: [sse2]

openpower:
  symbol: power_mm_sub_pd
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_sub_pd
  required_isa: [neon]

riscv:
  symbol: riscv_mm_sub_pd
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
    input_id: "165b5f1f481ae29333a58036f3c172291a86b0a0a5083dda55a1acfb28799c03"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f64", "lanes": ["0x7ff8000000000001", "0x0000000000000000"]}
  fp-overflow.v1:
    input_id: "e443369a82a15a6fe04246cf2154e5cfcd66cd596ad0dcaddd072ca9037855e3"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [overflow, inexact]
        return: {"element": "f64", "lanes": ["0x7ff0000000000000", "0x0000000000000000"]}
  fp-inexact.v1:
    input_id: "7648dcd00a5bfa54262287901c63208456f9c3dd97143591acfba25030994c15"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"element": "f64", "lanes": ["0x3ff0000000000001", "0x0000000000000000"]}

tags: []
"""

from equilane.casepack_families import float_binary_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_binary_case("sse2.sub.f64x2.default", "f64x2", "-")
