"""python manage.py seed_demo: the STP test data for the operator dashboard (TC022.1, TC022.2).

With --no-readings it creates only the companies, logins and products, for a demo database that
holds nothing but real data: the imported files' readings and the real daily seals.
"""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from coldchain.demo import DEMO_PASSWORD, create_demo_data


class Command(BaseCommand):
    help = (
        "Creates the demo companies, logins and records for the operator dashboard test cases "
        "(TC022.1 and TC022.2). Runs only when DEBUG is on. Safe to run again."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--password",
            default=DEMO_PASSWORD,
            help=f"Password for the demo logins (default: {DEMO_PASSWORD}).",
        )
        parser.add_argument(
            "--no-readings",
            action="store_true",
            help="Create only the companies, logins and products: no loggers, readings or seal. "
            "Import a file to fill the dashboard.",
        )

    def handle(self, *args, **options):
        # The demo logins have a known password, so never create them on a live server.
        if not settings.DEBUG:
            raise CommandError(
                "seed_demo only runs when DEBUG is on, because it creates logins with a known "
                "password. Set DEBUG=True in your local .env file."
            )

        password = options["password"]
        with_readings = not options["no_readings"]
        result = create_demo_data(password, with_readings=with_readings)

        if not with_readings:
            self.stdout.write(
                "Added the companies, logins and products only, with no readings. "
                "Import a file on the Import records page to fill the dashboard."
            )
        elif result.records_added:
            self.stdout.write(
                f"Added {result.records_added} ColdLink records: 228 saved on 01/03/2027 and sealed, "
                "and 216 saved on 02/03/2027, pending seal."
            )
        else:
            self.stdout.write("ColdLink already had records, so none were added.")

        self.stdout.write("\nLog in on the app's Log in page as one of these:")
        for username, role, company in result.logins:
            self.stdout.write(f"  {username:<20} {role:<12} {company}")
        self.stdout.write(f"Password for all of them: {password}")
        address = "http://localhost:3000" if not with_readings else "http://localhost:3000/dashboard?date=2027-03-02"
        self.stdout.write(self.style.SUCCESS(f"\nThen open {address}"))
