"""Case pack for _mm_comineq_sd."""

CASE_YAML = """
schema_version: 1
id: sse2.comineq.f64x2.scalar
description: scalar ordered/unordered binary64 comparison of the low lanes

intel:
  symbol: intel_mm_comineq_sd
  required_isa: [sse2]

openpower:
  symbol: power_mm_comineq_sd
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_comineq_sd
  required_isa: [neon]

riscv:
  symbol: riscv_mm_comineq_sd
  required_isa: [rvv]

signature:
  arguments:
    - {name: a, type: vector, element: f64, lanes: 2}
    - {name: b, type: vector, element: f64, lanes: 2}
  return: {type: scalar, element: i32}

input_domain:
  exclude: []

comparison:
  mode: bit_exact

environment:
  fp_rounding_modes: [nearest_even]
  observe_fp_exceptions: true

regressions:
  fp-invalid.v1:
    input_id: "246b579060678d72b45b1b9a713f5f541b0664035caf98bc6ccc2a4e4bddf752"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"bits": "0x00000001", "element": "i32"}

tags: [endianness-sensitive, nan-sensitive]
"""

from equilane.casepack_families import comi_f64_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = comi_f64_case("sse2.comineq.f64x2.scalar", "neq")
