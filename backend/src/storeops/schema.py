from . import ch
from .config import ROOT, settings


def apply(reset: bool = False) -> None:
    if reset:
        ch.command("DROP DATABASE IF EXISTS store_ops SYNC")
    for path in sorted((ROOT / "clickhouse" / "schema").glob("*.sql")):
        sql = "\n".join(line for line in path.read_text().splitlines() if not line.lstrip().startswith("--"))
        sql = sql.replace("{user}", settings.clickhouse_user).replace("{password}", settings.clickhouse_password)
        for statement in filter(str.strip, sql.split(";\n")):
            ch.command(statement.strip().rstrip(";"))


def reload_dictionaries() -> None:
    ch.command("SYSTEM RELOAD DICTIONARY store_ops.store_dict")
    ch.command("SYSTEM RELOAD DICTIONARY store_ops.product_dict")


def is_seeded() -> bool:
    return bool(ch.command("SELECT count() FROM store_ops.sim_state"))
