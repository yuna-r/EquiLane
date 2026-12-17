"""Case pack for _mm_sqrt_ps."""

CASE_YAML = """
schema_version: 1
id: sse2.sqrt.f32x4.default
description: four-lane IEEE 754 binary32 square root with SSE special-value results

intel:
  symbol: intel_mm_sqrt_ps
  required_isa: [sse2]

openpower:
  symbol: power_mm_sqrt_ps
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_sqrt_ps
  required_isa: [neon]

riscv:
  symbol: riscv_mm_sqrt_ps
  required_isa: [rvv]

signature:
  arguments:
    - {name: a, type: vector, element: f32, lanes: 4}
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
    input_id: "dd06a80ef662750d3c41082c18b37646bff7afc968a69c2fc7147e8d037b79b1"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f32", "lanes": ["0xffc00000", "0x00000000", "0x00000000", "0x00000000"]}
  fp-inexact.v1:
    input_id: "a9c46b1038ca473dd314551b4b1b570bc161c39bc61530c443bb366d1bb10c0f"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"element": "f32", "lanes": ["0x3fb504f3", "0x00000000", "0x00000000", "0x00000000"]}

tags: [nan-sensitive, signed-zero-sensitive]
"""

from equilane.casepack_families import sqrt_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = sqrt_case("sse2.sqrt.f32x4.default", "f32x4")
