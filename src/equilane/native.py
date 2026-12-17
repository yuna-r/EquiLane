"""Linux native ABI runner, isolated calls, and authenticated build evidence.

No portable model supplies an observed value. The worker calls the compiled
case symbol and the existing artifact validator checks the completion marker.
"""
from __future__ import annotations

from collections import deque
from collections.abc import Sequence
import ctypes as ct
from dataclasses import dataclass
from itertools import islice
import json
import math
import multiprocessing as mp
from multiprocessing.connection import wait
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from typing import Callable

from ._snapshot import IndexedRecords
from .artifacts import (
    InputArtifact, ResultArtifact, _resolve_registries, _revalidate_input_snapshot, validate_input_artifact,
)
from .canonical import (
    atomic_write, dump_bytes, loads, remove_completion_marker, sha256_bytes, sha256_file, utf16_sort_key,
    write_jsonl,
)
from .cases import CaseRegistry
from .errors import RunnerError, UnsupportedError, ValidationError
from .isa import ISARegistry
from .records import FP_EXCEPTION_ORDER, validate_result_record
from .targets import FP_CONTROL_KEYS, TARGETS


class InputBytes(ct.Structure):
    _fields_ = [("data", ct.c_void_p), ("size", ct.c_uint64)]


class ABIInput(ct.Structure):
    _fields_ = [("abi_version", ct.c_uint32), ("struct_size", ct.c_uint32),
                ("encoded_arguments", InputBytes), ("rounding_mode", ct.c_uint32), ("fp_mode", ct.c_uint32)]


class ABIOutput(ct.Structure):
    _fields_ = [("abi_version", ct.c_uint32), ("struct_size", ct.c_uint32),
                ("encoded_return_value", ct.c_void_p), ("return_capacity", ct.c_uint64), ("return_size", ct.c_uint64),
                ("encoded_memory_effects", ct.c_void_p), ("effects_capacity", ct.c_uint64), ("effects_size", ct.c_uint64),
                ("normalized_fp_exceptions", ct.c_uint32), ("status", ct.c_uint32)]


ROUNDINGS = {"nearest_even": 0, "toward_zero": 1, "toward_positive": 2, "toward_negative": 3}


@dataclass(frozen=True)
class NativeRunResult:
    output_directory: Path
    manifest_path: Path
    results_path: Path
    record_count: int
    sha256: str
    manifest: dict
    records: Sequence[dict]

    def as_validated_artifact(self) -> ResultArtifact:
        by_id = self.records.by_id if isinstance(self.records, IndexedRecords) else {
            str(r["input_id"]): r for r in self.records
        }
        return ResultArtifact(self.manifest_path, self.results_path, self.manifest,
                              by_id, self.records,
                              str(self.manifest["runner"]["role"]), False, self.record_count, self.sha256, True)


def _run(command, log: Path, *, timeout=300):
    try:
        result = subprocess.run([str(item) for item in command], capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RunnerError(f"native command could not complete: {command[0]}: {exc}") from exc
    with log.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps([str(item) for item in command])+"\n"+result.stdout+result.stderr)
    if result.returncode:
        raise RunnerError(f"native command failed ({result.returncode}): {command[0]}\n{result.stderr[-4000:]}")
    return result.stdout


def _root(cases):
    candidates = [Path(os.environ.get("EQUILANE_PROJECT_ROOT", Path.cwd()))]
    candidates += [case.source_path.parents[2] for case in cases
                   if case.source_path is not None and len(case.source_path.parents) > 2]
    for candidate in candidates:
        if (candidate/"include/framework/case_abi.h").is_file() and (candidate/"adapters/common/native_preflight.c").is_file():
            return candidate.resolve()
    raise RunnerError("native build requires the trusted EquiLane source checkout")


def _commit(root):
    value = os.environ.get("EQUILANE_GIT_COMMIT", "")
    if not value:
        result = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True)
        value = result.stdout.strip()
    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", value):
        raise RunnerError("native build needs a real source commit (EQUILANE_GIT_COMMIT in Docker)")
    return value


def _contract_digest(case, role):
    # Other architectures' optional bindings do not change this role's ABI.
    payload={key:value for key,value in case.data.items() if key not in TARGETS or key==role}
    return sha256_bytes(dump_bytes(payload,newline=True))


def build_native(cases: CaseRegistry, role: str, output: Path, *, compiler="clang", compat=False):
    from .native_codegen import generate_native_suite, native_compile_flags
    root = _root(cases)
    output.mkdir(parents=True, exist_ok=True)
    log = output/"build.log"
    log.write_text("")
    generated = generate_native_suite(cases, role, output, project_root=root, compat=compat)
    version = _run([compiler,"--version"],log).splitlines()[0]
    if "clang" not in version.lower():
        raise UnsupportedError("the native runner requires Clang with strict floating-point support")
    triple = _run([compiler,"-dumpmachine"],log).strip()
    common_options = ["-fPIC", *native_compile_flags(role),
               "-I"+str(root), "-I"+str(root/"include"), "-I"+str(root/"adapters/common")]
    compat_dir = root / "include/equilane/compat"
    compiler_info = {"name":"clang","target_triple":triple,"version":version}
    sources = [("adapter.compat" if compat else "adapter.encoded", "adapter", generated),
               ("support.runtime","support",root/"adapters/common/native_suite_runtime.c"),
               ("support.preflight","support",root/"adapters/common/native_preflight.c")]
    sources += [("sut."+block,"sut",root/"10_official_suite"/role/(block+".c"))
                for block in ("f32x4","f64x2","i8x16","i16x8","i32x4","i64x2")]
    units, objects, source_files = [], [], {}
    for unit_id, kind, source in sources:
        # Never shadow the compiler headers for the backend or the Intel reference.
        options = common_options
        if unit_id == "adapter.compat" and role != "intel":
            options = [*common_options, "-I"+str(compat_dir)]
        destination = output/(unit_id+".o")
        blob = _run([compiler,*options,"-E","-P",source],log)
        macros_text = _run([compiler,*options,"-dM","-E",source],log)
        macros = {}
        for line in macros_text.splitlines():
            match = re.fullmatch(r"#define ([A-Za-z_][A-Za-z0-9_]*)(?: (.*))?",line)
            if match: macros[match[1]]=match[2] or ""
        _run([compiler,*options,"-c",source,"-o",destination],log)
        units.append({"id":unit_id,"kind":kind,"assertions_enabled":"NDEBUG" not in macros,
                      "compile_options":options,"compiler":compiler_info,"feature_macros":macros,
                      "source_blob_sha256":sha256_bytes(blob.encode()),
                      "object_sha256":sha256_bytes(destination.read_bytes())})
        source_files[str(source)]=sha256_bytes(source.read_bytes())
        objects.append(destination)
    headers=list((root/"include").rglob("*.h"))+list((root/"adapters/common").glob("*.h"))
    headers+=list((root/"10_official_suite"/role).glob("*.h"))+[root/"10_official_suite/shortcuts.h",
                                                                root/"src/equilane/native_codegen.py"]
    for path in headers:
        if compat_dir in path.parents and (not compat or role == "intel"):
            continue
        source_files[str(path)]=sha256_bytes(path.read_bytes())
    library = output/("libequilane_"+role+".so")
    link_options=["-shared","-Wl,-z,defs","-lm"]
    _run([compiler,*objects,*link_options,"-o",library],log)
    symbols={case.id:str(case.data[role]["symbol"]) for case in cases if role in case.target_roles}
    exported = _run(["nm","-D","--defined-only",library],log)
    available_symbols={line.split()[-1] for line in exported.splitlines() if line.split()}
    if set(symbols.values())-available_symbols:
        raise RunnerError("compiled library is missing registered ABI symbols")
    evidence={"schema_version":1,"artifact_type":"equilane.native-build","role":role,
              "library":str(library.resolve()),"binary_sha256":sha256_bytes(library.read_bytes()),
              "git_commit":_commit(root),"build_units":sorted(units,key=lambda u:u["id"]),
              "link_options":link_options,"symbols":symbols,"source_files":source_files,
              "case_contract_sha256":{case.id:_contract_digest(case,role) for case in cases if role in case.target_roles},
              "case_operations":{case.id:case.source_path.stem for case in cases if role in case.target_roles},
              "source_root":str(root),"symbol_audit":{"registered":len(symbols),"missing":[]}}
    if compat:
        evidence["compat"] = {"caller_sha256": source_files[str(generated)],
                              "header_mode": "compiler" if role == "intel" else "compat"}
    atomic_write(output/"build-evidence.json",dump_bytes(evidence,newline=True))
    return library,evidence


def _load_build(library, cases, role, *, compat=False):
    library=Path(library).resolve()
    try: evidence=json.loads((library.parent/"build-evidence.json").read_bytes())
    except (OSError,ValueError) as exc: raise ValidationError("native library has invalid build evidence") from exc
    if (not isinstance(evidence,dict) or evidence.get("artifact_type")!="equilane.native-build"
        or evidence.get("role")!=role or evidence.get("binary_sha256")!=sha256_bytes(library.read_bytes())):
        raise ValidationError("native library build evidence is missing or does not authenticate this library")
    if compat != any(unit["id"] == "adapter.compat" for unit in evidence.get("build_units", [])):
        raise ValidationError("native library does not match the requested intrinsic call path")
    symbols=evidence.get("symbols",{})
    for case in cases:
        if role in case.target_roles and symbols.get(case.id)!=case.data[role]["symbol"]:
            raise ValidationError("native library does not cover the authenticated case contract")
        if role in case.target_roles and (evidence.get("case_contract_sha256",{}).get(case.id)!=_contract_digest(case,role)
            or evidence.get("case_operations",{}).get(case.id)!=(case.source_path.stem if case.source_path else None)):
            raise ValidationError("native library case contract differs; rebuild before using it")
    if not isinstance(evidence.get("source_files"),dict) or not evidence["source_files"]:
        raise ValidationError("native library is missing source evidence")
    for path,digest in evidence["source_files"].items():
        if sha256_bytes(Path(path).read_bytes())!=digest:
            raise ValidationError("native library source snapshot differs; rebuild before using it")
    return library,evidence


def _probe_process(library):
    lib=ct.CDLL(str(library),mode=os.RTLD_LOCAL)
    function=lib.equilane_preflight
    function.argtypes=[ct.c_void_p,ct.c_size_t]; function.restype=ct.c_int
    buffer=ct.create_string_buffer(8192)
    code=function(buffer,len(buffer))
    if code == 2:
        raise SystemExit(2)  # CPU lacks required baseline ISA.
    if code: raise RunnerError(f"native CPU/FP behavioral preflight failed: {code}")
    observation=json.loads(buffer.value)
    libraries=[]
    for line in Path("/proc/self/maps").read_text().splitlines():
        fields=line.split()
        if len(fields)<6 or not fields[-1].startswith("/"): continue
        path=Path(fields[-1]).resolve()
        if (".so" in path.name or "ld-linux" in path.name) and path.is_file():
            libraries.append(str(path))
    observation["loaded_libraries"]=[{"path":path,"sha256":sha256_bytes(Path(path).read_bytes())}
                                      for path in sorted(set(libraries),key=utf16_sort_key)]
    print(json.dumps(observation))


def _preflight(library, output, timeout):
    command = [sys.executable, "-m", "equilane.native", "--probe", str(library)]
    # Forked workers inherit qemu-user from the Docker launcher. An exec of
    # Python would go through binfmt again and could select another emulator.
    if os.environ.get("EQUILANE_QEMU_X86_64") == "1":
        command.insert(0, "/usr/local/bin/qemu-x86_64")
    try:
        result=subprocess.run(command, capture_output=True,text=True,timeout=max(30,timeout))
    except (OSError,subprocess.TimeoutExpired) as exc:
        raise RunnerError(f"native preflight worker failed: {exc}") from exc
    atomic_write(output/"preflight.log",(json.dumps(command)+"\n"+result.stdout+result.stderr).encode())
    if result.returncode:
        error = UnsupportedError if result.returncode == 2 else RunnerError
        raise error(f"CPU/FP preflight did not pass ({result.returncode}): {result.stderr[-1500:]}")
    try: observation=json.loads(result.stdout)
    except ValueError as exc: raise RunnerError("native preflight emitted invalid JSON") from exc
    if not isinstance(observation,dict): raise RunnerError("native preflight emitted a non-object result")
    if observation.get("status")!="passed": raise RunnerError("incomplete CPU/FP preflight")
    required={"status","available_isa","boolean_controls","detector","fp_exception_flags","rounding_modes","loaded_libraries"}
    if set(observation)!=required: raise RunnerError("native preflight is missing measured observations")
    if not isinstance(observation["detector"],str) or not observation["detector"]:
        raise RunnerError("native preflight is missing its CPU detector identity")
    controls=observation["boolean_controls"]
    if not isinstance(controls,dict) or not controls or any(type(value)is not bool for value in controls.values()):
        raise RunnerError("native preflight has invalid FP control readbacks")
    for key in ("available_isa","rounding_modes","fp_exception_flags"):
        values=observation[key]
        if not isinstance(values,list) or not values or any(not isinstance(v,str) or not v for v in values) or len(set(values))!=len(values):
            raise RunnerError("native preflight has invalid "+key)
    if observation["fp_exception_flags"]!=FP_EXCEPTION_ORDER or observation["rounding_modes"]!=sorted(ROUNDINGS):
        raise RunnerError("native preflight did not measure every rounding mode and FP exception")
    libraries=observation["loaded_libraries"]
    if not isinstance(libraries,list) or not libraries: raise RunnerError("native preflight is missing loaded library evidence")
    for item in libraries:
        if (not isinstance(item,dict) or set(item)!={"path","sha256"} or not isinstance(item["path"],str)
            or not item["path"].startswith("/") or not isinstance(item["sha256"],str)
            or not re.fullmatch(r"[0-9a-f]{64}",item["sha256"])):
            raise RunnerError("native preflight has invalid loaded library evidence")
    atomic_write(output/"preflight-observations.json",dump_bytes(observation,newline=True))
    return observation


def _error(record,role,status,code):
    stages={"infrastructure_error":"runner","runtime_error":"execution","signal":"signal",
            "unsupported":"capability","invalid_input":"input_validation"}
    return {"schema_version":1,"case_id":record["case_id"],"input_id":record["input_id"],
            "runner":role,"duration_ns":0,"status":status,"error":{"code":code,"stage":stages[status]}}


def _call(function, case, record, role):
    payload={key:record.get(key,{}) for key in ("buffers","immediates","operands")}
    raw=dump_bytes(payload)
    encoded=ct.create_string_buffer(raw)
    argument=ABIInput(1,ct.sizeof(ABIInput),InputBytes(ct.cast(encoded,ct.c_void_p),len(raw)),
                      ROUNDINGS[record["environment"]["rounding"]],0)
    effects_size=max(8192,sum(len(v["bytes"]) for v in record.get("buffers",{}).values())+8192)
    returned=ct.create_string_buffer(8192); effects=ct.create_string_buffer(effects_size)
    output=ABIOutput(1,ct.sizeof(ABIOutput),ct.cast(returned,ct.c_void_p),len(returned),0,
                     ct.cast(effects,ct.c_void_p),len(effects),0,0,3)
    start=time.perf_counter_ns()
    call_status=function(ct.byref(argument),ct.byref(output))
    elapsed=time.perf_counter_ns()-start
    if call_status not in (0, 1, 2, 3):
        raise RunnerError(f"unknown ABI call code: {call_status}")
    if output.normalized_fp_exceptions and (
        call_status or output.status or not case.environment["observe_fp_exceptions"]
    ):
        raise RunnerError("unexpected ABI FP exception flags")
    if call_status:
        result=_error(record,role,"infrastructure_error","abi_call_"+str(call_status))
    elif output.status:
        if output.status not in (1, 2, 3) or output.return_size or output.effects_size:
            raise RunnerError("invalid ABI error status or output sizes")
        status={1:"unsupported",2:"invalid_input",3:"runtime_error"}[output.status]
        result=_error(record,role,status,"abi_output_"+str(output.status))
    else:
        if output.return_size>len(returned) or output.effects_size>len(effects):
            raise RunnerError("ABI output size exceeds negotiated capacity")
        observed={}
        if case.signature["return"]["type"]!="void":
            observed["return"]=loads(returned.raw[:output.return_size])
        if any(a["type"]=="pointer" for a in case.signature["arguments"]):
            observed["buffers"]=loads(effects.raw[:output.effects_size])
        if case.environment["observe_fp_exceptions"]:
            if output.normalized_fp_exceptions & ~31: raise RunnerError("unknown ABI FP exception bit")
            observed["fp_exceptions"]=[name for i,name in enumerate(FP_EXCEPTION_ORDER)
                                       if output.normalized_fp_exceptions&(1<<i)]
        result={"schema_version":1,"case_id":record["case_id"],"input_id":record["input_id"],
                "runner":role,"duration_ns":elapsed,"status":"ok","observed":observed}
    result["duration_ns"]=elapsed
    validate_result_record(result,case,role=role,input_record=record)
    return result


def _batch(library,case,records,role,connection):
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_CORE,(0,0))
        lib=ct.CDLL(str(library),mode=os.RTLD_LOCAL)
        setup=lib.equilane_ieee_setup; setup.restype=ct.c_int
        if not setup(): raise RunnerError("worker could not enter IEEE FP mode")
        function=getattr(lib,str(case.data[role]["symbol"]))
        function.argtypes=[ct.POINTER(ABIInput),ct.POINTER(ABIOutput)]; function.restype=ct.c_int
        for record in records:
            connection.send(("started",record["input_id"]))
            result=_call(function,case,record,role)
            connection.send(("result",result))
    except Exception as exc:
        connection.send(("worker_error",str(exc)))
    finally: connection.close()


def _execute(library, cases, records, role, timeout, jobs, progress, unavailable=()):
    """Execute one bounded window, grouping by symbol for worker isolation."""
    groups={}
    for record in records: groups.setdefault(str(record["case_id"]),[]).append(record)
    pending=deque((cases.get(case_id),batch) for case_id,batch in groups.items())
    context=mp.get_context("fork")
    active={}; results={}
    def store(record):
        results[str(record["input_id"])]=record
        if progress: progress(len(results))
    try:
        while pending or active:
            while pending and len(active)<jobs:
                case,batch=pending.popleft()
                if role not in case.target_roles or case.id in unavailable:
                    code = "required_isa_unavailable" if case.id in unavailable else "target_binding_unavailable"
                    for record in batch: store(_error(record,role,"unsupported",code))
                    continue
                parent,child=context.Pipe(duplex=False)
                process=context.Process(target=_batch,args=(library,case,batch,role,child))
                process.start(); child.close()
                active[parent]={"process":process,"case":case,"batch":batch,"current":None,
                                "started":time.monotonic(),"done":set(),
                                "by_id":{r["input_id"]: r for r in batch}}
            ready=wait(list(active),timeout=0.05) if active else []
            for connection in ready:
                state=active[connection]
                try: kind,value=connection.recv()
                except EOFError: kind,value="eof",None
                if kind=="started":
                    if value not in state["by_id"] or value in state["done"] or state["current"] is not None:
                        raise RunnerError("worker input identity changed")
                    state["current"]=value; state["started"]=time.monotonic()
                elif kind=="result":
                    input_id=str(value["input_id"])
                    expected=state["by_id"].get(input_id)
                    if expected is None or input_id != state["current"]:
                        raise RunnerError("worker input identity changed")
                    validate_result_record(value,state["case"],role=role,input_record=expected)
                    state["done"].add(input_id); state["current"]=None; store(value)
                    state["started"] = time.monotonic()
                elif kind=="eof": state["closed"]=True
                elif kind=="worker_error": raise RunnerError(f"native worker failed: {value}")
                else: raise RunnerError("invalid native worker response")
            for connection,state in list(active.items()):
                process=state["process"]
                timed_out=time.monotonic()-state["started"]>timeout
                if not timed_out and not state.get("closed") and process.is_alive(): continue
                # Drain queued notifications before deciding an idle worker
                # has failed. A pending "started" identifies the next call.
                if (not timed_out or state["current"] is None) and not state.get("closed") and connection.poll():
                    continue
                if timed_out and process.is_alive(): process.kill()
                process.join(timeout=1)
                if process.is_alive(): process.kill(); process.join()
                remaining=[r for r in state["batch"] if r["input_id"] not in state["done"]]
                if remaining:
                    if state["current"] is None:
                        reason = "timed out" if timed_out else "exited"
                        raise RunnerError(f"native worker {reason} with no active input")
                    current = state["by_id"][state["current"]]
                    if timed_out: status,code="runtime_error","execution_timeout"
                    elif process.exitcode is not None and process.exitcode<0:
                        status,code="signal","signal_"+str(-process.exitcode)
                    else: status,code="infrastructure_error","worker_exit"
                    store(_error(current,role,status,code))
                    rest=[r for r in remaining if r is not current]
                    if rest: pending.appendleft((state["case"],rest))
                connection.close(); del active[connection]
    finally:
        for connection,state in active.items():
            if state["process"].is_alive(): state["process"].kill()
            state["process"].join(); connection.close()
    return [results[str(record["input_id"])] for record in records]


def _probe_report(architecture: str, status: str) -> dict:
    # Expectations are fixed by the implementation, never copied from a
    # failing probe. A crashed probe still has a verifiable suite identity.
    probe_id = "native-controls.v2"
    suite = [{
        "id": probe_id, "version": 2, "implementation_id": "equilane.native.behavioral.v2",
        "architecture": architecture, "expected": {
            "boolean_controls": {key: False for key in FP_CONTROL_KEYS[architecture]},
            "rounding_modes": sorted(ROUNDINGS), "fp_exception_flags": FP_EXCEPTION_ORDER,
        },
    }]
    return {"probe_suite": suite, "probe_suite_sha256": sha256_bytes(dump_bytes(suite, newline=True)),
            "probes": [{"id": probe_id, "status": status}], "status": status}


@dataclass
class _Invocation:
    runner: dict
    stage: str = "input_validation"
    inputs: InputArtifact | None = None
    build_complete: bool = False

    def failure(self, source, error) -> dict:
        code = {
            "input_validation": "input_validation_failed",
            "preflight": "preflight_probe_failed",
            "execution": "execution_failed",
            "finalization": "finalization_failed",
        }[self.stage]
        if self.stage == "preflight" and not self.build_complete:
            code = "native_build_failed"
        if isinstance(error, UnsupportedError):
            code = "platform_unsupported"
        elif isinstance(error, KeyboardInterrupt):
            code = "interrupted"
        attempt = {
            "artifact_type": "ioitf.runner-attempt", "complete": True, "schema_version": 1,
            "outcome": "infrastructure_error", "failure_stage": self.stage,
            "diagnostic": {"code": code}, "runner": self.runner,
        }
        if self.stage == "input_validation":
            if isinstance(source, InputArtifact):
                candidate = source.vectors_path
            else:
                path = Path(source)
                candidate = (path if path.is_dir() else path.parent) / "test-vectors.jsonl"
            try:
                attempt["candidate_input_sha256"] = sha256_file(candidate)
            except ValidationError:
                pass  # No readable candidate bytes, so no digest can be asserted.
            return attempt
        assert self.inputs is not None
        failed = self.stage == "preflight"
        report = _probe_report(TARGETS[self.runner["role"]].architecture, "failed" if failed else "passed")
        attempt.update({
            "input_sha256": self.inputs.sha256,
            "case_definitions_sha256": self.inputs.case_definitions_sha256,
            "used_isa_contract_sha256": self.inputs.used_isa_contract.sha256,
            "preflight": report,
        })
        if failed:
            attempt["failure_probe_id"] = report["probes"][0]["id"]
        return attempt


def _stream_results(library, cases, records, role, timeout, jobs, progress, unavailable, invocation):
    """Bound worker queues and reordering independently of input size."""
    iterator = iter(records)
    completed = 0
    window = min(2048, 256 * jobs)
    while True:
        invocation.stage = "execution"
        batch = list(islice(iterator, window))
        if not batch:
            invocation.stage = "finalization"
            return
        update = (lambda n: progress(completed + n)) if progress else None
        results = _execute(library, cases, batch, role, timeout, jobs, update, unavailable)
        if len(results) != len(batch):
            raise RunnerError("native worker lost input results")
        completed += len(results)
        # write_jsonl serializes each yielded record in this phase.
        invocation.stage = "finalization"
        yield from results


def _clear_run(output, role):
    for filename in (TARGETS[role].manifest_file, "native-traceability.json", "runner-attempt.json",
                     TARGETS[role].results_file):
        remove_completion_marker(output / filename)


def run_native(*, input_artifact: str | Path | InputArtifact, cases: str | Path | CaseRegistry,
               isa_registry: str | Path | ISARegistry, role: str, output: Path,
               library=None, compiler="clang", timeout=5.0, jobs=1, compat=False,
               progress: Callable[[int], None] | None = None) -> NativeRunResult:
    """Stream a validated snapshot and publish a result or a failed attempt."""
    if role not in TARGETS:
        raise ValidationError("unknown native target role")
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    _clear_run(output, role)
    invocation = _Invocation({"abi_version": 1, "role": role, "build_id": "equilane-native:" + role})
    try:
        if type(jobs) is not int or jobs < 1:
            raise ValidationError("native jobs must be a positive integer")
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0:
            raise ValidationError("native timeout must be a finite positive number")
        cases, isa_registry = _resolve_registries(cases, isa_registry)
        if isinstance(input_artifact, InputArtifact):
            inputs = _revalidate_input_snapshot(input_artifact, cases, isa_registry, stream=True)
        else:
            inputs = validate_input_artifact(input_artifact, cases, isa_registry, stream=True)
        invocation.inputs = inputs
        invocation.stage = "preflight"
        architecture = {"arm64": "aarch64", "amd64": "x86_64", "powerpc64le": "ppc64le"}.get(
            platform.machine(), platform.machine()
        )
        if (platform.system() != "Linux" or architecture != TARGETS[role].architecture
                or sys.byteorder != "little" or ct.sizeof(ct.c_long) != 8):
            raise UnsupportedError(
                f"native {role} requires Linux/{TARGETS[role].architecture} LP64 little-endian; use its Docker platform"
            )
        if library is None:
            library, evidence = build_native(cases, role, output / "build", compiler=compiler, compat=compat)
        else:
            library, evidence = _load_build(library, cases, role, compat=compat)
        invocation.runner["build_id"] += ":" + evidence["binary_sha256"]
        invocation.build_complete = True
        observation = _preflight(library, output, timeout)
        controls = observation["boolean_controls"]
        if set(controls) != set(FP_CONTROL_KEYS[architecture]) or any(v is not False for v in controls.values()):
            raise RunnerError("native hardware FP controls do not match IEEE mode")
        available = observation["available_isa"]
        unavailable = {
            case.id for case in cases if role in case.target_roles
            and not set(isa_registry.closure(case.required_isa(role), architecture=architecture)).issubset(available)
        }
        roundings = sorted({r["environment"]["rounding"] for r in inputs.records}, key=utf16_sort_key)
        if not set(roundings).issubset(observation["rounding_modes"]):
            raise RunnerError("native rounding modes unavailable")
        invocation.stage = "finalization"
        with TemporaryDirectory(dir=output, prefix=".native-") as temporary:
            staging = Path(temporary)
            results = _stream_results(library, cases, inputs.records, role, float(timeout), min(jobs, len(cases)),
                                      progress, unavailable, invocation)
            count, length, digest = write_jsonl(staging / TARGETS[role].results_file, results)
            return _publish(output, staging, invocation, cases, isa_registry, evidence,
                            observation, roundings, timeout, count, length, digest)
    except (Exception, KeyboardInterrupt) as error:
        _clear_run(output, role)
        atomic_write(output / "runner-attempt.json", dump_bytes(invocation.failure(input_artifact, error), newline=True))
        raise


def _publish(output, staging, invocation, cases, isa_registry, evidence, observation, roundings,
             timeout, count, length, digest):
    from .native_traceability import _validated_trace, input_id_summaries

    role = invocation.runner["role"]
    architecture = TARGETS[role].architecture
    input_artifact = invocation.inputs
    ids = input_artifact.case_ids
    available = observation["available_isa"]
    controls = observation["boolean_controls"]
    manifest_path = output / TARGETS[role].manifest_file
    results_path = output / TARGETS[role].results_file
    evidence_bytes = dump_bytes(evidence, newline=True)
    atomic_write(staging / "native-build-evidence.json", evidence_bytes)
    observations = (output / "preflight-observations.json").read_bytes()
    atomic_write(staging / "preflight-observations.json", observations)
    summaries = input_id_summaries(input_artifact.records)
    unit_ids=sorted([u["id"] for u in evidence["build_units"]],key=utf16_sort_key)
    environment={"architecture":architecture,"os":"linux","endianness":"little",
                 "cpu_model":os.environ.get("QEMU_CPU") or platform.processor() or architecture,
                 "kernel":platform.release(),"git_commit":evidence["git_commit"],
                 "assertions_enabled":True,"available_isa":available,"fp_rounding_modes":roundings,
                 "fp_controls":controls,"build_units":evidence["build_units"],
                 "case_build_units":{i:unit_ids for i in sorted(ids,key=utf16_sort_key)},
                 "link":{"binary_sha256":evidence["binary_sha256"],"link_options":evidence["link_options"],
                         "loaded_libraries":observation["loaded_libraries"]}}
    if role=="openpower": environment["vector_semantics"]={"altivec_src_compat":"gcc","element_reg_order":"little"}
    manifest={"schema_version":1,"artifact_type":"ioitf.runner-results","complete":True,
              "case_definitions_sha256":input_artifact.case_definitions_sha256,"input_sha256":input_artifact.sha256,
              "isa_registry_sha256":isa_registry.sha256,"used_isa_contract_sha256":input_artifact.used_isa_contract.sha256,
              "runner":invocation.runner,
              "environment":environment,"preflight":_probe_report(architecture, "passed"),
              "results":{"file":results_path.name,"record_count":count,"byte_length":length,"sha256":digest}}
    atomic_write(staging / manifest_path.name, dump_bytes(manifest, newline=True))
    trace={"schema_version":1,"artifact_type":"equilane.native-traceability","complete":True,
           "input_sha256":input_artifact.sha256,"result_sha256":digest,"library_sha256":evidence["binary_sha256"],
           "source_commit":evidence["git_commit"],"symbol_audit":evidence["symbol_audit"],
           "build_evidence":{"file":"native-build-evidence.json","sha256":sha256_bytes(evidence_bytes)},
           "preflight_observations":{"file":"preflight-observations.json",
                "sha256":sha256_bytes(observations)},
           "execution":{"mode":os.environ.get("EQUILANE_EXECUTION_MODE","native-local"),
                        "docker_image_id":os.environ.get("EQUILANE_IMAGE_ID"),
                        "host_architecture":os.environ.get("EQUILANE_HOST_ARCH"),"qemu_cpu":os.environ.get("QEMU_CPU"),
                        "process_isolation":"case-worker-restarted-after-signal-or-timeout","timeout_ms":int(timeout*1000)},
           "cases":{i:{"symbol":evidence["symbols"].get(i),"build_units":unit_ids,
                       "contract_sha256":_contract_digest(cases.get(i),role),
                       "operation":cases.get(i).source_path.stem if cases.get(i).source_path else None,
                       **summaries[i]} for i in sorted(ids)}}
    atomic_write(staging / "native-traceability.json", dump_bytes(trace, newline=True))
    # Verify the entire unpublished snapshot first, with the completion
    # marker moved into place last. A failed run cannot expose partial rows.
    _, _, validated = _validated_trace(
        staging, input_artifact=input_artifact, cases=cases, isa_registry=isa_registry, role=role,
    )
    for filename in ("native-build-evidence.json", "preflight-observations.json", results_path.name,
                     "native-traceability.json", manifest_path.name):
        os.replace(staging / filename, output / filename)
    return NativeRunResult(output, manifest_path, results_path, count, digest, manifest, validated.ordered_records)


if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--probe":
        _probe_process(Path(sys.argv[2]))
    else: raise SystemExit("internal native worker: --probe LIBRARY")
