"""python manage.py check_chain: are the chain settings right for the deployed contract? (UC008)

Read-only: sends no transaction, costs no gas, prints no key.
"""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from coldchain.chain import ChainNotConfigured, SealContract
from coldchain.chain_check import check_contract


class Command(BaseCommand):
    help = "Check SEPOLIA_RPC_URL, SEAL_CONTRACT_ADDRESS and SEALER_PRIVATE_KEY against the contract."

    def handle(self, *args, **options):
        try:
            sc = SealContract.reader_from_settings()
        except ChainNotConfigured as error:
            raise CommandError(str(error)) from error
        if settings.SEALER_PRIVATE_KEY:
            try:
                sc = SealContract(sc.w3, sc.address, settings.SEALER_PRIVATE_KEY, settings.CHAIN_ID)
            except Exception as error:  # noqa: BLE001 - never echo the key or the library's message about it
                raise CommandError("SEALER_PRIVATE_KEY isn't a valid private key") from None
        try:
            results = check_contract(sc, settings.CHAIN_ID)
        except Exception as error:  # noqa: BLE001
            raise CommandError(f"couldn't reach the network at SEPOLIA_RPC_URL ({type(error).__name__})") from None

        for r in results:
            mark = "OK  " if r.ok else ("WARN" if r.warning else "FAIL")
            self.stdout.write(f"{mark} {r.text}")
        if any(not r.ok and not r.warning for r in results):
            raise CommandError("Not ready to seal. Fix the FAIL lines above.")
        self.stdout.write(self.style.SUCCESS("Ready to seal."))
