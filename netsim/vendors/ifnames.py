"""Interface-name abbreviation expansion (IOS-style: gi0/0 -> GigabitEthernet0/0)."""

from __future__ import annotations

import re
from typing import Optional, Sequence

_SPLIT = re.compile(r"^([A-Za-z\-]+)\s*([0-9/.:]*)$")


def expand(name: str, canonical_prefixes: Sequence[str]) -> Optional[str]:
    """Expand an abbreviated interface name against known canonical prefixes.

    Returns the canonical name, or None if the abbreviation matches no
    prefix or is ambiguous.
    """
    m = _SPLIT.match(name.strip())
    if not m:
        return None
    word, rest = m.group(1), m.group(2)
    matches = [p for p in canonical_prefixes
               if p.lower().startswith(word.lower())]
    if len(matches) != 1:
        exact = [p for p in canonical_prefixes if p.lower() == word.lower()]
        if len(exact) == 1:
            matches = exact
        else:
            return None
    return matches[0] + rest
