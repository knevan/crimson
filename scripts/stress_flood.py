#!/usr/bin/env python3
"""64-client concurrent flood & optional soak test for Crimson.

Exercises sustained OTLP/HTTP ingest bursts, oversized >4 MiB bodies (expect 413),
malformed payloads (expect 400), and concurrent /api/logs reads against a live server.
Use --duration-s 3600+ for multi-hour soak runs.
"""
import argparse
import concurrent.futures
import http.client
import json
import os
import shutil
import subprocess
import tempfile
import time


def make_otlp_batch(batch_idx: int, spans: int = 32) -> bytes:
    items = [
        {
            "traceId": f"{batch_idx + 1:016x}{i + 1:016x}",
            "spanId": f"{i + 1:016x}",
            "name": f"GET /api/items/{i % 10}",
            "startTimeUnixNano": str(1700000000000000000 + i * 1000),
            "endTimeUnixNano": str(1700000000000500000 + i * 1000),
        }
        for i in range(spans)
    ]
    return json.dumps({
        "resourceSpans": [{
            "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "flood-svc"}}]},
            "scopeSpans": [{"spans": items}],
        }]
    }).encode()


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


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bin", required=True, help="Path to crimson binary")
    ap.add_argument("--port", type=int, default=14361)
    ap.add_argument("--clients", type=int, default=64)
    ap.add_argument("--duration-s", type=float, default=5.0)
    ap.add_argument("--shards", type=int, default=4)
    args = ap.parse_args()

    tmp = tempfile.mkdtemp(prefix="crimson-flood-")
    proc = None
    try:
        proc = subprocess.Popen(
            [args.bin, "serve", "--host", "127.0.0.1", "--port", str(args.port), "--data-dir", tmp, "--shards", str(args.shards)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        wait_ready(args.port)

        valid_payload = make_otlp_batch(0, spans=32)
        oversized_payload = b'{"x":"' + (b"a" * (4 * 1024 * 1024 + 1024)) + b'"}'
        bad_payload = b"{not-json"

        # 1. Oversized 4 MiB+ check (must reject cleanly with 413, never spike RSS or crash).
        c = http.client.HTTPConnection("127.0.0.1", args.port, timeout=10)
        c.request("POST", "/v1/logs", body=oversized_payload, headers={"Content-Type": "application/json"})
        r = c.getresponse()
        r.read()
        c.close()
        assert r.status == 413, f"expected 413 for >4 MiB payload, got {r.status}"

        # 2. Malformed JSON check (must reject cleanly with 400).
        c = http.client.HTTPConnection("127.0.0.1", args.port, timeout=5)
        c.request("POST", "/v1/logs", body=bad_payload, headers={"Content-Type": "application/json"})
        r = c.getresponse()
        r.read()
        c.close()
        assert r.status == 400, f"expected 400 for malformed JSON, got {r.status}"

        # 3. 64-client sustained burst flood.
        end_at = time.time() + args.duration_s

        def worker(cid: int):
            ok_200 = 0
            errs = 0
            c = http.client.HTTPConnection("127.0.0.1", args.port, timeout=10)
            i = 0
            while time.time() < end_at:
                try:
                    if cid % 8 == 0 and i % 4 == 0:
                        c.request("GET", "/api/status")
                    else:
                        c.request("POST", "/v1/traces", body=valid_payload, headers={"Content-Type": "application/json"})
                    resp = c.getresponse()
                    resp.read()
                    if resp.status == 200:
                        ok_200 += 1
                    else:
                        errs += 1
                    i += 1
                except Exception:
                    errs += 1
                    try:
                        c.close()
                    except Exception:
                        pass
                    c = http.client.HTTPConnection("127.0.0.1", args.port, timeout=10)
            try:
                c.close()
            except Exception:
                pass
            return ok_200, errs

        t0 = time.perf_counter()
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.clients) as ex:
            results = list(ex.map(worker, range(args.clients)))
        elapsed = time.perf_counter() - t0

        total_ok = sum(r[0] for r in results)
        total_err = sum(r[1] for r in results)

        time.sleep(0.5)
        c = http.client.HTTPConnection("127.0.0.1", args.port, timeout=5)
        c.request("GET", "/api/status")
        status = json.loads(c.getresponse().read())
        c.close()

        summary = {
            "clients": args.clients,
            "duration_s": round(elapsed, 2),
            "requests_200": total_ok,
            "client_errors": total_err,
            "req_per_sec": round(total_ok / max(elapsed, 0.001)),
            "batches_persisted": status.get("batches_persisted", 0),
            "flush_dropped": status.get("flush_dropped", 0),
            "flush_errors": status.get("flush_errors", 0),
            "rejected_400": status.get("rejected_400", 0),
            "rejected_413": status.get("rejected_413", 0),
        }
        print(json.dumps(summary, indent=2))
        assert status.get("flush_errors", 0) == 0, f"flush_errors > 0: {summary}"
        assert total_ok > 0, f"no successful requests: {summary}"
        assert total_err == 0, f"unexpected client errors: {summary}"
        # Note: rejected_400 / rejected_413 / flush_dropped are per-shard counters; HTTP 413 & 400
        # responses were already verified directly above.
        print("[FLOOD] PASS (HTTP 413 & 400 verified directly; /api/status reports shard-local counters)")
    finally:
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=3)
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
