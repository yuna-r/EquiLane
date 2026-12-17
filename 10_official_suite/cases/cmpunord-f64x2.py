"""Case pack for _mm_cmpunord_pd."""

CASE_YAML = """
schema_version: 1
id: sse2.cmpunord.f64x2.default
description: test two binary64 lanes for unordered operands

intel:
  symbol: intel_mm_cmpunord_pd
  required_isa: [sse2]

openpower:
  symbol: power_mm_cmpunord_pd
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_cmpunord_pd
  required_isa: [neon]

riscv:
  symbol: riscv_mm_cmpunord_pd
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
    input_id: "ccb6b07cff65e6bd16e1af1375c063ddbe4bc76ad93d0dca5db156ebd8ff942c"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f64", "lanes": ["0xffffffffffffffff", "0x0000000000000000"]}

tags: []
"""

from equilane.casepack_families import float_compare_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_compare_case("sse2.cmpunord.f64x2.default", "f64x2", "unord")
