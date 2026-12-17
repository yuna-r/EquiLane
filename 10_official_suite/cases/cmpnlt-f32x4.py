"""Case pack for _mm_cmpnlt_ps."""

CASE_YAML = """
schema_version: 1
id: sse2.cmpnlt.f32x4.default
description: compare binary32 lanes for not-less-than, including unordered operands

intel:
  symbol: intel_mm_cmpnlt_ps
  required_isa: [sse2]

openpower:
  symbol: power_mm_cmpnlt_ps
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_cmpnlt_ps
  required_isa: [neon]

riscv:
  symbol: riscv_mm_cmpnlt_ps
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
    input_id: "4439a5e10fb34afc3a5168da145fad46acd6d713db9425b8c78ad42e9229de3c"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f32", "lanes": ["0xffffffff", "0xffffffff", "0xffffffff", "0xffffffff"]}

tags: [nan-sensitive, signed-zero-sensitive]
"""

from equilane.casepack_families import float_compare_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_compare_case("sse2.cmpnlt.f32x4.default", "f32x4", "!<")
