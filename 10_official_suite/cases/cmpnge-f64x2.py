"""Case pack for _mm_cmpnge_pd."""

CASE_YAML = """
schema_version: 1
id: sse2.cmpnge.f64x2.default
description: compare binary64 lanes for not-greater-than-or-equal, including unordered operands

intel:
  symbol: intel_mm_cmpnge_pd
  required_isa: [sse2]

openpower:
  symbol: power_mm_cmpnge_pd
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_cmpnge_pd
  required_isa: [neon]

riscv:
  symbol: riscv_mm_cmpnge_pd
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
    input_id: "e993545ffd6a1a51c3add8eefb7b1f469e43bfe6e7e753a146cdfb582c7b6773"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f64", "lanes": ["0xffffffffffffffff", "0x0000000000000000"]}

tags: []
"""

from equilane.casepack_families import float_compare_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_compare_case("sse2.cmpnge.f64x2.default", "f64x2", "!>=")
