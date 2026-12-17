"""Case pack for _mm_cvtsd_si32."""

CASE_YAML = """
schema_version: 1
id: sse2.cvt.f64x2.i32.scalar
description: round the low binary64 lane to a signed 32-bit scalar using nearest-even

intel:
  symbol: intel_mm_cvtsd_si32
  required_isa: [sse2]

openpower:
  symbol: power_mm_cvtsd_si32
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_cvtsd_si32
  required_isa: [neon]

riscv:
  symbol: riscv_mm_cvtsd_si32
  required_isa: [rvv]

signature:
  arguments:
    - {name: a, type: vector, element: f64, lanes: 2}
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
    input_id: "f7baedca2e22090ba75d05f6ac3ba25770ffad8fa7f4bd0d4caea2a66dd10136"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"bits": "0x80000000", "element": "i32"}
  fp-inexact.v1:
    input_id: "fd1b164570ae81ebcf152ca93c14169c6a9fd431943ef830d3c304be924bf8e6"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"bits": "0x00000002", "element": "i32"}

tags: [nan-sensitive, rounding-sensitive, signedness-sensitive]
"""

from equilane.casepack_families import float_to_scalar_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_to_scalar_case("sse2.cvt.f64x2.i32.scalar", "f64x2", "i32")
