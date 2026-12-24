"""Pinned integer-based IEEE arithmetic for FP16/BF16 port implementations.

This is a portable implementation dependency, never an Intel execution oracle.
"""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess

ROOT = next((path.resolve() for path in (
    Path(os.environ.get('EQUILANE_PROJECT_ROOT', '.')), Path(__file__).resolve().parents[2],
    Path('/opt/equilane')) if (path/'vendor/softfloat/provenance.json').is_file()),
    Path(__file__).resolve().parents[2])
VENDOR = ROOT / 'vendor/softfloat'


def validate_softfloat(vendor=VENDOR):
    vendor = Path(vendor)
    manifest = json.loads((vendor / 'provenance.json').read_text())
    expected = {row['file']: row['sha256'] for row in manifest['files']}
    actual = {str(p.relative_to(vendor)) for p in vendor.rglob('*')
              if p.is_file() and p.name != 'provenance.json'}
    if actual != set(expected):
        raise ValueError('SoftFloat source inventory changed')
    for name, digest in expected.items():
        path = vendor / name
        if path.is_symlink() or not path.resolve().is_relative_to(vendor.resolve()):
            raise ValueError('SoftFloat source path escaped vendor root')
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError('SoftFloat source digest changed: ' + name)
    return manifest


# Both the packed adapters and scalar conversions share the same thread-local
# controls. A caller's flags and tininess policy must not leak between calls.
SOFTFLOAT_CONTEXT_SOURCE = r'''
#include <stdint.h>
#include "softfloat.h"

typedef struct {
    uint_fast8_t rounding, tininess, flags;
} equilane_float_context;

static equilane_float_context begin_float(uint_fast8_t rounding) {
    equilane_float_context saved = {
        softfloat_roundingMode, softfloat_detectTininess, softfloat_exceptionFlags
    };
    softfloat_roundingMode = rounding;
    softfloat_detectTininess = softfloat_tininess_afterRounding;
    softfloat_exceptionFlags = 0;
    return saved;
}

static uint32_t end_float(equilane_float_context saved) {
    uint_fast8_t raised = softfloat_exceptionFlags;
    softfloat_roundingMode = saved.rounding;
    softfloat_detectTininess = saved.tininess;
    softfloat_exceptionFlags = saved.flags;
    return ((raised & softfloat_flag_invalid)   ?  1u : 0u) |
           ((raised & softfloat_flag_infinite)  ?  2u : 0u) |
           ((raised & softfloat_flag_overflow)  ?  4u : 0u) |
           ((raised & softfloat_flag_underflow) ?  8u : 0u) |
           ((raised & softfloat_flag_inexact)   ? 16u : 0u);
}
'''


_WRAPPER = SOFTFLOAT_CONTEXT_SOURCE + r'''
/* Encoded integers cross this ABI; native C float argument conversions do not. */
int equilane_half(uint32_t operation, uint16_t a, uint16_t b, uint16_t c,
                  uint32_t rounding, uint16_t *output, uint32_t *flags) {
    if (!output || !flags || operation > 5 || rounding > 3) return 1;
    static const uint_fast8_t modes[]={softfloat_round_near_even,softfloat_round_minMag,
                                      softfloat_round_max,softfloat_round_min};
    equilane_float_context saved = begin_float(modes[rounding]);
    float16_t x={a},y={b},z={c},result;
    switch(operation) {
        case 0: result=f16_add(x,y); break;
        case 1: result=f16_sub(x,y); break;
        case 2: result=f16_mul(x,y); break;
        case 3: result=f16_div(x,y); break;
        case 4: result=f16_sqrt(x); break;
        default: result=f16_mulAdd(x,y,z); break;
    }
    *output=result.v;
    *flags=end_float(saved);
    return 0;
}
uint32_t equilane_half_to_single(uint16_t a) {
    equilane_float_context saved = begin_float(softfloat_round_near_even);
    uint32_t result = f16_to_f32((float16_t){a}).v;
    end_float(saved);
    return result;
}
uint16_t equilane_single_to_half(uint32_t a) {
    equilane_float_context saved = begin_float(softfloat_round_near_even);
    uint16_t result = f32_to_f16((float32_t){a}).v;
    end_float(saved);
    return result;
}
/* Storage-format expansion preserves every payload bit and performs no arithmetic. */
uint32_t equilane_bfloat_to_single(uint16_t a) {return (uint32_t)a << 16;}
'''


# Limit the pinned Makefile to the dependencies used by half-abi.c and the
# portable AMX adapter. In particular, avoid building FP80/128 under emulation.
_OBJECTS = {
    "PRIMITIVES": ("s_approxRecipSqrt_1Ks",),
    "SPECIALIZE": (
        "softfloat_raiseFlags",
        "s_f16UIToCommonNaN", "s_commonNaNToF16UI", "s_propagateNaNF16UI",
        "s_f32UIToCommonNaN", "s_commonNaNToF32UI", "s_propagateNaNF32UI",
    ),
    "OTHERS": (
        "softfloat_state", "f16_to_f32", "f32_to_f16",
        "f16_add", "f16_sub", "f16_mul", "f16_div", "f16_sqrt", "f16_mulAdd",
        "f32_add", "f32_mulAdd", "s_normRoundPackToF32",
        "s_normSubnormalF16Sig", "s_roundPackToF16", "s_addMagsF16", "s_subMagsF16", "s_mulAddF16",
        "s_normSubnormalF32Sig", "s_roundPackToF32", "s_addMagsF32", "s_subMagsF32", "s_mulAddF32",
    ),
}


def build_softfloat(output, *, compiler='clang', jobs=2, vendor=VENDOR):
    """Build an auditable portable shared library with the x86 NaN policy."""
    vendor = Path(vendor).resolve()
    manifest = validate_softfloat(vendor)
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    library = output / 'libequilane-softfloat.so'
    if library.exists():
        raise ValueError('SoftFloat output already exists; select a fresh directory')
    if type(jobs) is not int or jobs < 1:
        raise ValueError('SoftFloat jobs must be positive')
    shutil.copy2(vendor / 'build/Linux-x86_64-GCC/platform.h', output / 'platform.h')
    compile_flags = ['-fPIC','-O2','-std=c11','-DSOFTFLOAT_FAST_INT64','-DSOFTFLOAT_ROUND_ODD',
                     '-DINLINE_LEVEL=5','-DSOFTFLOAT_FAST_DIV32TO16','-DSOFTFLOAT_FAST_DIV64TO32',
                     '-DTHREAD_LOCAL=_Thread_local','-I'+str(output),
                     '-I'+str(vendor/'source/8086-SSE'),'-I'+str(vendor/'source/include')]
    commands = [[
        'make', '-f', str(vendor/'build/Linux-x86_64-GCC/Makefile'), '-j', str(jobs),
        'SOURCE_DIR='+str(vendor/'source'),
        'COMPILE_C='+shlex.join([compiler, '-c', *compile_flags])+' -o $@',
        *(f"OBJS_{group}=" + " ".join(f"{name}.o" for name in objects)
          for group, objects in _OBJECTS.items()),
    ]]
    wrapper = output / 'half-abi.c'
    wrapper.write_text(_WRAPPER)
    commands.append([compiler,*compile_flags,'-shared',str(wrapper),str(output/'softfloat.a'),'-o',str(library)])
    with (output/'build.log').open('w') as log:
        for command in commands:
            log.write(json.dumps(command)+'\n'); log.flush()
            result = subprocess.run(command,cwd=output,stdout=log,stderr=subprocess.STDOUT,timeout=300)
            if result.returncode:
                raise RuntimeError('SoftFloat build failed; see '+str(output/'build.log'))
    evidence={'schema_version':1,'artifact_type':'equilane.softfloat-build',
              'implementation':'portable-integer-IEEE','not_intel_execution_evidence':True,
              'source_commit':manifest['commit'],'commands':commands,
              'source_manifest_sha256':hashlib.sha256((vendor/'provenance.json').read_bytes()).hexdigest(),
              'wrapper_sha256':hashlib.sha256(wrapper.read_bytes()).hexdigest(),
              'library_sha256':hashlib.sha256(library.read_bytes()).hexdigest()}
    (output/'build-evidence.json').write_text(json.dumps(evidence,indent=2)+'\n')
    return library
