"""Small standalone CLI benchmark. The full benchmark lives in experiments/."""

from statistics import median
from time import perf_counter_ns
from tempfile import TemporaryDirectory
from .domain import Actor, Request
from .runtime import Runtime


def benchmark():
    actor = Actor("operator", "demo", "operator")
    request = Request(order="O1", customer="buyer", text="Status")
    timings = []
    with TemporaryDirectory() as root:
        runtime = Runtime(root)
        for _ in range(101):
            start = perf_counter_ns()
            id = runtime.submit(actor, request)
            timings.append(perf_counter_ns() - start)
            if not runtime.report(actor, id)["verified"]:
                raise RuntimeError("invalid checkpoint")
    return dict(
        workload="submit and anchor",
        first_ns=timings[0],
        warm_n=100,
        p50_ns=median(timings[1:]),
        p95_ns=sorted(timings[1:])[94],
    )
