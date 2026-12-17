"""Case pack for _mm_cvtsd_ss."""

CASE_YAML = """
schema_version: 1
id: sse2.cvt.f64x2.f32x4.scalar
description: narrow the low binary64 lane into binary32 while preserving the first operand's upper binary32 lanes

intel:
  symbol: intel_mm_cvtsd_ss
  required_isa: [sse2]

openpower:
  symbol: power_mm_cvtsd_ss
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_cvtsd_ss
  required_isa: [neon]

riscv:
  symbol: riscv_mm_cvtsd_ss
  required_isa: [rvv]

signature:
  arguments:
    - {name: a, type: vector, element: f32, lanes: 4}
    - {name: b, type: vector, element: f64, lanes: 2}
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
    input_id: "2147045cbd746784b9c16af861e88b2460ce9d5450aaa6c04731d0d1b4089f6c"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f32", "lanes": ["0x7fc00000", "0x00000000", "0x00000000", "0x00000000"]}
  fp-overflow.v1:
    input_id: "5707fc1ca375c81a2a5048311218a2d7347125b7a7615a523e7563d0ed300eb0"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [overflow, inexact]
        return: {"element": "f32", "lanes": ["0x7f800000", "0x00000000", "0x00000000", "0x00000000"]}
  fp-underflow.v1:
    input_id: "46e5bc83face10fdff705a9dc78c4addb4d5cb07bb539aac5264c6c3720fb73a"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [underflow, inexact]
        return: {"element": "f32", "lanes": ["0x00000000", "0x00000000", "0x00000000", "0x00000000"]}
  fp-inexact.v1:
    input_id: "f2376ea13279a8c56685b9d1c55f3a5d1db26dcc0c21dc1e43511a485bb9b633"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"element": "f32", "lanes": ["0x3f800000", "0x00000000", "0x00000000", "0x00000000"]}

tags: [lane-order-sensitive, nan-sensitive, signed-zero-sensitive]
"""

from equilane.casepack_families import scalar_conversion_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = scalar_conversion_case("sse2.cvt.f64x2.f32x4.scalar", "f64x2", "f32x4")
