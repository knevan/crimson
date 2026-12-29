#!/usr/bin/env python3
"""Real-OS hard-kill (SIGKILL / TerminateProcess) crash-recovery test for bsqlite WAL."""
import argparse
import http.client
import json
import shutil
import subprocess
import tempfile
import time


def wait_ready(port: int, timeout_s: float = 10.0) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
            c.request("GET", "/api/health")
            r = c.getresponse()
            r.read()
            c.close()
            if r.status == 200:
                return
        except OSError:
            time.sleep(0.05)
    raise RuntimeError("Crimson server did not become ready")


def post_log(port: int, marker: str) -> None:
    body = json.dumps({
        "resourceLogs": [{
            "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "crash-svc"}}]},
            "scopeLogs": [{"logRecords": [{
                "severityText": "ERROR",
                "body": {"stringValue": f"committed_marker_{marker}"}
            }]}]
        }]
    }).encode()
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    c.request("POST", "/v1/logs", body=body, headers={"Content-Type": "application/json"})
    r = c.getresponse()
    r.read()
    c.close()
    assert r.status == 200


def get_status(port: int) -> dict:
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    c.request("GET", "/api/status")
    data = json.loads(c.getresponse().read())
    c.close()
    return data


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bin", required=True)
    ap.add_argument("--port", type=int, default=14362)
    ap.add_argument("--cycles", type=int, default=3)
    args = ap.parse_args()

    tmp = tempfile.mkdtemp(prefix="crimson-crash-")
    try:
        committed = 0
        for cycle in range(args.cycles):
            proc = subprocess.Popen(
                [args.bin, "serve", "--host", "127.0.0.1", "--port", str(args.port), "--data-dir", tmp, "--shards", "2", "--flush-interval-ms", "50"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            wait_ready(args.port)
            before = get_status(args.port)["batches_persisted"]
            assert before >= committed, f"cycle {cycle}: lost rows before={before} < committed={committed}"

            for j in range(5):
                post_log(args.port, f"c{cycle}_r{j}")
            target = before + 5
            deadline = time.time() + 5.0
            while time.time() < deadline:
                st = get_status(args.port)
                if st["batches_persisted"] >= target:
                    committed = st["batches_persisted"]
                    break
                time.sleep(0.05)
            else:
                raise RuntimeError(f"cycle {cycle}: flush timed out at {st}")

            # Immediate hard kill (SIGKILL on Linux, TerminateProcess on Windows) — no graceful shutdown!
            proc.kill()
            proc.wait(timeout=5)
            print(f"[CRASH] cycle {cycle}: killed hard after persisting {committed} batches")

        # Verify PRAGMA integrity_check and row survival via CLI read-only query.
        chk = subprocess.run([args.bin, "query", "PRAGMA integrity_check", "--data-dir", tmp], capture_output=True, text=True, timeout=10)
        assert chk.returncode == 0 and '"ok"' in chk.stdout, f"integrity_check failed: {chk.stdout} {chk.stderr}"
        cnt = subprocess.run([args.bin, "query", "SELECT COUNT(*) FROM telemetry_batches", "--data-dir", tmp], capture_output=True, text=True, timeout=10)
        assert cnt.returncode == 0, cnt.stderr
        parsed_cnt = json.loads(cnt.stdout)["rows"][0][0]
        assert parsed_cnt >= committed, f"lost batches after SIGKILL: {parsed_cnt} < {committed}"
        tok = subprocess.run([args.bin, "query", "SELECT COUNT(*) FROM token_index", "--data-dir", tmp], capture_output=True, text=True, timeout=10)
        assert tok.returncode == 0 and json.loads(tok.stdout)["rows"][0][0] > 0, tok.stdout
        print(f"[CRASH] PASS integrity_check=ok batches={parsed_cnt} cycles={args.cycles}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
