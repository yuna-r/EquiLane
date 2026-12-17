"""Case pack for _mm_cvtss_sd."""

CASE_YAML = """
schema_version: 1
id: sse2.cvt.f32x4.f64x2.scalar
description: widen the low binary32 lane into binary64 while preserving the first operand's high binary64 lane

intel:
  symbol: intel_mm_cvtss_sd
  required_isa: [sse2]

openpower:
  symbol: power_mm_cvtss_sd
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_cvtss_sd
  required_isa: [neon]

riscv:
  symbol: riscv_mm_cvtss_sd
  required_isa: [rvv]

signature:
  arguments:
    - {name: a, type: vector, element: f64, lanes: 2}
    - {name: b, type: vector, element: f32, lanes: 4}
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
    input_id: "a6ae0dc9d55e1754a093c9240475cb2da541a6e7a8ecafac7f3a51b13933b938"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f64", "lanes": ["0x7ff8000020000000", "0x0000000000000000"]}

tags: [lane-order-sensitive, nan-sensitive, signed-zero-sensitive]
"""

from equilane.casepack_families import scalar_conversion_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = scalar_conversion_case("sse2.cvt.f32x4.f64x2.scalar", "f32x4", "f64x2")
