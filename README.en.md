# EquiLane

[日本語](README.md) | [English](README.en.md)

**Verify that Intel Intrinsics have been ported correctly to other CPUs.**

EquiLane uses the Intel Intrinsics Guide and results from the Intel implementation as its reference.
It checks whether the OpenPOWER, ARM64 NEON, and RISC-V RVV ports reproduce the required behavior.
The repository includes 268 operations, input generation, bit-level comparison, mismatch replay, and HTML reports.

**The 268 operations do not cover the entire Intel Intrinsics Guide.** The standard SSE/SSE2 suite registers 268 of the 7,126 names in Guide 3.6.9.
There are 78 unregistered SSE names excluding SVML, and 46 unregistered SSE2 names.
The [coverage audit and missing-name lists](documentation/intrinsic-coverage.json) count aliases and macros as separate names.

[Published guide and reports](https://yuna-r.github.io/EquiLane/index.en.html)

## Execution results for 1,895 additional candidates

The separate **SIMDe pure-value extension of 1,895 candidates** was processed in all four environments
using the same 60,392 inputs. Every candidate was built and its outcome recorded.
Intel results come from actual intrinsics after their CPU-feature guards pass.

| Environment | Candidates whose C implementation ran | `ok` inputs | CPU unsupported |
|---|---:|---:|---:|
| Intel | 552 / 1,895 | 17,540 | 1,343 candidates / 42,852 inputs |
| ARM64 | 1,895 / 1,895 | 60,392 | 0 |
| OpenPOWER | 1,895 / 1,895 | 60,392 | 0 |
| RISC-V64 | 1,895 / 1,895 | 60,392 | 0 |

Return bytes were compared for the 17,540 inputs executable on both Intel and each target.
The recorded raw differences are 1,008 for ARM64, 981 for OpenPOWER, and 1,735 for RISC-V64.
Approximate reciprocal/rsqrt error bounds and undefined upper bits in widening casts still require
evaluation under each API's specification. The saved report recorded floating-point flags as diagnostics.
The current extended comparison includes them in the verdict.
Execution completion and specification conformance are separate results.

[Read the execution report in your browser](https://yuna-r.github.io/EquiLane/extended/index.en.html) · [Japanese](https://yuna-r.github.io/EquiLane/extended/)

Search functions and inspect argument, Intel and target return values directly in HTML.
The [saved HTML](reports/extended-1895/index.en.html) and [measured summary JSON](reports/extended-1895/execution-summary.json) are also included.

After switching to Docker VMM, the same Ubuntu environment still exposed no AVX-512 support, and an unguarded AVX-512 instruction raised SIGILL. `QEMU_CPU=max` made no difference. The limitation is in the current x86 emulation environment. [Diagnostic measurements](documentation/intel-cpu-diagnosis.json) are retained.

## Extended suites and floating-point exceptions

`extended-compare` and `extended-report` compare every return byte and five floating-point exceptions
(invalid operation, division by zero, overflow, underflow and inexact) for each input with two `ok` observations.
A flag difference alone fails the comparison. An input with both kinds of differences counts once.

Re-evaluating the saved observations above yields the following counts for the 17,540 comparable inputs per port.
Freshly generated vectors for unmasked AVX division also exercise each exception, exact results and combined flags.

| Port | Return bytes differ | Flags alone differ | Total mismatched inputs |
|---|---:|---:|---:|
| ARM64 | 1,008 | 560 | 1,568 |
| OpenPOWER | 981 | 561 | 1,542 |
| RISC-V64 | 1,735 | 435 | 2,170 |

Run these suites separately from `all`. Choose a fresh directory for each run to retain previous results.

```sh
./docker/run.sh masked artifacts/masked
./docker/run.sh fp16 artifacts/fp16
./docker/run.sh amx artifacts/amx
EQUILANE_EXTENDED_COUNT=8 ./docker/extended.sh artifacts/avx-fp \
  --name _mm256_div_ps --name _mm256_div_pd --name _mm256_ceil_ps
```

- **Masked (233 candidates) and FP16 (117)** default to 32 inputs each. Independent checks cover inactive lanes against the original merge source or zero, and unexpected flags with all lanes disabled. Three-port agreement is reported separately, even when Intel AVX-512 instructions are unavailable.
- **AMX (27 operations)** compares configuration, tiles and memory between C and Python on each platform, then compares portable C outputs across all four. Native Intel AMX remains unverified.
- **Reports** are available in the output directory as `index.en.html` (English) and `index.html` (Japanese). Select a SIMD port to search intrinsics. Expand an FP difference count to see the first affected input and both sets of flags.
- **Rebuild the reports** with `equilane extended-report --input artifacts/masked` or `equilane amx-report --input artifacts/amx`. These commands recheck the original inputs, results and build evidence.
- **Exit codes** are 0 for agreement, 1 for a difference and 2 for unavailable comparisons or incomplete evidence. An AMX exit code of 0 covers portable parity only.

In the SIMD `compare-<role>/summary.json`, inspect `return_mismatched_inputs` and `fp_exceptions`.
The latter contains `flags_only_inputs` and per-flag `missing` and `extra` counts relative to Intel.
Individual differences are retained in `differences.jsonl`. Coverage of all 7,126 Guide names remains incomplete.
The [earlier checkpoint](documentation/pause-status.json) describes the historical state.

## Compare all four environments

The shared verification environment is **Ubuntu 26.04 LTS in Docker**.
Install Docker and Buildx, then run this command from the repository root.
The [Docker guide](docker/guide.en.json) explains how to enable emulation for other CPUs.

```sh
./docker/run.sh all
```

This builds each image, runs the C implementations, and compares their results with Intel.
The first run takes longer while compilers and other dependencies are installed. When it finishes, open:

```text
artifacts/docker/pipeline-report.html
```

| Target | Instruction set used by the C implementation | Docker platform |
|---|---|---|
| Intel | SSE2 | `linux/amd64` |
| OpenPOWER | POWER8 / VSX | `linux/ppc64le` |
| ARM64 | NEON | `linux/arm64` |
| RISC-V64 | RVV 1.0 | `linux/riscv64` |

The host CPU's architecture runs directly; other architectures run through an emulator.
Emulated results are recorded as observations from that execution environment.
They are not measurements from a collection of four physical CPU systems.

## Read results using the Intel Intrinsics Guide

For an intrinsic such as `_mm_add_pd`:

1. Check its prototype and Operation in the Guide to understand its arguments, return value, and behavior.
2. Open EquiLane's [add-f64x2 case](10_official_suite/cases/add-f64x2.py) to see the input types, comparison rule, and symbols for each target.
3. Find that case in the report and compare the Intel and target outputs. For a mismatch, inspect the input, expected bits, and observed bits.

The Guide's intrinsic names are mapped to EquiLane case IDs and implementation symbols.
The Guide's ISA requirements and each port's required ISA are recorded separately.
NaN signs and payloads, signed zero, and other bit-level differences remain visible in the results.

**Exit code 1 means that results differed from Intel within the tested input set.**
Inspect the port to determine why it does not satisfy the behavior required by the case contract.
Execution errors, unsupported cases, and invalid inputs are reported separately; first check which outcome occurred.

## Test existing intrinsic calls in an application

The same C source can use Intel header and function names on all four targets.

```c
#include <xmmintrin.h>

void divide4(float *out, const float *a, const float *b)
{
    _mm_storeu_ps(out, _mm_div_ps(_mm_loadu_ps(a), _mm_loadu_ps(b)));
}
```

With Clang on Linux, add these two lines to the application's CMake project. Replace `app` with the existing target.

```cmake
add_subdirectory(path/to/EquiLane equilane-build EXCLUDE_FROM_ALL)
target_link_libraries(app PRIVATE EquiLane::compat)
```

Intel uses Clang's own headers. ARM64, OpenPOWER and RISC-V use the
[compatibility headers](include/equilane/compat) and a static library built from the six native C blocks.
The supported surface covers the 268 registered SSE/SSE2 operations through
`xmmintrin.h`, `emmintrin.h` and `immintrin.h`. AVX, inline x86 assembly and architecture detection in applications are outside this scope.

```sh
./docker/run.sh compat
```

Search for an intrinsic in `artifacts/docker-compat/compat/report.html`. The report compares direct calls
with header calls on each CPU, then compares each path with Intel using the same inputs.
Exit codes are 0 for a match, 1 for differences and 2 for incomplete verification.
The [shared example](examples/compat/intrinsics.c) tests both header orders at `-O0` and `-O2`.
Checks include unaligned loads followed by division and a store, and the upper lane of the two-operand `_mm_sqrt_sd`.

For a single target, use `run-native --compat`. The `replay` command selects the original call path from the bundle.
After a case definition change, run `PYTHONPATH=src python3 -m equilane.compat_headers` from the source root
to regenerate the header. Add `--check` to detect drift without changing files.

### Compare GCC's PowerPC division headers

GCC 15.2 implements PowerPC [`_mm_div_ps`](https://github.com/gcc-mirror/gcc/blob/releases/gcc-15.2.0/gcc/config/rs6000/xmmintrin.h#L367-L371) and
[`_mm_div_pd`](https://github.com/gcc-mirror/gcc/blob/releases/gcc-15.2.0/gcc/config/rs6000/emmintrin.h#L309-L313) with vector `/`.
After `compat` finishes, compile [the division caller](examples/compat/packed_division.c) against the installed
GCC headers and compare its results with the recorded Intel and EquiLane observations.
On a host emulating OpenPOWER, run the following command.

```sh
docker run --rm --platform linux/ppc64le -e QEMU_CPU=power9 \
  -v "$PWD/artifacts/docker-compat:/results" equilane/ubuntu26.04:openpower \
  python3 tools/compare_gcc_division.py --directory /results
```

Open `artifacts/docker-compat/compat/gcc-division/report.html` for instructions, result bits and flags.
The diagnostic exits with code 1 for differences from Intel. EquiLane adjusts NaN signs and payloads
after division, so matching division instructions can still produce different final bits.

## Input counts and execution paths

`all` runs the 268 standard operations and five additional Intel and OpenPOWER operations.

| Path | Default input count | Main artifacts |
|---|---:|---|
| Call raw C wrappers directly | 268 operations × 3 inputs = 804 per target | `<role>/outputs.jsonl`, `compare-<role>.json` |
| Pass JSON inputs through the shared C ABI | 265 operations × 8 inputs + 3 setzero inputs = 2,123 per target | `native/<role>/`, `canonical/compare-<role>/` |
| AVX / AVX2 through the shared C ABI | 5 operations × 8 inputs = 40 each for Intel and OpenPOWER | `avx/native/`, `avx/canonical/compare-openpower/` |

Preflight checks CPU features and sets and clears each of the five exception flags individually.
Isolated workers read back FP control registers and clear the flags immediately before each operation.
It retains build evidence and traceability linking each case, symbol, input, and result.
On Docker hosts other than RISC-V, both VLEN 128 and VLEN 256 are checked.
`pipeline-summary.json` contains machine-readable counts and stage outcomes.

### Reading floating-point exceptions

The standard suite compares exception sets for **107 operations** involving FP arithmetic, comparisons or conversions.
The other 161 operations handle integers or move and manipulate bits. The default eight inputs per case include
**176 regression inputs** with fixed Intel results and flags. They exercise invalid operation, division by zero,
overflow, underflow and inexact, as well as combined flags and exact results under nearest-even rounding.
A manually shortened smoke run of one to six inputs per case covers only a subset. Regenerate older inputs and results.

For example, two positive infinities from `1.0 / 0.0` still differ if only one raises `divide-by-zero`.
In `canonical/compare-<role>/summary.json`, `fp_exceptions.flags_only_inputs` counts differences confined to flags.
The `missing` and `extra` counts use Intel as the reference for each flag. A failed Intel regression produces
`reference-error.json` and stops the comparison. Raw wrappers compare output bytes only.

ARM64 Docker hosts use explicit `qemu-x86_64` for the Intel shared C ABI by default.
Set `EQUILANE_INTEL_QEMU=0` to use Docker's default translation, which can affect NaN signs and exception flags.
The AVX / AVX2 suite checks Intel CPUID and XGETBV and splits 256-bit vectors into two 128-bit halves on OpenPOWER.
The default project automatically selects the local AVX pack for replay. To select it explicitly, use `--cases 10_official_suite/avx`.

### Large runs and replay

To search more thoroughly for porting errors, select the `adversarial` profile.

```sh
EQUILANE_PROFILE=adversarial ./docker/run.sh all artifacts/adversarial
```

The 268 standard operations run **135,427 inputs per target** by default, about 63.8 times the usual eight-input setting.
It generates 512 inputs for 264 operations. The three `setzero` operations have one unique input each. For `_mm_set1_epi8`, whose only input is an 8-bit value,
it checks all 256 possible inputs.
The inputs cover integer overflow boundaries, individual bits and lane order, ±0, subnormals,
NaN signs and payloads, conversion and rounding boundaries, every declared immediate value,
and unaligned memory with guard regions. All targets receive the same inputs, making port mismatches reproducible against Intel.

The input artifact's `adversarial-coverage.json` records its hash, the number of included scenarios in each category,
and missing boundary values. A 512-input run does not exhaust every possible combination.
Add a setting such as `EQUILANE_COUNT_PER_CASE=2048` to include more inputs.
Input coverage and the proportion of C execution results that match Intel are separate measurements.
Every mismatch is checked and retained in `differences.jsonl`.
Every mismatch also gets a replay bundle by default. Use `compare-results --failure-limit N` to cap the number of bundles.
The adversarial HTML view shows the first 128 details by default. Replay checks the used ISA definitions and their dependencies against the local registry.

`run-native` keeps a verified snapshot in temporary SQLite storage and processes at most 2,048 inputs at a time.
A failure that prevents completion produces `runner-attempt.json` in the output directory.
`validate-artifact --kind attempt --manifest <path> --input <vectors>` returns exit code 4 for a valid failure record.
Set `EQUILANE_CI_URL` to the CI run URL to generate a combined Intel and OpenPOWER `traceability.json` for the standard suite.
The GitHub Actions smoke workflow collects JUnit and failure artifacts.

To run the test stages as well:

```sh
./docker/run.sh verify
```

`verify` adds compatibility checks, CMake/CTest for each CPU, Python regressions, browser behavior checks, sanitizers, and cross builds.
The portable model has known NaN and rounding mismatches. These remain in the results,
so a completed pipeline can still report a nonconforming overall result.

## Use the development interface

```sh
docker compose up --build studio
```

Open [localhost:8765](http://localhost:8765) to generate inputs and view reports.
Studio's `check` command uses the shared Python model as a development fixture.
Use `docker/run.sh` to compare the four C implementations.

You can also install the project directly in Python 3.11 or later:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
equilane check --target all --showcase-report
```

![Excerpt from the Intel-to-ARM64 port-conformance report](assets/showcase-report-preview.svg)

## Investigate results and add cases

- [Docker settings and commands](docker/guide.en.json)
- [Development, case authoring, and native replay](documentation/development.en.json)
- [Native features and verification history](documentation/native-status.json)
- [Completion criteria and evidence for the full pipeline](documentation/native-contract.json)
- [Known mismatches in detail](MISMATCH_REPORT.en.json)

The legacy `ioitf` command, Python imports, and `ioitf.toml` are still supported.
Artifact identifiers beginning with `ioitf.*` and the C ABI are retained for compatibility.
The README serves as the package description; detailed specifications and verification records are stored as JSON.

Original concept: [daisukeokaoss](https://github.com/daisukeokaoss) ·
[Specification](https://github.com/daisukeokaoss/ToukaSpecification/blob/a4d888dfdca53d4335a6051bea9df8b9fda9bf35/README.md) · [Apache-2.0](LICENSE)

The specification submodule retains its original MIT license. See [NOTICE](NOTICE) for copyright notices.
