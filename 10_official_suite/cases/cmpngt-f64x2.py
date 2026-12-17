"""Case pack for _mm_cmpngt_pd."""

CASE_YAML = """
schema_version: 1
id: sse2.cmpngt.f64x2.default
description: compare binary64 lanes for not-greater-than, including unordered operands

intel:
  symbol: intel_mm_cmpngt_pd
  required_isa: [sse2]

openpower:
  symbol: power_mm_cmpngt_pd
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_cmpngt_pd
  required_isa: [neon]

riscv:
  symbol: riscv_mm_cmpngt_pd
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
    input_id: "8734f1716dfff24a50732877efb5cbcdd1acd023a36b2fe2fceda32e113e33c9"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f64", "lanes": ["0xffffffffffffffff", "0xffffffffffffffff"]}

tags: []
"""

from equilane.casepack_families import float_compare_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_compare_case("sse2.cmpngt.f64x2.default", "f64x2", "!>")
