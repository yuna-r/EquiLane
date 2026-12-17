"""Case pack for _mm_cmpneq_pd."""

CASE_YAML = """
schema_version: 1
id: sse2.cmpneq.f64x2.default
description: compare two binary64 lanes for unordered inequality

intel:
  symbol: intel_mm_cmpneq_pd
  required_isa: [sse2]

openpower:
  symbol: power_mm_cmpneq_pd
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_cmpneq_pd
  required_isa: [neon]

riscv:
  symbol: riscv_mm_cmpneq_pd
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
    input_id: "1e37aba17a92093de900ccec59a9c2fe819ed113b283dc5eeb9489d6a7bea3f3"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f64", "lanes": ["0xffffffffffffffff", "0x0000000000000000"]}

tags: []
"""

from equilane.casepack_families import float_compare_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_compare_case("sse2.cmpneq.f64x2.default", "f64x2", "!=")
