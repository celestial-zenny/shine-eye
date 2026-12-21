"""The warning printed by commands that open suspect sites or call RDAP/WHOIS.

These commands still work: a reviewer needs them on a laptop. During judging and election week the
deployed bot runs with SHINEEYE_LIVE_FETCH=0, and these commands say so before they connect, unless
the person running them passes --live to show they mean it.
"""

from __future__ import annotations

import sys

WARNING = ("warning: {what} connects to {where}. ShineEye's deployed services run with "
           "SHINEEYE_LIVE_FETCH=0; pass --live to confirm you mean to do this from here.")


def add_live_flag(parser) -> None:
    parser.add_argument("--live", action="store_true",
                        help="confirm that this command may open the suspect site or call RDAP/WHOIS (no warning)")


def warn_unless_live(live: bool, what: str, where: str) -> bool:
    """Print the warning to stderr unless ``live``. True if it was printed."""
    if live:
        return False
    print(WARNING.format(what=what, where=where), file=sys.stderr)
    return True
