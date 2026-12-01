#!/usr/bin/env python3
"""Black-box regression probe for the local Codex 0.172.0 retry patches.

Only synthetic HTTP errors are served, on an ephemeral loopback port.
No production Codex profile, API key, or Rust rebuild is needed.
Run: python3 test-retry-policy.py [--quick] [--codex /path/to/real/codex]
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


@dataclass(frozen=True)
class Case:
    name: str
    retry_after: int | None
    retries: int
    bounds: tuple[tuple[float, float], ...]
    quota: bool = False
    configured: bool = True


def cases(quick: bool) -> list[Case]:
    bounds = ((2, 2.5), (4, 5), (8, 10), (16, 20), (30, 30))
    if quick:
        bounds = bounds[:2]
    return [
        Case("configured backoff", 1, len(bounds), bounds),
        Case("longer server deadline", 10, 1, ((10, 10),)),
        Case("no Retry-After: no retry", None, 5, ()),
        Case("terminal quota: no retry", 1, 5, (), quota=True),
        Case("unconfigured provider: upstream timing", 1, 2,
             ((1, 1), (1, 1)), configured=False),
    ]


def real_binary(value: str | None) -> Path:
    candidate = shutil.which(value or "codex")
    if candidate is None:
        raise ValueError("codex not found; supply --codex /path/to/real/codex")
    path = Path(candidate).resolve()
    with path.open("rb") as f:
        prefix = f.read(4)
    if prefix == b"\x7fELF":
        return path
    # NixOS-Config's Home Manager launcher embeds the actual packaged binary.
    # Inspect the wrapper as text; do NOT execute or source it.
    if prefix.startswith(b"#!"):
        candidates = set(re.findall(
            r"\bexec\s+[\"']?(/nix/store/[^\s\"']+/bin/codex)(?=[\s\"'])",
            path.read_text(encoding="utf-8"),
        ))
        if len(candidates) == 1:
            binary = Path(candidates.pop()).resolve()
            with binary.open("rb") as f:
                if f.read(4) == b"\x7fELF":
                    return binary
    raise ValueError(f"Cannot identify the native Linux Codex binary behind {path}. "
                     "Pass its explicit Nix store path via --codex.")


def isolated_env(root: Path) -> dict[str, str]:
    # Allowlist rather than trying to guess every credential variable name.
    env = {k: v for k, v in os.environ.items()
           if k in {"PATH", "LANG", "LANGUAGE", "TZ", "TERM", "SSL_CERT_FILE",
                    "SSL_CERT_DIR", "NIX_SSL_CERT_FILE"} or k.startswith("LC_")}
    for key, name in (("HOME", "home"), ("CODEX_HOME", "codex"),
                      ("XDG_CONFIG_HOME", "config"), ("XDG_CACHE_HOME", "cache"),
                      ("XDG_DATA_HOME", "data"), ("XDG_STATE_HOME", "state"),
                      ("TMPDIR", "tmp")):
        path = root / name
        path.mkdir(mode=0o700)
        env[key] = str(path)
    env.update(NO_PROXY="127.0.0.1,localhost", RUST_LOG="warn", NO_COLOR="1")
    return env


def run_case(binary: Path, case: Case, tolerance: float) -> tuple[bool, str]:
    timestamps: list[float] = []
    unexpected: list[str] = []
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def reply(self, status: int, payload: dict, headers=()):
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            for k, v in headers:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            # Some builds may ask a custom provider for a model list.
            if self.path.split("?", 1)[0] == "/v1/models":
                self.reply(200, {"object": "list", "data": []})
            else:
                with lock:
                    unexpected.append(f"GET {self.path}")
                self.reply(404, {"error": {"message": "Unexpected mock route"}})

        def do_POST(self):
            size = int(self.headers.get("Content-Length", "0"))
            self.rfile.read(size)
            if self.path.split("?", 1)[0] != "/v1/responses":
                with lock:
                    unexpected.append(f"POST {self.path}")
                self.reply(404, {"error": {"message": "Unexpected mock route"}})
                return
            headers = [("x-request-id", "req-local-retry-test"),
                       ("x-openrouter-error-origin", "provider"),
                       ("x-generation-id", "gen-local-retry-test"),
                       ("set-cookie", "NEVER_SHOW_HEADER_MARKER")]
            if case.retry_after is not None:
                headers.append(("Retry-After", str(case.retry_after)))
            if case.quota:
                error = {"type": "insufficient_quota", "code": "insufficient_quota",
                         "message": "Synthetic exhausted quota"}
            else:
                error = {"code": 429, "message": "Synthetic provider overload",
                         "metadata": {"provider_name": "Local Mock",
                                      "limit_source": "synthetic_shared_pool",
                                      "raw": json.dumps({"error": {"message": "Synthetic upstream busy"}}),
                                      "private": "NEVER_SHOW_BODY_MARKER"}}
            with lock:
                timestamps.append(time.monotonic())
                n = len(timestamps)
                delta = timestamps[-1] - timestamps[-2] if n > 1 else None
                print(f"    POST /v1/responses #{n}" +
                      (f" (+{delta:.3f}s)" if delta is not None else ""), flush=True)
            self.reply(429, {"error": error}, headers)

    with tempfile.TemporaryDirectory(prefix="codex-retry-test-") as tmp:
        root = Path(tmp)
        env = isolated_env(root)
        workspace = root / "workspace"
        workspace.mkdir()
        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            settings = {
                "model_provider": "local_mock",
                "model_providers.local_mock.name": "Local Mock",
                "model_providers.local_mock.base_url": f"http://127.0.0.1:{server.server_port}/v1",
                "model_providers.local_mock.wire_api": "responses",
                "model_providers.local_mock.requires_openai_auth": False,
                "model_providers.local_mock.supports_websockets": False,
                "model_providers.local_mock.request_max_retries": 0,
                "model_providers.local_mock.stream_max_retries": case.retries,
                "analytics.enabled": False,
                "web_search": "disabled",
                "features.apps": False,
            }
            if case.configured:
                settings.update({"model_providers.local_mock.stream_retry_initial_delay_ms": 2000,
                                 "model_providers.local_mock.stream_retry_max_delay_ms": 30000})
            cmd = [str(binary), "exec", "--ignore-user-config", "--ignore-rules",
                   "--ephemeral", "--skip-git-repo-check", "--json", "-s", "read-only",
                   "-m", "gpt-6.2-sol"]
            for key, value in settings.items():
                cmd.extend(["-c", f"{key}={json.dumps(value)}"])
            cmd.append("Synthetic local retry test. Reply OK.")
            timeout = 45 + sum(hi + tolerance for _, hi in case.bounds)
            try:
                run = subprocess.run(cmd, cwd=workspace, env=env, capture_output=True,
                                     text=True, encoding="utf-8", errors="replace", timeout=timeout)
            except subprocess.TimeoutExpired:
                return False, f"Timed out after {timeout:.0f}s ({len(timestamps)} responses)"
            finally:
                server.shutdown()
                thread.join()

        errors = []
        gaps = [b - a for a, b in zip(timestamps, timestamps[1:])]
        if len(timestamps) != len(case.bounds) + 1:
            errors.append(f"Expected {len(case.bounds)+1} requests, got {len(timestamps)}")
        for i, (actual, (lo, hi)) in enumerate(zip(gaps, case.bounds), 1):
            # Lower tolerance covers clock/transport noise, upper tolerance
            # covers extra local processing and scheduler overhead.
            if not lo - 0.15 <= actual <= hi + tolerance:
                errors.append(f"Retry {i}: {actual:.3f}s outside expected {lo:g}–{hi:g}s "
                              f"(+{tolerance:g}s overhead)")
        if unexpected:
            errors.append(f"Unexpected mock routes: {unexpected}")
        failures = []
        for line in run.stdout.splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if isinstance(event, dict) and event.get("type") == "turn.failed":
                failures.append(event)
        failure_text = "\n".join(json.dumps(f, ensure_ascii=False) for f in failures)
        if run.returncode == 0 or len(failures) != 1:
            errors.append(f"Expected nonzero exit and one turn.failed; got exit={run.returncode}, "
                          f"events={len(failures)}")
        if case.quota:
            if not any(w in failure_text.lower() for w in ("quota", "credit")):
                errors.append("Terminal quota classification not visible")
        else:
            expected = ["429", "error origin: provider", "generation id: gen-local-retry-test",
                        "limit source: synthetic_shared_pool", "provider: Local Mock",
                        "provider message: Synthetic provider overload",
                        "upstream message: Synthetic upstream busy"]
            if case.retry_after is not None:
                expected.append(f"retry-after: {case.retry_after}")
            for marker in expected:
                if marker not in failure_text:
                    errors.append(f"Missing terminal diagnostic: {marker}")
        for marker in ("NEVER_SHOW_HEADER_MARKER", "NEVER_SHOW_BODY_MARKER"):
            if marker in failure_text:
                errors.append(f"Unexpected private marker in terminal event: {marker}")
        if errors:
            # Only synthetic inputs were supplied. Print a bounded diagnostic
            # rather than making a false PASS when the fixture did not run.
            return False, "\n".join(errors) + "\n--- stdout (tail) ---\n" + run.stdout[-4000:] + \
                "\n--- stderr (tail) ---\n" + run.stderr[-4000:]
        return True, failure_text


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", help="Native Codex executable or known NixOS-Config launcher")
    parser.add_argument("--quick", action="store_true", help="Test two instead of five backoff retries")
    parser.add_argument("--tolerance", type=float, default=2.0,
                        help="Extra timing overhead tolerated, seconds (default: 2)")
    args = parser.parse_args()
    if not 0 <= args.tolerance <= 10:
        parser.error("--tolerance must be in [0, 10]")
    try:
        binary = real_binary(args.codex)
    except (OSError, ValueError) as e:
        parser.error(str(e))
    print(f"Native binary: {binary}", flush=True)
    print("Only a synthetic loopback Responses provider is configured; real credentials are excluded.")
    failures = 0
    for case in cases(args.quick):
        print(f"\n=== {case.name} ===", flush=True)
        ok, detail = run_case(binary, case, args.tolerance)
        print("PASS" if ok else "FAIL", flush=True)
        print(detail, flush=True)
        failures += not ok
    print(f"\n{len(cases(args.quick))-failures}/{len(cases(args.quick))} cases passed.")
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
