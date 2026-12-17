"""Case pack for _mm_add_ps."""

CASE_YAML = """
schema_version: 1
id: sse2.add.f32x4.default
description: four-lane IEEE 754 binary32 addition

intel:
  symbol: intel_mm_add_ps
  required_isa: [sse2]

openpower:
  symbol: power_mm_add_ps
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_add_ps
  required_isa: [neon]

riscv:
  symbol: riscv_mm_add_ps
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
    input_id: "8ead26cc31e7a8e0fd4ce775d56c5e8bfcbfe5d18c7ab6c59a2f0c71887676f4"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f32", "lanes": ["0x7fc00001", "0x00000000", "0x00000000", "0x00000000"]}
  fp-overflow.v1:
    input_id: "c00bc74ddf36d4852ea57ba9566f863c65adedb66e5dfe65e032f655d31b26af"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [overflow, inexact]
        return: {"element": "f32", "lanes": ["0x7f800000", "0x00000000", "0x00000000", "0x00000000"]}
  fp-inexact.v1:
    input_id: "6026e045c3b1d037fa72d7ffe7b382bb8b24a9a293b8f0383c2554f0322a5b72"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"element": "f32", "lanes": ["0x3f800001", "0x00000000", "0x00000000", "0x00000000"]}

tags: []
"""

from equilane.casepack_families import float_binary_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_binary_case("sse2.add.f32x4.default", "f32x4", "+")
