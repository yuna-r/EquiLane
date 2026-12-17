"""Case pack for _mm_max_sd."""

CASE_YAML = """
schema_version: 1
id: sse2.max.f64x2.scalar
description: select the low binary64 maximum while preserving the first operand's high lane

intel:
  symbol: intel_mm_max_sd
  required_isa: [sse2]

openpower:
  symbol: power_mm_max_sd
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_max_sd
  required_isa: [neon]

riscv:
  symbol: riscv_mm_max_sd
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
    input_id: "470303d6665e13023b9bfa8a8e263023035512068baec2b0ef68e10a85033750"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f64", "lanes": ["0x3ff0000000000000", "0x0000000000000000"]}

tags: [lane-order-sensitive, nan-sensitive, signed-zero-sensitive]
"""

from equilane.casepack_families import minmax_float_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = minmax_float_case("sse2.max.f64x2.scalar", "f64x2", "max", scalar_only=True)
