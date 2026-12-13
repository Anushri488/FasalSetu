from django.core.management.base import BaseCommand

from market.services.alerts import check_alerts


class Command(BaseCommand):
    help = "Evaluate active price alerts and create notifications."

    def handle(self, *args, **o):
        self.stdout.write(self.style.SUCCESS(f"{check_alerts()} notifications created"))
