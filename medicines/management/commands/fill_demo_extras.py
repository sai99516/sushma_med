import os

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from medicines.demo_extras import demo_extras_state, describe_state, fill_demo_extras


class Command(BaseCommand):
    help = (
        "v3: fills ONLY the new demo fields (home delivery, minimum stock, expiry date) of [DEMO] "
        "pharmacies and their stock rows, and only where they are still empty. Deletes nothing. "
        "Safe to run again."
    )

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help="Only print what would be filled.")

    def handle(self, *args, **options):
        # Same guard as seed_data: on a production database (DEBUG=False) only on purpose.
        if not settings.DEBUG and os.environ.get('DEMO_SEED', '').strip().lower() != 'true':
            raise CommandError(
                "fill_demo_extras refuses to run when DEBUG is False unless DEMO_SEED=True "
                "(the online demo). It only touches [DEMO] pharmacies."
            )
        dry_run = options['dry_run']
        counts = fill_demo_extras(dry_run=dry_run)
        prefix = "[DRY RUN] would fill" if dry_run else "[OK] filled"
        self.stdout.write(self.style.SUCCESS(
            f"{prefix}: delivery for {counts['shops_delivery']} of {counts['demo_shops']} [DEMO] shops; "
            f"minimum stock on {counts['min_quantity']} and expiry date on {counts['expiry_date']} "
            f"of {counts['stock_rows']} stock rows ({counts['expired']} expired, "
            f"{counts['expiring_soon']} expiring within 30 days). Nothing was deleted."
        ))
        # A second run fills nothing; this line shows the values are there (filled earlier).
        self.stdout.write(self.style.SUCCESS(f"[OK] v3 demo fields now set: {describe_state(demo_extras_state())}."))
