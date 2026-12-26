"""Milestone 1 Baseline Latency Benchmark: Direct Origin vs. NGINX Pass-Through.

Uses interleaved requests and Connection: close by default so both Direct Origin
(Gunicorn sync worker, which forces Connection: close) and NGINX are measured
under identical per-request TCP connection semantics without ordering bias.
"""

import argparse
import statistics
import time

import httpx


def summarize(target: str, latencies_ms: list[float]) -> dict:
    latencies_ms.sort()
    n = len(latencies_ms)
    return {
        "target": target,
        "n": n,
        "p50_ms": round(statistics.median(latencies_ms), 3),
        "p95_ms": round(latencies_ms[max(0, int(0.95 * n) - 1)], 3),
        "p99_ms": round(latencies_ms[max(0, int(0.99 * n) - 1)], 3),
        "mean_ms": round(statistics.mean(latencies_ms), 3),
    }


def run_interleaved(
    origin_url: str,
    nginx_url: str,
    path: str,
    warmup: int,
    iterations: int,
    keepalive: bool,
) -> tuple[dict, dict]:
    limits = (
        httpx.Limits(max_connections=10, max_keepalive_connections=10)
        if keepalive
        else httpx.Limits(max_connections=10, max_keepalive_connections=0)
    )
    headers = {} if keepalive else {"Connection": "close"}

    origin_lat: list[float] = []
    nginx_lat: list[float] = []

    with (
        httpx.Client(base_url=origin_url, timeout=5.0, limits=limits, headers=headers) as c_origin,
        httpx.Client(base_url=nginx_url, timeout=5.0, limits=limits, headers=headers) as c_nginx,
    ):
        for _ in range(warmup):
            c_origin.get(path).raise_for_status()
            c_nginx.get(path).raise_for_status()

        for i in range(iterations):
            if i % 2 == 0:
                t0 = time.perf_counter()
                c_origin.get(path).raise_for_status()
                origin_lat.append((time.perf_counter() - t0) * 1000.0)

                t0 = time.perf_counter()
                c_nginx.get(path).raise_for_status()
                nginx_lat.append((time.perf_counter() - t0) * 1000.0)
            else:
                t0 = time.perf_counter()
                c_nginx.get(path).raise_for_status()
                nginx_lat.append((time.perf_counter() - t0) * 1000.0)

                t0 = time.perf_counter()
                c_origin.get(path).raise_for_status()
                origin_lat.append((time.perf_counter() - t0) * 1000.0)

    return summarize(f"{origin_url}{path}", origin_lat), summarize(f"{nginx_url}{path}", nginx_lat)


def main():
    parser = argparse.ArgumentParser(description="Milestone 1 Direct vs NGINX Baseline")
    parser.add_argument("--origin", default="http://127.0.0.1:5000")
    parser.add_argument("--nginx", default="http://127.0.0.1:8080")
    parser.add_argument("--path", default="/login")
    parser.add_argument("--warmup", type=int, default=20)
    parser.add_argument("--iterations", type=int, default=200)
    parser.add_argument("--keepalive", action="store_true", help="Allow client keep-alive")
    args = parser.parse_args()

    mode = "keep-alive" if args.keepalive else "fair-no-keepalive (Connection: close)"
    o_res, n_res = run_interleaved(
        args.origin, args.nginx, args.path, args.warmup, args.iterations, args.keepalive
    )
    print(f"Mode: {mode}")
    print("Direct Origin:", o_res)
    print("NGINX Pass-Through:", n_res)


if __name__ == "__main__":
    main()
