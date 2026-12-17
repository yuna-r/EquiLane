"""Case pack for _mm_cvttpd_epi32."""

CASE_YAML = """
schema_version: 1
id: sse2.cvtt.f64x2.i32x4
description: truncate two binary64 lanes to signed 32-bit integers and zero the high lanes

intel:
  symbol: intel_mm_cvttpd_epi32
  required_isa: [sse2]

openpower:
  symbol: power_mm_cvttpd_epi32
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_cvttpd_epi32
  required_isa: [neon]

riscv:
  symbol: riscv_mm_cvttpd_epi32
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
    input_id: "ce2caf1e85362320763364dbe29aad544c543530dcc62a3ee254d0cb68fe96d8"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "i32", "lanes": ["0x80000000", "0x00000000", "0x00000000", "0x00000000"]}
  fp-inexact.v1:
    input_id: "8eae637fa3ddd64471f6a0881a16291bc00bf21d0f234c3339d4042d95c08bd1"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"element": "i32", "lanes": ["0x00000001", "0x00000000", "0x00000000", "0x00000000"]}

tags: [endianness-sensitive]
"""

from equilane.casepack_families import conversion_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = conversion_case("sse2.cvtt.f64x2.i32x4", "f64x2", "i32x4", truncate=True)
