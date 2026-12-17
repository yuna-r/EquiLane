"""Case pack for _mm_cvtps_pd."""

CASE_YAML = """
schema_version: 1
id: sse2.cvt.f32x4.f64x2
description: widen the low two binary32 lanes to exact binary64 values

intel:
  symbol: intel_mm_cvtps_pd
  required_isa: [sse2]

openpower:
  symbol: power_mm_cvtps_pd
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_cvtps_pd
  required_isa: [neon]

riscv:
  symbol: riscv_mm_cvtps_pd
  required_isa: [rvv]

signature:
  arguments:
    - {name: a, type: vector, element: f32, lanes: 4}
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
    input_id: "782277535a158feff2d57c4179c75ba2b23a1cda873bb88b09fb54aed457018f"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f64", "lanes": ["0x7ff8000020000000", "0x0000000000000000"]}

tags: [endianness-sensitive]
"""

from equilane.casepack_families import conversion_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = conversion_case("sse2.cvt.f32x4.f64x2", "f32x4", "f64x2")
