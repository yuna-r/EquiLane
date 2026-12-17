"""Case pack for _mm_max_pd."""

CASE_YAML = """
schema_version: 1
id: sse2.max.f64x2.default
description: packed binary64 maximum with SSE2 NaN and signed-zero selection semantics

intel:
  symbol: intel_mm_max_pd
  required_isa: [sse2]

openpower:
  symbol: power_mm_max_pd
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_max_pd
  required_isa: [neon]

riscv:
  symbol: riscv_mm_max_pd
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
    input_id: "9f84f12f6174cc7b7311cb802ee715cd77d8cad9bfc095391a798164e066fdb0"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f64", "lanes": ["0x3ff0000000000000", "0x0000000000000000"]}

tags: [nan-sensitive, signed-zero-sensitive]
"""

from equilane.casepack_families import minmax_f64_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = minmax_f64_case("sse2.max.f64x2.default", "max")
