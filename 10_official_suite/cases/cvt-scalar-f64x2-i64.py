"""Case pack for _mm_cvtsd_si64."""

CASE_YAML = """
schema_version: 1
id: sse2.cvt.f64x2.i64.scalar
description: round the low binary64 lane to a signed 64-bit scalar using nearest-even

intel:
  symbol: intel_mm_cvtsd_si64
  required_isa: [sse2]

openpower:
  symbol: power_mm_cvtsd_si64
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_cvtsd_si64
  required_isa: [neon]

riscv:
  symbol: riscv_mm_cvtsd_si64
  required_isa: [rvv]

signature:
  arguments:
    - {name: a, type: vector, element: f64, lanes: 2}
  return: {type: scalar, element: i64}

input_domain:
  exclude: []

comparison:
  mode: bit_exact

environment:
  fp_rounding_modes: [nearest_even]
  observe_fp_exceptions: true

regressions:
  fp-invalid.v1:
    input_id: "1c888167303d8df35594e3c96e32831986a9f2185b1818f470e5428fa3c04bc5"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"bits": "0x8000000000000000", "element": "i64"}
  fp-inexact.v1:
    input_id: "c4bf5d58538eda9c3b659a9094aa745022ed19cf0f137b4109f9e98713cefe03"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"bits": "0x0000000000000002", "element": "i64"}

tags: [nan-sensitive, rounding-sensitive, signedness-sensitive]
"""

from equilane.casepack_families import float_to_scalar_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_to_scalar_case("sse2.cvt.f64x2.i64.scalar", "f64x2", "i64")
