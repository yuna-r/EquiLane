"""Case pack for _mm_add_sd."""

CASE_YAML = """
schema_version: 1
id: sse2.add.f64x2.scalar
description: add the low binary64 lanes while preserving the first operand's high lane

intel:
  symbol: intel_mm_add_sd
  required_isa: [sse2]

openpower:
  symbol: power_mm_add_sd
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_add_sd
  required_isa: [neon]

riscv:
  symbol: riscv_mm_add_sd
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
    input_id: "e6a73dcfd3ecf6c773d2b6538293b8502a0c368fb40432bc2ba40d5c165d59f2"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f64", "lanes": ["0x7ff8000000000001", "0x0000000000000000"]}
  fp-overflow.v1:
    input_id: "22be2d06643cb2dfeeca4e52c3967e9fbae6df0f7567b81e199ba718720c410d"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [overflow, inexact]
        return: {"element": "f64", "lanes": ["0x7ff0000000000000", "0x0000000000000000"]}
  fp-inexact.v1:
    input_id: "898ae97545e946f91ea78ac1698c39d0aecae75bb00a4931fc063cb9ea00318a"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"element": "f64", "lanes": ["0x3ff0000000000001", "0x0000000000000000"]}

tags: []
"""

from equilane.casepack_families import float_binary_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_binary_case("sse2.add.f64x2.scalar", "f64x2", "+", scalar_only=True)
