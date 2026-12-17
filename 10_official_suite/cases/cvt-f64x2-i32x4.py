"""Case pack for _mm_cvtpd_epi32."""

CASE_YAML = """
schema_version: 1
id: sse2.cvt.f64x2.i32x4
description: round two binary64 lanes to signed 32-bit integers and zero the high lanes

intel:
  symbol: intel_mm_cvtpd_epi32
  required_isa: [sse2]

openpower:
  symbol: power_mm_cvtpd_epi32
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_cvtpd_epi32
  required_isa: [neon]

riscv:
  symbol: riscv_mm_cvtpd_epi32
  required_isa: [rvv]

signature:
  arguments:
    - {name: a, type: vector, element: f64, lanes: 2}
  return: {type: vector, element: i32, lanes: 4}

input_domain:
  exclude: []

comparison:
  mode: bit_exact

environment:
  fp_rounding_modes: [nearest_even]
  observe_fp_exceptions: true

regressions:
  fp-invalid.v1:
    input_id: "c2299bcbfd08d94f6528bcfcf43e440e358801753642ff54ccb40e7a77945ffa"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "i32", "lanes": ["0x80000000", "0x00000000", "0x00000000", "0x00000000"]}
  fp-inexact.v1:
    input_id: "bb102d2dc4fa49059051ef8fbbe25b96e895f98b7ff8b79e74fd474596044e42"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"element": "i32", "lanes": ["0x00000002", "0x00000000", "0x00000000", "0x00000000"]}

tags: [endianness-sensitive]
"""

from equilane.casepack_families import conversion_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = conversion_case("sse2.cvt.f64x2.i32x4", "f64x2", "i32x4")
