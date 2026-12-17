"""Case pack for _mm_cmpneq_ps."""

CASE_YAML = """
schema_version: 1
id: sse2.cmpneq.f32x4.default
description: compare four binary32 lanes for unordered inequality

intel:
  symbol: intel_mm_cmpneq_ps
  required_isa: [sse2]

openpower:
  symbol: power_mm_cmpneq_ps
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_cmpneq_ps
  required_isa: [neon]

riscv:
  symbol: riscv_mm_cmpneq_ps
  required_isa: [rvv]

signature:
  arguments:
    - {name: a, type: vector, element: f32, lanes: 4}
    - {name: b, type: vector, element: f32, lanes: 4}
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
    input_id: "78be8b658dd7334a771091aec4469c05c04c1ef498273890d2fc2cfc5119a5f2"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f32", "lanes": ["0xffffffff", "0x00000000", "0x00000000", "0x00000000"]}

tags: [nan-sensitive, signed-zero-sensitive]
"""

from equilane.casepack_families import float_compare_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_compare_case("sse2.cmpneq.f32x4.default", "f32x4", "!=")
