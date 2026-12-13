from django.core.management import call_command
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Daily job: fetch prices -> geocode new mandis -> check alerts -> prune old rows -> refresh forecasts."

    def add_arguments(self, parser):
        parser.add_argument("--state", help="Limit fetch to one state")
        parser.add_argument("--skip-forecast", action="store_true")

    def handle(self, *args, **o):
        call_command("fetch_prices", state=o["state"])
        call_command("geocode_mandis", limit=150)
        call_command("check_alerts")
        call_command("prune_prices")
        if not o["skip_forecast"]:
            call_command("train_forecasts", top=50)
