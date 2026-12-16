import logging
import time

import typer

from . import ch, schema as schema_mod, seed as seed_mod

app = typer.Typer(no_args_is_help=True, help="Store Companion, observed")


@app.command()
def schema(reset: bool = typer.Option(False, help="Drop the database first (deletes all data)")):
    """Create tables, views and dictionaries."""
    schema_mod.apply(reset)
    typer.echo("Schema applied.")


@app.command()
def seed(workers: int = 4):
    """Backfill the past week."""
    schema_mod.apply()
    if schema_mod.is_seeded():
        typer.echo("Already seeded. To start over: uv run storeops schema --reset && uv run storeops seed")
        return
    if ch.command("SELECT count() FROM store_ops.pos_sales"):
        typer.echo("A previous seed did not finish. Run: uv run storeops schema --reset")
        raise typer.Exit(1)
    started = time.time()
    seed_mod.run(workers=workers, log=typer.echo)
    typer.echo(f"Took {time.time() - started:.0f}s.")


@app.command()
def serve(port: int = 8000):
    """Run the API and the live generator."""
    import uvicorn

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    uvicorn.run("storeops.api.app:app", host="127.0.0.1", port=port, log_level="warning",
                timeout_graceful_shutdown=2)


@app.command()
def stats():
    """Row counts, size on disk and simulated time."""
    rows, _, _ = ch.query(
        "SELECT table, sum(rows) AS rows, formatReadableSize(sum(bytes_on_disk)) AS size "
        "FROM system.parts WHERE database = 'store_ops' AND active GROUP BY table ORDER BY rows DESC")
    for r in rows:
        typer.echo(f"{r['table']:<24}{r['rows']:>14,}  {r['size']}")
    typer.echo(f"{'TOTAL':<24}{sum(r['rows'] for r in rows):>14,}")
    state, _, _ = ch.query("SELECT toString(toDateTime(toUInt32(sim_ts), 'UTC')) AS sim FROM store_ops.sim_state FINAL")
    if state:
        typer.echo(f"Simulated time (UTC): {state[0]['sim']}")


if __name__ == "__main__":
    app()
