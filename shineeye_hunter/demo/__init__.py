"""`shineeye demo`: the whole pipeline, offline, on fabricated sites.

Synthetic certificate feed -> domain scoring -> page scans with clone detection
-> campaign grouping -> WhatsApp bot replies -> human review -> takedown pack.

Every website in the demo is a fabricated page in ``sites/`` and is served
from those files inside the browser; Chromium runs with every host name
unresolvable, and Python sockets are switched off for the whole run, so no
request can reach any real system. RDAP/WHOIS answers are fabricated too
(documentation IP ranges, "fabricated" registrar names).
"""

from pathlib import Path

DEMO_DIR = Path(__file__).parent
SITES = DEMO_DIR / "sites"
FEED = DEMO_DIR / "data" / "cert_feed.txt"
MESSAGES = DEMO_DIR / "data" / "messages.yaml"
REFERENCE_URL = "https://reference.shineeye-demo.invalid/"

__all__ = ["DEMO_DIR", "FEED", "MESSAGES", "REFERENCE_URL", "SITES"]
