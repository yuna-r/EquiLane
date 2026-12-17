"""Case pack for _mm_cmple_pd."""

CASE_YAML = """
schema_version: 1
id: sse2.cmple.f64x2.default
description: compare two binary64 lanes for ordered less-than-or-equal

intel:
  symbol: intel_mm_cmple_pd
  required_isa: [sse2]

openpower:
  symbol: power_mm_cmple_pd
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_cmple_pd
  required_isa: [neon]

riscv:
  symbol: riscv_mm_cmple_pd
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
    input_id: "5c81b68aec6094e7b39f0b84d19546787528b4e5e940f1945de0d93a51bbb5cb"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f64", "lanes": ["0x0000000000000000", "0xffffffffffffffff"]}

tags: []
"""

from equilane.casepack_families import float_compare_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_compare_case("sse2.cmple.f64x2.default", "f64x2", "<=")
