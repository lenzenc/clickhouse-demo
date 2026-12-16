"""Thin ClickHouse helpers: one client per thread, timed queries, Arrow inserts."""
import threading
import time

import clickhouse_connect
import pyarrow as pa

from .config import settings

_local = threading.local()


def client():
    if not hasattr(_local, "client"):
        _local.client = clickhouse_connect.get_client(
            host=settings.clickhouse_host,
            port=settings.clickhouse_port,
            username=settings.clickhouse_user,
            password=settings.clickhouse_password,
            autogenerate_session_id=False,
        )
    return _local.client


def query(sql: str, params: dict | None = None) -> tuple[list[dict], float, int]:
    """Run a query. Returns (rows, elapsed ms, rows read by the server)."""
    started = time.perf_counter()
    result = client().query(sql, parameters=params or {}, settings={"wait_end_of_query": 1})
    elapsed = (time.perf_counter() - started) * 1000
    rows = [dict(zip(result.column_names, row)) for row in result.result_rows]
    return rows, elapsed, int(result.summary.get("read_rows", 0))


def command(sql: str, params: dict | None = None):
    return client().command(sql, parameters=params or {})


def insert_arrow(table: str, data: pa.Table) -> int:
    if data.num_rows:
        client().insert_arrow(f"store_ops.{table}", data)
    return data.num_rows
