"""Case pack for _mm_div_ss."""

CASE_YAML = """
schema_version: 1
id: sse2.div.f32x4.scalar
description: divide the low binary32 lanes while preserving the first operand's upper lanes

intel:
  symbol: intel_mm_div_ss
  required_isa: [sse2]

openpower:
  symbol: power_mm_div_ss
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_div_ss
  required_isa: [neon]

riscv:
  symbol: riscv_mm_div_ss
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
  fp-divide-by-zero.v1:
    input_id: "eda12ec126d39d55dbc19cfd46562b76c6a1c4201db6e96e46a532940f670bb3"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [divide-by-zero]
        return: {"element": "f32", "lanes": ["0x7f800000", "0x00000000", "0x00000000", "0x00000000"]}
  fp-invalid.v1:
    input_id: "4f93ce73c73564252673cc5fa517a661de1c21b1d46e26bfd106f62122eacc62"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f32", "lanes": ["0xffc00000", "0x00000000", "0x00000000", "0x00000000"]}
  fp-overflow.v1:
    input_id: "6c443ab40f4cbb5379a32270c87fd9b15fbdb79597d7ea37eec0979fa90b8375"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [overflow, inexact]
        return: {"element": "f32", "lanes": ["0x7f800000", "0x00000000", "0x00000000", "0x00000000"]}
  fp-underflow.v1:
    input_id: "9643fd7b26e2f2b2d26f27e031ba09546b6ce31ad69596e0ec5b28e849605682"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [underflow, inexact]
        return: {"element": "f32", "lanes": ["0x00000000", "0x00000000", "0x00000000", "0x00000000"]}
  fp-inexact.v1:
    input_id: "52cce2d94547a0d8223b0c49cc168b6bacccaef52a1ffd5fbf03c7ff750b2ea3"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"element": "f32", "lanes": ["0x3eaaaaab", "0x00000000", "0x00000000", "0x00000000"]}
  fp-exact.v1:
    input_id: "6fb67fc92bae3471974e16cd6918baf86dc3304fbcf3643dd93ad9a500a8fbfe"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: []
        return: {"element": "f32", "lanes": ["0x3f800000", "0x00000000", "0x00000000", "0x00000000"]}

tags: [lane-order-sensitive, nan-sensitive, signed-zero-sensitive]
"""

from equilane.casepack_families import float_binary_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_binary_case("sse2.div.f32x4.scalar", "f32x4", "/", scalar_only=True)
