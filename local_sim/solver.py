"""Run pinned OpenCourant tools natively or inside an existing Lima VM.

Solver installation remains external to the repository. All raw files and logs
are preserved in a unique output directory. No failed job becomes a result.
"""
from __future__ import annotations

import os
import hashlib
import json
import platform
import re
import subprocess
import time
from pathlib import Path
from .cancellation import CancelledError, check_cancelled, run_process


class Solver:
    def __init__(self, root, *, threads=2, lima_instance=None, limactl="limactl"):
        # Preserve the mounted spelling: macOS /tmp resolves to /private/tmp,
        # but the Linux VM mount can intentionally be at /tmp.
        self.root = Path(os.path.abspath(root))
        self.threads = int(threads)
        self.lima_instance, self.limactl = lima_instance, str(limactl)
        if self.threads < 1:
            raise ValueError("threads must be positive")
        self.target = "linuxa64" if lima_instance else "win64" if os.name == "nt" else "linuxa64" if platform.machine() == "aarch64" else "linux64"
        if not lima_instance and platform.system() == "Darwin":
            raise RuntimeError("Mac runs require --lima-instance with the Linux ARM64 package; use the native Windows package on Victus")
        manifest = self.root / "local_install.json"
        self.installation = json.loads(manifest.read_text()) if manifest.exists() else {"release": "unrecorded external installation"}

    def _executable(self, tool):
        if self.target == "win64":
            names = [f"{tool}_win64{'_impi' if tool in ('starter', 'engine') else ''}.exe", f"{tool}_win64.exe"]
        else:
            names = [f"{tool}_{self.target}{'_gf' if tool in ('starter', 'engine') else ''}"]
            if tool not in ("starter", "engine"):
                names.append(f"{tool}_{self.target}_gf")
        for name in names:
            path = self.root / "exec" / name
            if path.exists():
                return path
        raise FileNotFoundError(f"Missing {tool} executable in {self.root / 'exec'}: {names}")

    def run_tool(self, tool, arguments, directory, *, stdout_path=None):
        from .monitoring import record_event
        check_cancelled()
        executable = self._executable(tool)
        runtime = self.root / "extlib"
        env_values = {"RAD_CFG_PATH": str(self.root / "hm_cfg_files"), "OMP_NUM_THREADS": str(self.threads), "KMP_STACKSIZE": "64m"}
        if self.target == "win64":
            directories = [runtime / "hm_reader" / "win64", runtime / "h3d" / "lib" / "win64", runtime / "intelOneAPI_runtime" / "win64"]
            env_values["PATH"] = os.pathsep.join(map(str, directories)) + os.pathsep + os.environ.get("PATH", "")
        else:
            env_values["LD_LIBRARY_PATH"] = ":".join(map(str, [runtime / "hm_reader" / self.target, runtime / "h3d" / "lib" / self.target]))
        args = [str(executable), *map(str, arguments)]
        if self.lima_instance:
            command = [self.limactl, "shell", "--workdir", str(Path(directory).resolve()), self.lima_instance,
                       "env", *[f"{k}={v}" for k, v in env_values.items()], *args]
            env = None
        else:
            command, env = args, {**os.environ, **env_values}
        log = Path(stdout_path) if stdout_path else Path(directory) / f"{tool}.log"
        start = time.perf_counter()
        record_event(directory, "solving", f"Starting {tool}: {executable.name}", kind="tool", tool=tool, action="started", threads=self.threads)
        try:
            with log.open("wb") as output, (Path(directory) / f"{tool}.stderr.log").open("wb") as error:
                result = run_process(command, cwd=directory, env=env, stdout=output, stderr=error)
        except CancelledError:
            record_event(directory, "cancelling", f"Stopped {tool}; its native process tree has exited", kind="tool", tool=tool, action="cancelled")
            raise
        check_cancelled()
        if result.returncode:
            record_event(directory, "solving", f"{tool} exited with code {result.returncode}", kind="tool", tool=tool, action="failed", exit_code=result.returncode)
            raise RuntimeError(f"{tool} exited {result.returncode}; inspect {log} and {tool}.stderr.log")
        with executable.open("rb") as binary:
            digest = hashlib.file_digest(binary, "sha256").hexdigest()
        elapsed = time.perf_counter() - start
        record_event(directory, "solving", f"Finished {tool} in {elapsed:.2f} s", kind="tool", tool=tool, action="finished", elapsed_s=elapsed, exit_code=0)
        return {"tool": tool, "executable": executable.name, "executable_sha256": digest,
                "elapsed_s": elapsed, "exit_code": result.returncode}

    def solve(self, directory, name):
        check_cancelled()
        directory = Path(directory).resolve()
        input_paths = {"starter": directory / f"{name}_0000.rad", "engine": directory / f"{name}_0001.rad"}
        executed_inputs = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in input_paths.values()}
        metadata_path = directory / "metadata.json"
        if metadata_path.exists():
            metadata = json.loads(metadata_path.read_text())
            for tool, path in input_paths.items():
                expected = metadata.get(f"{tool}_sha256")
                if expected != executed_inputs[path.name]:
                    raise RuntimeError(f"Prepared {tool} input is missing its hash or changed after preparation: {path}")

        def check_inputs_unchanged():
            check_cancelled()
            for path in input_paths.values():
                if hashlib.sha256(path.read_bytes()).hexdigest() != executed_inputs[path.name]:
                    raise RuntimeError(f"Solver input changed during execution: {path}")

        evidence = [self.run_tool("starter", ["-i", f"{name}_0000.rad", "-np", "1"], directory),
                   ]
        starter_text = (directory / f"{name}_0000.out").read_text(errors="replace")
        if re.search(r"THERE ARE\s+[1-9]\d* INITIAL PENETRATIONS", starter_text) or "unsupported field exists" in starter_text:
            raise RuntimeError("Starter geometry/contact/input check failed; inspect initial penetrations or unsupported fields before running")
        warnings = sorted(set(int(value) for value in re.findall(r"WARNING ID\s*:\s*(\d+)", starter_text)))
        if set(warnings) - {312}:
            raise RuntimeError(f"Unreviewed Starter warnings: {warnings}; inspect the input before running")
        check_inputs_unchanged()
        evidence.append(self.run_tool("engine", ["-i", f"{name}_0001.rad"], directory))
        check_inputs_unchanged()
        output = directory / f"{name}_0001.out"
        text = output.read_text(errors="replace") if output.exists() else ""
        if "NORMAL TERMINATION" not in text.upper() or any(word in text.upper() for word in ("RUN KILLED", "USER BREAK", "ERROR TERMINATION")):
            raise RuntimeError(f"Engine did not record NORMAL TERMINATION: {output}")
        history = sorted(directory.glob("*.thy")) + sorted(directory.glob("*T01"))
        if len(history) != 1:
            raise RuntimeError(f"Expected one binary history, found {history}")
        if not Path(str(history[0]) + "_TITLES").exists():
            raise RuntimeError("Missing matching /TH/TITLE metadata; raw contact impulses cannot be labelled as forces")
        self.run_tool("th_to_csv", [history[0].name], directory)
        csv_path = Path(str(history[0]) + ".csv")
        if not csv_path.exists():
            csvs = sorted(directory.glob("*.csv"))
            if len(csvs) != 1:
                raise RuntimeError("History converter did not create a unique CSV")
            csv_path = csvs[0]
        from .conversion import normalize_native_history
        check_cancelled()
        conversion = normalize_native_history(csv_path, Path(str(history[0]) + "_TITLES"))
        check_cancelled()
        animations = sorted(p for p in directory.iterdir() if re.search(r"A\d{3,}$", p.name))
        vtk_paths = []
        for index, path in enumerate(animations):
            check_cancelled()
            target = directory / f"frame_{index:03d}.vtk"
            self.run_tool("anim_to_vtk", [path.name], directory, stdout_path=target)
            vtk_paths.append(target)
        if not vtk_paths:
            raise RuntimeError("No actual solver animation frames were produced")
        return csv_path, vtk_paths, {"solver": "OpenCourant", "release": self.installation["release"], "installation": self.installation, "target": self.target,
                                     "threads": self.threads, "runs": evidence, "solver_completed": True,
                                     "executed_input_sha256": executed_inputs,
                                     "history_conversion": conversion, "starter_warning_ids": warnings,
                                     "starter_warning_scope": "312 flags potentially incompatible nodal kinematic conditions. This fixture places all specimen nodes in two parallel rigid-plane groups; their separation stays positive in the prescribed test. The warning is retained, and all other warning IDs require review." if 312 in warnings else "No Starter warning IDs recorded"}
