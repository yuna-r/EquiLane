"""Case pack for _mm_div_ps."""

CASE_YAML = """
schema_version: 1
id: sse2.div.f32x4.default
description: four-lane IEEE 754 binary32 division

intel:
  symbol: intel_mm_div_ps
  required_isa: [sse2]

openpower:
  symbol: power_mm_div_ps
  required_isa: [power8, vsx]

arm:
  symbol: arm_mm_div_ps
  required_isa: [neon]

riscv:
  symbol: riscv_mm_div_ps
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
    input_id: "5983e54c1493fc9daac720fa7f688e66a00bd0ad57978bc8c4f0db8058af43cd"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [divide-by-zero]
        return: {"element": "f32", "lanes": ["0x7f800000", "0x00000000", "0x00000000", "0x00000000"]}
  fp-invalid.v1:
    input_id: "5e936782b890fffbc470b2500c9d1d851d0927fee5ea7043075385dfdca35c2b"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid]
        return: {"element": "f32", "lanes": ["0xffc00000", "0x00000000", "0x00000000", "0x00000000"]}
  fp-overflow.v1:
    input_id: "a774458e92c1673be80f0f0248c167c8e300b3a41bff0d724720b585cadc5e02"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [overflow, inexact]
        return: {"element": "f32", "lanes": ["0x7f800000", "0x00000000", "0x00000000", "0x00000000"]}
  fp-underflow.v1:
    input_id: "29654b9b00df2376fe22f35a00b3ec9d971d657ff4705196ce4ee5c899598ecc"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [underflow, inexact]
        return: {"element": "f32", "lanes": ["0x00000000", "0x00000000", "0x00000000", "0x00000000"]}
  fp-inexact.v1:
    input_id: "95bef3284eacc0ce11d24003f25de1f020e977901c35abd08c53502544e564a4"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [inexact]
        return: {"element": "f32", "lanes": ["0x3eaaaaab", "0x00000000", "0x00000000", "0x00000000"]}
  fp-exact.v1:
    input_id: "143357a296581e3d223c443a0e7f96bff871713725024ac9eab449e45ab35678"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: []
        return: {"element": "f32", "lanes": ["0x3f800000", "0x00000000", "0x00000000", "0x00000000"]}
  fp-all.v1:
    input_id: "e7c374a93adc124c2478d1b018050aced93bdadc84f670b257ef2306e0543203"
    expected_intel:
      status: ok
      observed:
        fp_exceptions: [invalid, divide-by-zero, overflow, underflow, inexact]
        return: {element: f32, lanes: [0xffc00000, 0x7f800000, 0x7f800000, 0x00000000]}

tags: [nan-sensitive, signed-zero-sensitive]
"""

from equilane.casepack_families import float_binary_case


CASE_ID, MINIMUM_COUNTS, candidates, execute = float_binary_case("sse2.div.f32x4.default", "f32x4", "/")
