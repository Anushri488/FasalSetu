"""Import a CSV downloaded from AGMARKNET (agmarknet.gov.in -> Price & Arrivals
report -> export) or from data.gov.in. Column names are matched loosely."""
import csv
import re
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from market.services import daily
from market.services.datagov import CleanStats, Upserter, normalise

ALIASES = {
    "state": ["state", "state name"],
    "district": ["district", "district name"],
    "market": ["market", "market name", "market center", "apmc"],
    "commodity": ["commodity", "commodity name"],
    "variety": ["variety"],
    "grade": ["grade"],
    "arrival_date": ["arrival date", "price date", "reported date", "date"],
    "min_price": ["min price", "min price (rs./quintal)", "minimum price"],
    "max_price": ["max price", "max price (rs./quintal)", "maximum price"],
    "modal_price": ["modal price", "modal price (rs./quintal)"],
    "arrivals": ["arrivals", "arrivals (tonnes)", "arrival quantity"],
}


def _norm(h):
    return re.sub(r"[_\s]+", " ", h.strip().lower())


class Command(BaseCommand):
    help = "Import historical prices from a CSV file."

    def add_arguments(self, parser):
        parser.add_argument("path")
        parser.add_argument("--state", help="Use when the CSV has no State column")
        parser.add_argument("--commodity", help="Use when the CSV has no Commodity column")

    def handle(self, *args, **o):
        path = Path(o["path"])
        if not path.exists():
            raise CommandError(f"{path} not found")
        stats, upserter, batch, saved = CleanStats(), Upserter(source="csv"), [], 0
        with path.open(newline="", encoding="utf-8-sig") as fh:
            reader = csv.DictReader(fh)
            colmap = {}
            for h in reader.fieldnames or []:
                n = _norm(h)
                for key, names in ALIASES.items():
                    if n in names or (key.endswith("price") and n.startswith(key.replace("_", " "))):
                        colmap.setdefault(key, h)
            missing = {"market", "arrival_date", "modal_price"} - colmap.keys()
            if missing:
                raise CommandError(f"CSV is missing columns: {missing}. Found: {reader.fieldnames}")
            for raw in reader:
                rec = {k: raw.get(h) for k, h in colmap.items()}
                rec.setdefault("state", o["state"])
                rec.setdefault("commodity", o["commodity"])
                if not rec.get("district"):
                    rec["district"] = rec.get("market")
                stats.fetched += 1
                r = normalise(rec, stats)
                if r:
                    batch.append(r)
                if len(batch) >= 2000:
                    saved += upserter.save(batch)
                    batch = []
            saved += upserter.save(batch)
        daily.rebuild(upserter.min_date, upserter.max_date)
        self.stdout.write(self.style.SUCCESS(f"Read {stats.fetched}, saved {saved}, skipped {stats.skipped} {stats.reasons}"))
