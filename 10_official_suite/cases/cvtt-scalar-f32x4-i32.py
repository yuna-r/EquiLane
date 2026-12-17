"""Case pack for _mm_cvttss_si32."""

CASE_YAML = """
schema_version: 1
id: sse2.cvtt.f32x4.i32.scalar
description: truncate the low binary32 lane to a signed 32-bit scalar

intel:
  symbol: intel_mm_cvttss_si32
  required_isa: [sse2]

openpower:
  symbol: power_mm_cvttss_si32
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_cvttss_si32
  required_isa: [neon]

riscv:
  symbol: riscv_mm_cvttss_si32
  required_isa: [rvv]

signature:
  arguments:
    - {name: a, type: vector, element: f32, lanes: 4}
  return: {type: scalar, element: i32}

input_domain:
  exclude: []

comparison:
  mode: bit_exact

environment:
  fp_rounding_modes: [nearest_even]
  observe_fp_exceptions: true

regressions:
  fp-invalid.v1:
    input_id: "b92d81f0d5d21c9a711fd156158ffab3ee91e5571ef7c4bbe44270919af7ee38"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"bits": "0x80000000", "element": "i32"}
  fp-inexact.v1:
    input_id: "0268cbf970c0919b99ef4c23f645ff5fbd7e96d70aa2fb9ca7486575221f4b4d"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"bits": "0x00000001", "element": "i32"}

tags: [nan-sensitive, rounding-sensitive, signedness-sensitive]
"""

from equilane.casepack_families import float_to_scalar_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_to_scalar_case("sse2.cvtt.f32x4.i32.scalar", "f32x4", "i32", truncate=True)
