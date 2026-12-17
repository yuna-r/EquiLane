"""Case pack for _mm_cmpord_pd."""

CASE_YAML = """
schema_version: 1
id: sse2.cmpord.f64x2.default
description: test two binary64 lanes for ordered operands

intel:
  symbol: intel_mm_cmpord_pd
  required_isa: [sse2]

openpower:
  symbol: power_mm_cmpord_pd
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_cmpord_pd
  required_isa: [neon]

riscv:
  symbol: riscv_mm_cmpord_pd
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
    input_id: "7ab6011fdf81775d75225762cc15310cb3527b3de3cfd24c9092e29134f2ef10"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f64", "lanes": ["0x0000000000000000", "0xffffffffffffffff"]}

tags: []
"""

from equilane.casepack_families import float_compare_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_compare_case("sse2.cmpord.f64x2.default", "f64x2", "ord")
