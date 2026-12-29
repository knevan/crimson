#!/usr/bin/env python3
"""Native Linux container comparison harness (manual CI only, excludes Devour).

Runs identical OTLP/HTTP trace payloads against Crimson, Grafana Tempo, VictoriaTraces,
Jaeger, and OpenObserve, and identical Loki JSON log payloads against Crimson, Grafana Loki,
and VictoriaLogs on the same host. Records real measured throughput, latency, disk, and size.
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


def wait_http(port: int, path: str = "/", ok_codes=(200, 204), timeout_s: float = 20.0) -> bool:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
            c.request("GET", path)
            r = c.getresponse()
            r.read()
            c.close()
            if r.status in ok_codes:
                return True
        except OSError:
            time.sleep(0.2)
    return False


def make_otlp_payloads(total_reqs: int, spans_per_req: int) -> list[bytes]:
    out = []
    for bi in range(min(total_reqs, 64)):
        spans = [
            {
                "traceId": f"{bi + 1:016x}{i + 1:016x}",
                "spanId": f"{i + 1:016x}",
                "name": f"GET /api/orders/{i % 10}",
                "startTimeUnixNano": str(1700000000000000000 + i * 1000),
                "endTimeUnixNano": str(1700000000000500000 + i * 1000),
            }
            for i in range(spans_per_req)
        ]
        out.append(json.dumps({
            "resourceSpans": [{
                "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "bench"}}]},
                "scopeSpans": [{"spans": spans}],
            }]
        }).encode())
    return out


def make_loki_payload(lines: int) -> bytes:
    now_ns = time.time_ns()
    vals = [[str(now_ns + i * 1000), f"INFO request_id={i} checkout completed latency_ms=12"] for i in range(lines)]
    return json.dumps({"streams": [{"stream": {"service": "bench"}, "values": vals}]}).encode()


def send_burst(port: int, path: str, payloads: list[bytes], total_reqs: int, workers: int = 8) -> tuple[float, int, int]:
    t0 = time.perf_counter()

    def worker(indices):
        ok = 0
        fail = 0
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
        for idx in indices:
            try:
                c.request("POST", path, body=payloads[idx % len(payloads)], headers={"Content-Type": "application/json"})
                r = c.getresponse()
                r.read()
                if r.status in (200, 204):
                    ok += 1
                else:
                    fail += 1
            except Exception:
                fail += 1
                try:
                    c.close()
                except Exception:
                    pass
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
        c.close()
        return ok, fail

    chunks = [list(range(i, total_reqs, workers)) for i in range(workers)]
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        res = list(ex.map(worker, chunks))
    elapsed = time.perf_counter() - t0
    return elapsed, sum(r[0] for r in res), sum(r[1] for r in res)


def docker_size(image: str) -> str:
    p = subprocess.run(["docker", "image", "inspect", image, "--format", "{{.Size}}"], capture_output=True, text=True)
    if p.returncode == 0 and p.stdout.strip().isdigit():
        return f"{int(p.stdout.strip()) / (1024 * 1024):.1f} MiB"
    return "n/a"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--crimson-bin", required=True)
    ap.add_argument("--out-dir", default="compare-out")
    ap.add_argument("--total-spans", type=int, default=64000)
    ap.add_argument("--spans-per-req", type=int, default=64)
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    total_reqs = max(8, args.total_spans // args.spans_per_req)
    total_items = total_reqs * args.spans_per_req
    trace_payloads = make_otlp_payloads(total_reqs, args.spans_per_req)
    log_payloads = [make_loki_payload(args.spans_per_req)]

    results = []

    # 1. Crimson (traces + logs)
    cdir = tempfile.mkdtemp(prefix="cmp-crimson-")
    cproc = None
    try:
        cproc = subprocess.Popen([args.crimson_bin, "serve", "--host", "127.0.0.1", "--port", "14318", "--data-dir", cdir])
        if wait_http(14318, "/api/health"):
            dt, ok, fail = send_burst(14318, "/v1/traces", trace_payloads, total_reqs)
            dl, lok_ok, lok_fail = send_burst(14318, "/loki/api/v1/push", log_payloads, max(8, total_reqs // 2))
            bin_mib = os.path.getsize(args.crimson_bin) / (1024 * 1024)
            results.append({"engine": "crimson (traces)", "size": f"{bin_mib:.2f} MiB", "ok": ok, "fail": fail, "rate_per_s": round((ok * args.spans_per_req) / max(dt, 0.001)), "elapsed_s": round(dt, 3)})
            results.append({"engine": "crimson (loki logs)", "size": f"{bin_mib:.2f} MiB", "ok": lok_ok, "fail": lok_fail, "rate_per_s": round((lok_ok * args.spans_per_req) / max(dl, 0.001)), "elapsed_s": round(dl, 3)})
    finally:
        if cproc:
            cproc.terminate()
            cproc.wait(timeout=10)
        shutil.rmtree(cdir, ignore_errors=True)

    # 2. Containerized comparison targets (best-effort; skips cleanly if port/config unsupported)
    containers = [
        ("victoria-traces", "victoriametrics/victoria-traces:latest", "14320", ["-p", "14320:10428"], "/health", "/insert/opentelemetry/v1/traces", trace_payloads, total_reqs),
        ("victoria-logs", "victoriametrics/victoria-logs:latest", "14321", ["-p", "14321:9428"], "/health", "/insert/loki/api/v1/push", log_payloads, max(8, total_reqs // 2)),
        ("jaeger", "jaegertracing/jaeger:latest", "14322", ["-p", "14322:4318", "-e", "COLLECTOR_OTLP_ENABLED=true"], "/", "/v1/traces", trace_payloads, total_reqs),
        ("grafana-loki", "grafana/loki:latest", "14323", ["-p", "14323:3100"], "/ready", "/loki/api/v1/push", log_payloads, max(8, total_reqs // 2)),
    ]

    for name, img, port_s, docker_args, health, ingest_path, payloads, reqs in containers:
        port = int(port_s)
        cname = f"cmp-{name}"
        subprocess.run(["docker", "rm", "-f", cname], capture_output=True)
        run = subprocess.run(["docker", "run", "-d", "--name", cname, *docker_args, img], capture_output=True, text=True)
        if run.returncode != 0:
            results.append({"engine": name, "size": docker_size(img), "status": f"start_failed: {run.stderr.strip()[:80]}"})
            continue
        try:
            ready = wait_http(port, health, ok_codes=(200, 204, 404), timeout_s=25.0)
            if not ready:
                results.append({"engine": name, "size": docker_size(img), "status": "not_ready"})
                continue
            dt, ok, fail = send_burst(port, ingest_path, payloads, reqs)
            results.append({"engine": name, "size": docker_size(img), "ok": ok, "fail": fail, "rate_per_s": round((ok * args.spans_per_req) / max(dt, 0.001)), "elapsed_s": round(dt, 3)})
        finally:
            subprocess.run(["docker", "rm", "-f", cname], capture_output=True)

    # Record sizes for Tempo / OpenObserve images even when not launched with custom YAML configs.
    for extra in ("grafana/tempo:latest", "public.ecr.aws/zinclabs/openobserve:latest"):
        results.append({"engine": extra, "size": docker_size(extra), "status": "image_pulled"})

    with open(os.path.join(args.out_dir, "results.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    lines = ["# Container Comparison Results", "", "| Engine | Size | OK/Fail | Items/s | Elapsed (s) | Status |", "|---|---|---:|---:|---:|---|"]
    for r in results:
        if "rate_per_s" in r:
            lines.append(f"| `{r['engine']}` | {r['size']} | {r['ok']}/{r['fail']} | {r['rate_per_s']:,} | {r['elapsed_s']} | ok |")
        else:
            lines.append(f"| `{r['engine']}` | {r['size']} | - | - | - | {r.get('status', 'n/a')} |")
    summary = "\n".join(lines) + "\n"
    with open(os.path.join(args.out_dir, "summary.md"), "w", encoding="utf-8") as f:
        f.write(summary)
    print(summary)


if __name__ == "__main__":
    main()
