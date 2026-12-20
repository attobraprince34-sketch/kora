"""Measure the demo admin with and without Kora: SQL queries, server time, HTML weight.

Each mode runs in its own process (``kora`` in or out of ``INSTALLED_APPS``) on the
same database. Run it on PostgreSQL with the demo data, from this folder::

    docker compose up -d postgres          # in the repository root
    DEMO_DB=postgres python manage.py migrate
    DEMO_DB=postgres python manage.py seed_demo --reset
    DEMO_DB=postgres python manage.py createsuperuser
    DEMO_DB=postgres python benchmark.py   # prints a Markdown report

The numbers are server-side only (Django's test client, no browser, no network).
See docs/benchmarks.md for the published results.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import django
from demo import settings as demo_settings
from django.apps import apps
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import connection
from django.test import Client

HERE = Path(__file__).resolve().parent
MODES = ("stock", "kora")
HTTP_OK = 200
PAGES = {
    "Home page": "/admin/",
    "Orders, unfiltered": "/admin/shop/order/",
    "Orders, filtered": "/admin/shop/order/?status__exact=paid",
    "Order, add form": "/admin/shop/order/add/",
    "Order, change form": "/admin/shop/order/{order}/change/",
    "Customers, unfiltered": "/admin/shop/customer/",
}


def setup(mode: str) -> None:
    """Configure Django from the demo settings, with or without Kora."""
    values = {name: getattr(demo_settings, name) for name in dir(demo_settings) if name.isupper()}
    values["DEBUG"] = False
    # One persistent connection, as in production: without it Django reconnects on
    # every request, which dominates the timings.
    values["DATABASES"] = {"default": {**demo_settings.DATABASES["default"], "CONN_MAX_AGE": None}}
    if mode == "stock":
        values["INSTALLED_APPS"] = [app for app in values["INSTALLED_APPS"] if app != "kora"]
    settings.configure(**values)
    django.setup()


def measure_page(client: Client, url: str, runs: int, *, cold: bool = False) -> dict[str, float]:
    """Count the queries and bytes of one request, then time ``runs`` requests (median)."""
    queries: list[str] = []

    def record(execute: Any, sql: str, params: Any, many: bool, context: Any) -> Any:  # noqa: ANN401, FBT001 - Django's wrapper signature
        queries.append(sql)
        return execute(sql, params, many, context)

    if cold:
        cache.clear()
    # Django clears its query log when a request starts: count with a wrapper.
    with connection.execute_wrapper(record):
        response = client.get(url)
    if response.status_code != HTTP_OK:
        message = f"{url} answered {response.status_code}"
        raise RuntimeError(message)
    for _ in range(2):  # warm-up
        client.get(url)
    times = []
    for _ in range(runs):
        if cold:
            cache.clear()
        start = time.perf_counter()
        client.get(url)
        times.append((time.perf_counter() - start) * 1000)
    size = len(response.content) / 1024
    return {"queries": len(queries), "ms": statistics.median(times), "kb": size}


def measure_widgets(client: Client, runs: int) -> dict[str, dict[str, float]]:
    """Measure every dashboard widget of the home page, cache empty then warm, summed."""
    html = client.get("/admin/").content.decode()
    urls = re.findall(r'data-kora-widget="([^"]+)"', html)
    result = {}
    for label, cold in (("cold", True), ("warm", False)):
        if not cold:
            for url in urls:  # fill the cache the cold pass kept clearing
                client.get(url)
        pages = [measure_page(client, url, runs, cold=cold) for url in urls]
        result[label] = {key: sum(page[key] for page in pages) for key in ("queries", "ms", "kb")}
        result[label]["count"] = len(urls)
    return result


def environment() -> dict[str, Any]:
    """Describe the versions, machine and data of the run."""
    version = ""
    if connection.vendor == "postgresql":
        with connection.cursor() as cursor:
            cursor.execute("SHOW server_version")
            version = cursor.fetchone()[0]
    processor = platform.processor() or platform.machine()
    models = {"orders": "Order", "customers": "Customer", "products": "Product"}
    counts = {
        name: apps.get_model("shop", model).objects.count() for name, model in models.items()
    }
    return {
        "python": platform.python_version(),
        "django": django.get_version(),
        "database": f"{connection.display_name} {version}".strip(),
        "machine": f"{platform.system()} {platform.release()}, {processor}",
        "rows": counts,
    }


def measure(mode: str, runs: int) -> dict[str, Any]:
    """Run every measure of one mode (called in a child process)."""
    setup(mode)
    if connection.vendor == "postgresql":
        with connection.cursor() as cursor:
            cursor.execute("ANALYZE")  # fresh statistics, as autovacuum would give
    user = get_user_model().objects.filter(is_superuser=True).first()
    if user is None:
        sys.exit("No superuser: run `python manage.py createsuperuser` first.")
    client = Client()
    client.force_login(user)
    order = apps.get_model("shop", "OrderLine").objects.values_list("order_id", flat=True)[0]
    results: dict[str, Any] = {
        name: measure_page(client, url.format(order=order), runs) for name, url in PAGES.items()
    }
    if mode == "kora":
        results["widgets"] = measure_widgets(client, runs)
    results["env"] = environment()
    return results


def run_child(mode: str, runs: int) -> dict[str, Any]:
    """Measure ``mode`` in a fresh Python process and return its results."""
    args = [sys.executable, str(Path(__file__).resolve()), "--mode", mode, "--runs", str(runs)]
    output = subprocess.run(  # noqa: S603 - runs this very script
        args, check=True, capture_output=True, text=True, cwd=HERE, env=os.environ
    )
    result: dict[str, Any] = json.loads(output.stdout.strip().splitlines()[-1])
    return result


def cell(value: float, unit: str) -> str:
    """Format a measure: no decimal from 10 up."""
    return f"{value:,.0f} {unit}" if value >= 10 else f"{value:.1f} {unit}"


def report(stock: dict[str, Any], kora: dict[str, Any], runs: int) -> str:
    """Build the Markdown tables published in docs/benchmarks.md."""
    env = kora["env"]
    rows = env["rows"]
    lines = [
        f"Measured with {env['database']}, Python {env['python']}, Django {env['django']}, "
        f"on {env['machine']}. Data: {rows['orders']:,} orders, {rows['customers']:,} "
        f"customers, {rows['products']:,} products. Median of {runs} requests after two "
        "warm-up requests.",
        "",
        "| Page | Queries (Django → Kora) | Server time (Django → Kora) | HTML (Django → Kora) |",
        "|---|---|---|---|",
    ]
    for name in PAGES:
        before, after = stock[name], kora[name]
        lines.append(
            f"| {name} | {before['queries']} → {after['queries']} "
            f"| {cell(before['ms'], 'ms')} → {cell(after['ms'], 'ms')} "
            f"| {cell(before['kb'], 'KB')} → {cell(after['kb'], 'KB')} |"
        )
    widgets = kora["widgets"]
    lines += [
        "",
        f"Kora's home page then loads its {widgets['cold']['count']} dashboard widgets, "
        "each from its own URL:",
        "",
        "| Dashboard widgets, all together | Queries | Server time | JSON |",
        "|---|---|---|---|",
    ]
    for label, title in (("cold", "Empty cache"), ("warm", "Cached")):
        data = widgets[label]
        time_cell, size_cell = cell(data["ms"], "ms"), cell(data["kb"], "KB")
        lines.append(f"| {title} | {data['queries']} | {time_cell} | {size_cell} |")
    return "\n".join(lines)


def main() -> None:
    """Run both modes in child processes and print the report."""
    parser = argparse.ArgumentParser(description="Benchmark the demo admin with and without Kora.")
    parser.add_argument("--runs", type=int, default=10)
    parser.add_argument("--mode", choices=MODES, help=argparse.SUPPRESS)
    options = parser.parse_args()
    if options.mode:
        print(json.dumps(measure(options.mode, options.runs)))  # noqa: T201 - read by the parent
        return
    results = {mode: run_child(mode, options.runs) for mode in MODES}
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]  # a TextIOWrapper when run as a script
    print(report(results["stock"], results["kora"], options.runs))  # noqa: T201 - the report


if __name__ == "__main__":
    main()
