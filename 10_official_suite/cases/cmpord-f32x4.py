"""Case pack for _mm_cmpord_ps."""

CASE_YAML = """
schema_version: 1
id: sse2.cmpord.f32x4.default
description: test four binary32 lanes for ordered operands

intel:
  symbol: intel_mm_cmpord_ps
  required_isa: [sse2]

openpower:
  symbol: power_mm_cmpord_ps
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_cmpord_ps
  required_isa: [neon]

riscv:
  symbol: riscv_mm_cmpord_ps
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
    input_id: "0fc8c8c64a82bb642ea5c55661e6896401056c271ad99cad4c1cdd96d25a9b8e"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f32", "lanes": ["0x00000000", "0xffffffff", "0xffffffff", "0xffffffff"]}

tags: [nan-sensitive]
"""

from equilane.casepack_families import float_compare_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_compare_case("sse2.cmpord.f32x4.default", "f32x4", "ord")
