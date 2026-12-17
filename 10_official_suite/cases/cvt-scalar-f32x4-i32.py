"""Case pack for _mm_cvtss_si32."""

CASE_YAML = """
schema_version: 1
id: sse2.cvt.f32x4.i32.scalar
description: round the low binary32 lane to a signed 32-bit scalar using nearest-even

intel:
  symbol: intel_mm_cvtss_si32
  required_isa: [sse2]

openpower:
  symbol: power_mm_cvtss_si32
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_cvtss_si32
  required_isa: [neon]

riscv:
  symbol: riscv_mm_cvtss_si32
  required_isa: [rvv]

signature:
  arguments:
    - {name: a, type: vector, element: f32, lanes: 4}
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
    input_id: "9846915c106803c7de07f7f71b573a1fa7cb4702c56ccfffb080613e9f0b8ef5"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"bits": "0x80000000", "element": "i32"}
  fp-inexact.v1:
    input_id: "5af85ea4fb6e6025e94bda88cbf011cb755ef1be00f22a9171dccc370df9f6c5"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"bits": "0x00000002", "element": "i32"}

tags: [nan-sensitive, rounding-sensitive, signedness-sensitive]
"""

from equilane.casepack_families import float_to_scalar_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_to_scalar_case("sse2.cvt.f32x4.i32.scalar", "f32x4", "i32")
