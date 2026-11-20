"""companyfacts.zip: every company's XBRL facts in one SEC file (~1.4 GB).

`federales fetch facts` downloads it only when the SEC has published a newer copy than
the local one (the SEC rebuilds it every night). The per-company cache of the screen
detects which companies changed through the CRC of each entry of the zip.
"""
from src.fetch.sec_http import download_if_newer
from src.screening.config.settings import settings


def run() -> bool:
    """True when a new companyfacts.zip was downloaded."""
    return download_if_newer(settings.SEC_FACTS_URL, settings.FACTS_ZIP_PATH)
