"""Case pack for _mm_cvttsd_si64."""

CASE_YAML = """
schema_version: 1
id: sse2.cvtt.f64x2.i64.scalar
description: truncate the low binary64 lane to a signed 64-bit scalar

intel:
  symbol: intel_mm_cvttsd_si64
  required_isa: [sse2]

openpower:
  symbol: power_mm_cvttsd_si64
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_cvttsd_si64
  required_isa: [neon]

riscv:
  symbol: riscv_mm_cvttsd_si64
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
    input_id: "0c748ecd80255a8a11fe397f5c236eee7e333363e586e77345898568ad2a724a"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"bits": "0x8000000000000000", "element": "i64"}
  fp-inexact.v1:
    input_id: "3c0dfd545a5e0ae4fd6b04982b2e52ee2c007bbcdef806bdbc8f3963885de3d8"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"bits": "0x0000000000000001", "element": "i64"}

tags: [nan-sensitive, rounding-sensitive, signedness-sensitive]
"""

from equilane.casepack_families import float_to_scalar_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_to_scalar_case("sse2.cvtt.f64x2.i64.scalar", "f64x2", "i64", truncate=True)
