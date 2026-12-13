"""Copy data from the local SQLite database (backend/db.sqlite3) into the
database configured by DATABASE_URL, e.g. after moving to cloud PostgreSQL."""
import sqlite3
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone

from market.models import Crop, DailyPrice, District, Mandi, MandiPrice, State


class Command(BaseCommand):
    help = "Copy states, districts, mandis, crops and recent prices from local SQLite to DATABASE_URL."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=60)
        parser.add_argument("--source", default=str(Path(settings.BASE_DIR) / "db.sqlite3"))
        parser.add_argument(
            "--history-only", action="store_true",
            help="Only copy compact DailyPrice rows older than what the target already has",
        )

    def handle(self, *args, **o):
        if connection.vendor == "sqlite":
            raise CommandError("DATABASE_URL points to SQLite; set it to the target database first.")
        src = sqlite3.connect(o["source"])
        src.row_factory = sqlite3.Row
        q = lambda sql, *a: src.execute(sql, a).fetchall()  # noqa: E731
        if o["history_only"]:
            return self.copy_history(src, o["days"])

        with transaction.atomic():
            State.objects.bulk_create([State(id=r["id"], name=r["name"], name_hi=r["name_hi"]) for r in q("select * from market_state")], ignore_conflicts=True)
            District.objects.bulk_create(
                [District(id=r["id"], state_id=r["state_id"], name=r["name"], latitude=r["latitude"], longitude=r["longitude"]) for r in q("select * from market_district")],
                ignore_conflicts=True, batch_size=2000,
            )
            Mandi.objects.bulk_create(
                [Mandi(id=r["id"], district_id=r["district_id"], name=r["name"], latitude=r["latitude"], longitude=r["longitude"],
                       geo_precision=r["geo_precision"], geocode_attempted=bool(r["geocode_attempted"]), is_enam=bool(r["is_enam"]))
                 for r in q("select * from market_mandi")],
                ignore_conflicts=True, batch_size=2000,
            )
            for r in q("select * from market_crop"):
                Crop.objects.update_or_create(name=r["name"], defaults={"id": r["id"], "name_hi": r["name_hi"], "category": r["category"], "is_featured": bool(r["is_featured"])})
        self.stdout.write(f"Reference data copied: {State.objects.count()} states, {Mandi.objects.count()} mandis, {Crop.objects.count()} crops")

        crop_ids = {name: cid for cid, name in Crop.objects.values_list("id", "name")}
        src_crops = {r["id"]: r["name"] for r in q("select id, name from market_crop")}
        since = (timezone.localdate() - timedelta(days=o["days"])).isoformat()
        cur = src.execute("select * from market_mandiprice where date >= ? order by id", (since,))
        copied = 0
        while True:
            rows = cur.fetchmany(5000)
            if not rows:
                break
            MandiPrice.objects.bulk_create(
                [MandiPrice(mandi_id=r["mandi_id"], crop_id=crop_ids[src_crops[r["crop_id"]]], variety=r["variety"], grade=r["grade"],
                            date=r["date"], min_price=r["min_price"], max_price=r["max_price"], modal_price=r["modal_price"],
                            arrival_qty=r["arrival_qty"], source=r["source"]) for r in rows],
                ignore_conflicts=True,
            )
            copied += len(rows)
            if copied % 100000 < 5000:
                self.stdout.write(f"  {copied} price rows copied...")
        with connection.cursor() as c:  # move sequences past the copied ids
            for model in (State, District, Mandi, Crop):
                t = model._meta.db_table
                c.execute(f"select setval(pg_get_serial_sequence('{t}','id'), coalesce(max(id),1)) from {t}")
        self.stdout.write(self.style.SUCCESS(f"Done: {copied} price rows since {since}."))

    def copy_history(self, src, days):
        from django.db.models import Min

        crop_ids = {name: cid for cid, name in Crop.objects.values_list("id", "name")}
        src_crops = {r["id"]: r["name"] for r in src.execute("select id, name from market_crop")}
        mandis = set(Mandi.objects.values_list("id", flat=True))
        before = DailyPrice.objects.aggregate(d=Min("date"))["d"] or timezone.localdate()
        since = timezone.localdate() - timedelta(days=days)
        cur = src.execute(
            "select * from market_dailyprice where date >= ? and date < ? order by date", (since.isoformat(), before.isoformat())
        )
        copied = 0
        while rows := cur.fetchmany(5000):
            DailyPrice.objects.bulk_create(
                [DailyPrice(crop_id=crop_ids[src_crops[r["crop_id"]]], mandi_id=r["mandi_id"], date=r["date"],
                            modal=r["modal"], low=r["low"], high=r["high"])
                 for r in rows if r["mandi_id"] in mandis and src_crops.get(r["crop_id"]) in crop_ids],
                ignore_conflicts=True,
            )
            copied += len(rows)
        self.stdout.write(self.style.SUCCESS(f"Copied {copied} history rows ({since} -> {before}, exclusive)."))
