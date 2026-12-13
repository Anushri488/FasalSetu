from django.core.management import call_command
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = (
        "Daily job: fetch prices -> catch up missed days -> geocode new mandis -> "
        "check alerts -> prune old rows -> refresh forecasts.\n"
        "Note: data.gov.in refuses connections from outside India, so the fetch "
        "steps must run from an Indian IP (e.g. a laptop via Windows Task Scheduler)."
    )

    def add_arguments(self, parser):
        parser.add_argument("--state", help="Limit fetch to one state")
        parser.add_argument(
            "--catch-up-days", type=int, default=0,
            help="Also re-fetch the last N days from the history resource (fills days the job missed)",
        )
        parser.add_argument("--skip-fetch", action="store_true", help="Skip data.gov.in (for runners outside India)")
        parser.add_argument("--skip-geocode", action="store_true")
        parser.add_argument("--skip-forecast", action="store_true")

    def handle(self, *args, **o):
        if not o["skip_fetch"]:
            call_command("fetch_prices", state=o["state"])
            if o["catch_up_days"]:
                call_command("backfill_prices", days=o["catch_up_days"], state=o["state"])
        if not o["skip_geocode"]:
            call_command("geocode_mandis", limit=150)
        call_command("check_alerts")
        call_command("prune_prices")
        if not o["skip_forecast"]:
            call_command("train_forecasts", top=50)
