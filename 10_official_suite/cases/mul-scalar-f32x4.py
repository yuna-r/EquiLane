"""Case pack for _mm_mul_ss."""

CASE_YAML = """
schema_version: 1
id: sse2.mul.f32x4.scalar
description: multiply the low binary32 lanes while preserving the first operand's upper lanes

intel:
  symbol: intel_mm_mul_ss
  required_isa: [sse2]

openpower:
  symbol: power_mm_mul_ss
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_mul_ss
  required_isa: [neon]

riscv:
  symbol: riscv_mm_mul_ss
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
    input_id: "9342e8d6aab06a0d10e1ac89c0e7b2ade971e859adb6519341d36f71432512b2"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f32", "lanes": ["0x7fc00001", "0x00000000", "0x00000000", "0x00000000"]}
  fp-overflow.v1:
    input_id: "cd631971cdbf0a8f80892d606f64b8d0d50654b9977d119e425979f4306b2882"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [overflow, inexact]
        return: {"element": "f32", "lanes": ["0x7f800000", "0x00000000", "0x00000000", "0x00000000"]}
  fp-underflow.v1:
    input_id: "de7961ca6708b79905185ccd7820099de9efd3cf4c00b7596111b3a392f06641"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [underflow, inexact]
        return: {"element": "f32", "lanes": ["0x00000000", "0x00000000", "0x00000000", "0x00000000"]}
  fp-inexact.v1:
    input_id: "dc639c9b607611017d16564645ce77c640d7a2bcfd97786eca2a4ebaebe57347"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"element": "f32", "lanes": ["0x3f800002", "0x00000000", "0x00000000", "0x00000000"]}

tags: [lane-order-sensitive, signed-zero-sensitive]
"""

from equilane.casepack_families import float_binary_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_binary_case("sse2.mul.f32x4.scalar", "f32x4", "*", scalar_only=True)
