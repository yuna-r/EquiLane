"""Case pack for _mm_cvtpd_ps."""

CASE_YAML = """
schema_version: 1
id: sse2.cvt.f64x2.f32x4
description: narrow two binary64 lanes to binary32 and zero the high lanes

intel:
  symbol: intel_mm_cvtpd_ps
  required_isa: [sse2]

openpower:
  symbol: power_mm_cvtpd_ps
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_cvtpd_ps
  required_isa: [neon]

riscv:
  symbol: riscv_mm_cvtpd_ps
  required_isa: [rvv]

signature:
  arguments:
    - {name: a, type: vector, element: f64, lanes: 2}
  return: {type: vector, element: f32, lanes: 4}

input_domain:
  exclude: []

comparison:
  mode: bit_exact

environment:
  fp_rounding_modes: [nearest_even]
  observe_fp_exceptions: true

regressions:
  fp-invalid.v1:
    input_id: "ecfff1b08936d1648c55edde8319a65a03782f9a62e9ad813c2abfcc0b3cdf8f"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f32", "lanes": ["0x7fc00000", "0x00000000", "0x00000000", "0x00000000"]}
  fp-overflow.v1:
    input_id: "d5d85b47157e4903e4f22165d33838abd78a9c8cdadcb68a0c65a72743bd06ac"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [overflow, inexact]
        return: {"element": "f32", "lanes": ["0x7f800000", "0x00000000", "0x00000000", "0x00000000"]}
  fp-underflow.v1:
    input_id: "fbe062ff299f4d534f6c21a2af7aaa356cbb6f85d0baaec34c702d776cd6452b"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [underflow, inexact]
        return: {"element": "f32", "lanes": ["0x00000000", "0x00000000", "0x00000000", "0x00000000"]}
  fp-inexact.v1:
    input_id: "7151bde6ac04c92e4cf5ddb4fa0a9e8d4daed69b90c3a3b4b19ba84d09f6d559"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"element": "f32", "lanes": ["0x3f800000", "0x00000000", "0x00000000", "0x00000000"]}

tags: [endianness-sensitive]
"""

from equilane.casepack_families import conversion_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = conversion_case("sse2.cvt.f64x2.f32x4", "f64x2", "f32x4")
