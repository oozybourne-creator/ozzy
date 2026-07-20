"""Vendor personality registry."""

from __future__ import annotations

from typing import Dict, Type

from .base import Personality
from .cisco_ios import CiscoIOS
from .juniper_junos import JuniperJunos
from .arista_eos import AristaEOS
from .huawei_vrp import HuaweiVRP

VENDORS: Dict[str, Type[Personality]] = {
    CiscoIOS.name: CiscoIOS,
    JuniperJunos.name: JuniperJunos,
    AristaEOS.name: AristaEOS,
    HuaweiVRP.name: HuaweiVRP,
}

ALIASES = {
    "cisco": CiscoIOS.name,
    "ios": CiscoIOS.name,
    "juniper": JuniperJunos.name,
    "junos": JuniperJunos.name,
    "arista": AristaEOS.name,
    "eos": AristaEOS.name,
    "huawei": HuaweiVRP.name,
    "vrp": HuaweiVRP.name,
}


def resolve_vendor(name: str) -> Type[Personality]:
    key = name.lower().replace("-", "_")
    key = ALIASES.get(key, key)
    if key not in VENDORS:
        known = ", ".join(sorted(VENDORS))
        raise KeyError(f"unknown vendor {name!r} (known: {known})")
    return VENDORS[key]
