"""Tâches manuelles / cron :  python -m app.cli tick | selection | results"""
import json
import sys

from . import config, pipeline
from .db import DB, init_schema


def main():
    cfg = config.load()
    db = DB(cfg["DATABASE_URL"])
    init_schema(db)
    cmd = sys.argv[1] if len(sys.argv) > 1 else "tick"
    if cmd == "tick":
        out = pipeline.tick(cfg, db)
    elif cmd == "selection":
        out = {"selected": pipeline.run_selection(cfg, db)}
    elif cmd == "results":
        out = {"updated": pipeline.update_results(cfg, db)}
    else:
        sys.exit("usage: python -m app.cli [tick|selection|results]")
    print(json.dumps(out, default=str))
    db.close()


if __name__ == "__main__":
    main()
