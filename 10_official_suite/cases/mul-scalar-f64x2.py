"""Case pack for _mm_mul_sd."""

CASE_YAML = """
schema_version: 1
id: sse2.mul.f64x2.scalar
description: multiply the low binary64 lanes while preserving the first operand's high lane

intel:
  symbol: intel_mm_mul_sd
  required_isa: [sse2]

openpower:
  symbol: power_mm_mul_sd
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_mul_sd
  required_isa: [neon]

riscv:
  symbol: riscv_mm_mul_sd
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
  fp-invalid.v1:
    input_id: "8478553b8e7a7f637e49213a4a67b2691263d25b8e064795ab7dbd424bed372e"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f64", "lanes": ["0x7ff8000000000001", "0x0000000000000000"]}
  fp-overflow.v1:
    input_id: "12c23bbc273b04463ef75505f8a38ffacaaf731ca975d4e766a2da031b955592"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [overflow, inexact]
        return: {"element": "f64", "lanes": ["0x7ff0000000000000", "0x0000000000000000"]}
  fp-underflow.v1:
    input_id: "931155f7ccc940625fd676ca338e1eaf5c4cae031110c82d63ace3e71de9ed33"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [underflow, inexact]
        return: {"element": "f64", "lanes": ["0x0000000000000000", "0x0000000000000000"]}
  fp-inexact.v1:
    input_id: "c9241e997ba540b8aaf434f36696d383e4973f802f26cd9bb0ba67ac3c4d6eb5"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"element": "f64", "lanes": ["0x3ff0000000000002", "0x0000000000000000"]}

tags: [lane-order-sensitive, signed-zero-sensitive]
"""

from equilane.casepack_families import float_binary_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_binary_case("sse2.mul.f64x2.scalar", "f64x2", "*", scalar_only=True)
