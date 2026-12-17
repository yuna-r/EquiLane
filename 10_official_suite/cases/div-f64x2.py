"""Case pack for _mm_div_pd."""

CASE_YAML = """
schema_version: 1
id: sse2.div.f64x2.default
description: two-lane IEEE 754 binary64 division

intel:
  symbol: intel_mm_div_pd
  required_isa: [sse2]

openpower:
  symbol: power_mm_div_pd
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_div_pd
  required_isa: [neon]

riscv:
  symbol: riscv_mm_div_pd
  required_isa: [rvv]

signature:
  arguments:
    - {name: a, type: vector, element: f64, lanes: 2}
    - {name: b, type: vector, element: f64, lanes: 2}
  return: {type: vector, element: f64, lanes: 2}

input_domain:
  exclude: []

comparison:
  mode: bit_exact

environment:
  fp_rounding_modes: [nearest_even]
  observe_fp_exceptions: true

regressions:
  fp-divide-by-zero.v1:
    input_id: "24004720e0cce0c18c11e7aa305c1f294c2772273ab708d5e88ce9b96b76af2e"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [divide-by-zero]
        return: {"element": "f64", "lanes": ["0x7ff0000000000000", "0x0000000000000000"]}
  fp-invalid.v1:
    input_id: "2efe61f5ab0f230e7b2b99f92e8cb73a2ee1e30b58512143e58ff3809bb0f241"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f64", "lanes": ["0xfff8000000000000", "0x0000000000000000"]}
  fp-overflow.v1:
    input_id: "d12ac64c2d20071e12b11f5fe5ef7b0e7db6c334bfe5202155f6851e68aa4994"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [overflow, inexact]
        return: {"element": "f64", "lanes": ["0x7ff0000000000000", "0x0000000000000000"]}
  fp-underflow.v1:
    input_id: "8c73ce8c979d10c664f1b5a05c84bdf7360b2fecd955fab57fd849498c523e34"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [underflow, inexact]
        return: {"element": "f64", "lanes": ["0x0000000000000000", "0x0000000000000000"]}
  fp-inexact.v1:
    input_id: "3304e646c6bc7b1b94a175eede9056ad2660152276e6306a87e1cfc7fd10ffde"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"element": "f64", "lanes": ["0x3fd5555555555555", "0x0000000000000000"]}
  fp-exact.v1:
    input_id: "67666117db4ae62019d8e3d41980db0b1686819d59c14901f50f6ec724daf959"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: []
        return: {"element": "f64", "lanes": ["0x3ff0000000000000", "0x0000000000000000"]}

tags: [nan-sensitive, signed-zero-sensitive]
"""

from equilane.casepack_families import float_binary_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_binary_case("sse2.div.f64x2.default", "f64x2", "/")
