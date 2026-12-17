"""Case pack for _mm_div_sd."""

CASE_YAML = """
schema_version: 1
id: sse2.div.f64x2.scalar
description: divide the low binary64 lanes while preserving the first operand's high lane

intel:
  symbol: intel_mm_div_sd
  required_isa: [sse2]

openpower:
  symbol: power_mm_div_sd
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_div_sd
  required_isa: [neon]

riscv:
  symbol: riscv_mm_div_sd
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
    input_id: "b2e55c0bf3e96887231c204bc8afff51d90aa5db4b3b99f5f35b043ffbd70597"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [divide-by-zero]
        return: {"element": "f64", "lanes": ["0x7ff0000000000000", "0x0000000000000000"]}
  fp-invalid.v1:
    input_id: "2bb5e6d32ae8145a93129a8ec58f2970aaa2fa2389c0806275705b226b425481"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f64", "lanes": ["0xfff8000000000000", "0x0000000000000000"]}
  fp-overflow.v1:
    input_id: "88de27c5021fbd4315231d971e471746b6a0e210382576cf34bf68c2604de95f"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [overflow, inexact]
        return: {"element": "f64", "lanes": ["0x7ff0000000000000", "0x0000000000000000"]}
  fp-underflow.v1:
    input_id: "3507205952620860e8b2b8c619aa527e70654689fd494e60e0b60ed1781db0bc"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [underflow, inexact]
        return: {"element": "f64", "lanes": ["0x0000000000000000", "0x0000000000000000"]}
  fp-inexact.v1:
    input_id: "44f2f53ce51dfb5ae5fc8afcc0edb047e87f2707d7ad8b48902687012c8e13e6"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"element": "f64", "lanes": ["0x3fd5555555555555", "0x0000000000000000"]}
  fp-exact.v1:
    input_id: "420f1ca220e0cb547ceed33e8adf5d57a8c8e401519f76f89aada89520944a78"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: []
        return: {"element": "f64", "lanes": ["0x3ff0000000000000", "0x0000000000000000"]}

tags: [lane-order-sensitive, nan-sensitive, signed-zero-sensitive]
"""

from equilane.casepack_families import float_binary_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_binary_case("sse2.div.f64x2.scalar", "f64x2", "/", scalar_only=True)
