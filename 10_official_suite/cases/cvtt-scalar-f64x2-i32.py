"""Case pack for _mm_cvttsd_si32."""

CASE_YAML = """
schema_version: 1
id: sse2.cvtt.f64x2.i32.scalar
description: truncate the low binary64 lane to a signed 32-bit scalar

intel:
  symbol: intel_mm_cvttsd_si32
  required_isa: [sse2]

openpower:
  symbol: power_mm_cvttsd_si32
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_cvttsd_si32
  required_isa: [neon]

riscv:
  symbol: riscv_mm_cvttsd_si32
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
    input_id: "a460ac5463e93cc9c2d9e385f9443c99231e59e90d3a1c1f68f20a6fa470035e"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"bits": "0x80000000", "element": "i32"}
  fp-inexact.v1:
    input_id: "ad76ab3f6b649f85eaa47d2958db937415fad1049cecc1c480590af7a4d29538"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"bits": "0x00000001", "element": "i32"}

tags: [nan-sensitive, rounding-sensitive, signedness-sensitive]
"""

from equilane.casepack_families import float_to_scalar_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_to_scalar_case("sse2.cvtt.f64x2.i32.scalar", "f64x2", "i32", truncate=True)
