"""Measure sequential GET /books requests against a running local BookRent server."""
import argparse
import math
import statistics
import time

import httpx


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="Base URL of the local BookRent server")
    parser.add_argument("--requests", type=int, default=100, help="Number of sequential requests (default: 100)")
    args = parser.parse_args()
    if args.requests < 1:
        parser.error("--requests must be positive")

    durations = []
    successes = 0
    with httpx.Client(base_url=args.url, timeout=10.0, trust_env=False) as client:
        for _ in range(args.requests):
            start = time.perf_counter()
            try:
                response = client.get("/books")
                successes += response.status_code == 200
            except httpx.HTTPError:
                pass
            durations.append((time.perf_counter() - start) * 1000)

    ordered = sorted(durations)
    p95 = ordered[math.ceil(len(ordered) * 0.95) - 1]
    print(f"GET /books: {args.requests} sequential requests")
    print(f"Success: {successes}; errors: {args.requests - successes}")
    print(f"Average: {statistics.mean(durations):.2f} ms; p95: {p95:.2f} ms")
    print("Local smoke measurement, not a production benchmark.")
    return 0 if successes == args.requests else 1


if __name__ == "__main__":
    raise SystemExit(main())
