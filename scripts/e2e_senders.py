#!/usr/bin/env python3
"""End-to-end wire-protocol verification covering OTLP/HTTP (identity + gzip),
Loki push, Grafana query endpoints (Prometheus / Loki / Tempo), secret redaction,
and the pure-Blood live terminal dashboard (`crimson tui --once`).
"""
import argparse
import gzip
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
            c.request("GET", "/ready")
            r = c.getresponse()
            r.read()
            c.close()
            if r.status == 200:
                return
        except OSError:
            time.sleep(0.05)
    raise RuntimeError("server did not become ready")


def http_req(port: int, method: str, path: str, body: bytes | None = None, headers: dict | None = None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    c.request(method, path, body=body, headers=headers or {})
    r = c.getresponse()
    data = r.read().decode("utf-8", errors="replace")
    c.close()
    return r.status, data


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bin", required=True)
    ap.add_argument("--port", type=int, default=14363)
    args = ap.parse_args()

    tmp = tempfile.mkdtemp(prefix="crimson-senders-")
    proc = None
    try:
        proc = subprocess.Popen(
            [args.bin, "serve", "--host", "127.0.0.1", "--port", str(args.port), "--data-dir", tmp, "--shards", "2", "--flush-interval-ms", "50"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        wait_ready(args.port)

        trace_id = "abcdef01234567890011223344556677"

        # 1. OTLP/HTTP gzip JSON traces
        otlp_trace = json.dumps({
            "resourceSpans": [{
                "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "edge-gw"}}]},
                "scopeSpans": [{"spans": [{"traceId": trace_id, "spanId": "0102030405060708", "name": "GET /checkout"}]}],
            }]
        }).encode()
        gz_trace = gzip.compress(otlp_trace)
        st, _ = http_req(args.port, "POST", "/v1/traces", gz_trace, {"Content-Type": "application/json", "Content-Encoding": "gzip"})
        assert st == 200, f"gzip OTLP trace failed: {st}"

        # 2. OTLP/HTTP gzip Protobuf minimal frame (field 1, len-delimited, 3 bytes)
        pb_min = bytes([0x0A, 0x03, 0x61, 0x62, 0x63])
        st, _ = http_req(args.port, "POST", "/v1/metrics", gzip.compress(pb_min), {"Content-Type": "application/x-protobuf", "Content-Encoding": "gzip"})
        assert st == 200, f"gzip OTLP protobuf failed: {st}"

        # 3. Loki JSON push (with secret that MUST be redacted)
        loki_body = json.dumps({
            "streams": [{
                "stream": {"service": "billing"},
                "values": [[str(time.time_ns()), "ERROR charge failed api_key=sk_live_secret_999 lokimarker42"]],
            }]
        }).encode()
        st, _ = http_req(args.port, "POST", "/loki/api/v1/push", loki_body, {"Content-Type": "application/json"})
        assert st == 204, f"loki push failed: {st}"

        time.sleep(0.3)

        # 4. Grafana-compatible Prometheus endpoints
        st, q = http_req(args.port, "GET", "/api/v1/query")
        assert st == 200 and '"resultType":"vector"' in q, q
        st, qr = http_req(args.port, "GET", "/api/v1/query_range")
        assert st == 200 and '"resultType":"matrix"' in qr, qr
        st, lb = http_req(args.port, "GET", "/api/v1/labels")
        assert st == 200 and '"service"' in lb, lb
        st, bi = http_req(args.port, "GET", "/api/v1/status/buildinfo")
        assert st == 200 and '"crimson"' in bi, bi

        # 5. Grafana-compatible Loki endpoints (redacted!)
        st, lq = http_req(args.port, "GET", "/loki/api/v1/query?query=lokimarker42")
        assert st == 200 and '"resultType":"streams"' in lq and "lokimarker42" in lq and "sk_live_secret_999" not in lq, lq
        st, lqr = http_req(args.port, "GET", "/loki/api/v1/query_range?query=lokimarker42")
        assert st == 200 and '"resultType":"streams"' in lqr and "lokimarker42" in lqr, lqr

        # 6. Tempo-compatible trace lookup
        st, tr = http_req(args.port, "GET", f"/api/traces/{trace_id}")
        assert st == 200 and trace_id in tr, tr

        proc.terminate()
        proc.wait(timeout=5)
        proc = None

        # 7. Pure-Blood TUI dashboard snapshot verification
        for view in ("overview", "logs", "spans", "services", "uptime", "errors"):
            p = subprocess.run([args.bin, "tui", "--data-dir", tmp, "--once", "--view", view], capture_output=True, text=True, timeout=10)
            assert p.returncode == 0 and "Crimson" in p.stdout, f"tui --view {view} failed: rc={p.returncode} {p.stdout} {p.stderr}"
        print("[SENDERS+GRAFANA+TUI] ALL CHECKS PASSED!")
    finally:
        if proc is not None:
            proc.kill()
            proc.wait(timeout=3)
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
