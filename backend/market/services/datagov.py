"""Fetch mandi prices from the data.gov.in OGD API (sourced from AGMARKNET) and
upsert them into the database.

Two resources are supported:

* "Current Daily Price of Various Commodities from Various Markets (Mandi)"
  (DATA_GOV_IN_RESOURCE_ID) - today's reported prices only. Run it daily so a
  history builds up in our own database.
* "Variety-wise Daily Market Prices Data of Commodity"
  (DATA_GOV_IN_HISTORY_RESOURCE_ID) - filterable by arrival date, used to
  backfill history for forecasting.

The two resources name their fields differently (`state` vs `State`), so every
record is normalised to lowercase keys before use.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

import requests
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from market.models import Crop, District, IngestionLog, Mandi, MandiPrice, State
from market.reference import guess_category
from market.services import clean, daily

log = logging.getLogger(__name__)

API_BASE = "https://api.data.gov.in/resource/"
PAGE_SIZE = 1000


class DataGovError(RuntimeError):
    pass


def _clean_name(value) -> str:
    return " ".join(str(value or "").split()).strip()


def _parse_date(value) -> date | None:
    value = _clean_name(value)
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%SZ"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return None


def _parse_price(value) -> Decimal | None:
    try:
        d = Decimal(str(value).replace(",", "").strip())
    except (InvalidOperation, ValueError):
        return None
    return d if d > 0 else None


@dataclass
class NormalisedRecord:
    state: str
    district: str
    market: str
    commodity: str
    variety: str
    grade: str
    date: date
    min_price: Decimal
    max_price: Decimal
    modal_price: Decimal
    arrival_qty: Decimal | None = None


@dataclass
class CleanStats:
    fetched: int = 0
    skipped: int = 0
    reasons: dict = field(default_factory=dict)

    def skip(self, reason):
        self.skipped += 1
        self.reasons[reason] = self.reasons.get(reason, 0) + 1

    def note(self, reason):
        """Count a fix-up on a row that is still kept."""
        self.reasons[reason] = self.reasons.get(reason, 0) + 1


def normalise(raw: dict, stats: CleanStats) -> NormalisedRecord | None:
    """Validate and clean one API record. Returns None for unusable rows."""
    r = {k.lower(): v for k, v in raw.items()}
    state, district, market = _clean_name(r.get("state")), _clean_name(r.get("district")), _clean_name(r.get("market"))
    commodity = _clean_name(r.get("commodity"))
    if not (state and district and market and commodity):
        stats.skip("missing_location_or_commodity")
        return None
    d = _parse_date(r.get("arrival_date"))
    if not d:
        stats.skip("bad_date")
        return None
    if d > timezone.localdate():
        stats.skip("future_date")
        return None
    mn, mx, md = _parse_price(r.get("min_price")), _parse_price(r.get("max_price")), _parse_price(r.get("modal_price"))
    if md is None:
        stats.skip("no_modal_price")
        return None
    mn = mn or md
    mx = mx or md
    if mn > mx:
        mn, mx = mx, mn
    # Modal outside the min-max band usually means a data entry error in one field.
    if not (mn <= md <= mx):
        if md > mx * 3 or md * 3 < mn:
            stats.skip("modal_outside_range")
            return None
        mn, mx = min(mn, md), max(mx, md)
    if md > Decimal("1000000"):
        stats.skip("implausible_price")
        return None
    cmn, cmx = clean.clamp_range(mn, mx, md)
    if (cmn, cmx) != (mn, mx):
        stats.note("range_clamped")
        mn, mx = cmn.quantize(Decimal("0.01")), cmx.quantize(Decimal("0.01"))
    arrival = _parse_price(r.get("arrivals_in_qtl") or r.get("arrival") or r.get("arrivals"))
    return NormalisedRecord(
        state=state.title() if state.isupper() else state,
        district=district,
        market=market,
        commodity=commodity,
        variety=_clean_name(r.get("variety"))[:120],
        grade=_clean_name(r.get("grade"))[:60],
        date=d,
        min_price=mn,
        max_price=mx,
        modal_price=md,
        arrival_qty=arrival,
    )


class DataGovClient:
    def __init__(self, api_key: str | None = None, timeout: int = 45):
        self.api_key = api_key or settings.DATA_GOV_IN_API_KEY
        if not self.api_key:
            raise DataGovError(
                "DATA_GOV_IN_API_KEY is not set. Get a free key from https://data.gov.in "
                "(My Account -> API key) and add it to backend/.env"
            )
        self.timeout = timeout
        self.session = requests.Session()
        # data.gov.in silently stalls requests that carry the default
        # "python-requests/x.y" User-Agent, so always send our own.
        self.session.headers.update({"User-Agent": "FasalSetu/1.0 (mandi price ingestion)", "Accept": "application/json"})

    def _get(self, resource_id: str, params: dict) -> dict:
        url = API_BASE + resource_id
        q = {"api-key": self.api_key, "format": "json", **params}
        last_exc = None
        for attempt in range(4):
            try:
                resp = self.session.get(url, params=q, timeout=self.timeout)
                if resp.status_code in (429, 502, 503, 504):
                    raise requests.HTTPError(f"HTTP {resp.status_code}")
                resp.raise_for_status()
                data = resp.json()
                if isinstance(data, dict) and data.get("status") == "error":
                    raise DataGovError(data.get("message") or "data.gov.in returned an error")
                return data
            except (requests.RequestException, ValueError) as exc:
                last_exc = exc
                time.sleep(2 ** attempt)
        raise DataGovError(f"data.gov.in request failed: {last_exc}")

    def iter_records(self, resource_id: str, filters: dict | None = None, max_records: int | None = None):
        """Yield raw records page by page.

        data.gov.in has used both `filters[state]` and `filters[state.keyword]`
        styles over time, so if the plain style yields nothing we retry with
        `.keyword`.
        """
        filters = {k: v for k, v in (filters or {}).items() if v}
        styles = ["{}", "{}.keyword"] if filters else ["{}"]
        for style in styles:
            offset, yielded = 0, 0
            while True:
                params = {"offset": offset, "limit": min(PAGE_SIZE, max_records or PAGE_SIZE)}
                for k, v in filters.items():
                    params[f"filters[{style.format(k)}]"] = v
                data = self._get(resource_id, params)
                records = data.get("records") or []
                for rec in records:
                    yield rec
                    yielded += 1
                    if max_records and yielded >= max_records:
                        return
                total = int(data.get("total") or 0)
                offset += len(records)
                if not records or offset >= total:
                    break
            if yielded:
                return


class Upserter:
    """Resolves names to rows with in-memory caches and bulk-upserts prices."""

    def __init__(self, source="datagov"):
        self.source = source
        self.min_date = None  # range of dates written, for the DailyPrice rebuild
        self.max_date = None
        self.states = {s.name.lower(): s for s in State.objects.all()}
        self.districts = {(d.state_id, d.name.lower()): d for d in District.objects.all()}
        self.mandis = {(m.district_id, m.name.lower()): m for m in Mandi.objects.all()}
        self.crops = {c.name.lower(): c for c in Crop.objects.all()}

    def _state(self, name):
        key = name.lower()
        if key not in self.states:
            self.states[key], _ = State.objects.get_or_create(name=name)
        return self.states[key]

    def _district(self, state, name):
        key = (state.id, name.lower())
        if key not in self.districts:
            self.districts[key], _ = District.objects.get_or_create(state=state, name=name)
        return self.districts[key]

    def _mandi(self, district, name):
        key = (district.id, name.lower())
        if key not in self.mandis:
            self.mandis[key], _ = Mandi.objects.get_or_create(district=district, name=name)
        return self.mandis[key]

    def _crop(self, name):
        key = name.lower()
        if key not in self.crops:
            self.crops[key], _ = Crop.objects.get_or_create(name=name, defaults={"category": guess_category(name)})
        return self.crops[key]

    def save(self, records: list[NormalisedRecord]) -> int:
        objs = {}
        for r in records:
            state = self._state(r.state)
            mandi = self._mandi(self._district(state, r.district), r.market)
            crop = self._crop(r.commodity)
            key = (mandi.id, crop.id, r.variety, r.grade, r.date)
            objs[key] = MandiPrice(  # last one wins -> in-batch duplicate removal
                mandi=mandi, crop=crop, variety=r.variety, grade=r.grade, date=r.date,
                min_price=r.min_price, max_price=r.max_price, modal_price=r.modal_price,
                arrival_qty=r.arrival_qty, source=self.source,
            )
        if not objs:
            return 0
        dates = [k[4] for k in objs]
        self.min_date = min([d for d in (self.min_date, min(dates)) if d])
        self.max_date = max([d for d in (self.max_date, max(dates)) if d])
        with transaction.atomic():
            MandiPrice.objects.bulk_create(
                list(objs.values()),
                batch_size=1000,
                update_conflicts=True,
                unique_fields=["mandi", "crop", "variety", "grade", "date"],
                update_fields=["min_price", "max_price", "modal_price", "arrival_qty", "source", "fetched_at"],
            )
        return len(objs)


def ingest(
    *, resource_id: str, filters: dict | None = None, max_records: int | None = None, label="datagov", stdout=None
) -> IngestionLog:
    log_row = IngestionLog.objects.create(source=label, params={"resource": resource_id, **(filters or {})})
    stats = CleanStats()
    upserter = Upserter(source="datagov")
    batch, saved = [], 0
    try:
        client = DataGovClient()
        for raw in client.iter_records(resource_id, filters, max_records=max_records):
            stats.fetched += 1
            rec = normalise(raw, stats)
            if rec:
                batch.append(rec)
            if len(batch) >= 2000:
                saved += upserter.save(batch)
                batch = []
                if stdout:
                    stdout.write(f"  ... {stats.fetched} fetched, {saved} saved")
        saved += upserter.save(batch)
        daily.rebuild(upserter.min_date, upserter.max_date)
        daily.data_date(fresh=True)
        log_row.status = "ok"
    except Exception as exc:  # recorded for the admin, then re-raised
        log_row.status = "error"
        log_row.error = str(exc)[:4000]
        raise
    finally:
        log_row.fetched, log_row.updated, log_row.skipped = stats.fetched, saved, stats.skipped
        log_row.params = {**log_row.params, "skip_reasons": stats.reasons}
        log_row.finished_at = timezone.now()
        log_row.save()
    return log_row
