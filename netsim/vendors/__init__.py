"""Vendor personality registry."""

from __future__ import annotations

from typing import Dict, Type

from .base import Personality
from .cisco_ios import CiscoIOS
from .cisco_nxos import CiscoNXOS
from .juniper_junos import JuniperJunos
from .arista_eos import AristaEOS
from .huawei_vrp import HuaweiVRP
from .fortios import FortiOS

VENDORS: Dict[str, Type[Personality]] = {
    CiscoIOS.name: CiscoIOS,
    CiscoNXOS.name: CiscoNXOS,
    JuniperJunos.name: JuniperJunos,
    AristaEOS.name: AristaEOS,
    HuaweiVRP.name: HuaweiVRP,
    FortiOS.name: FortiOS,
}

ALIASES = {
    "cisco": CiscoIOS.name,
    "ios": CiscoIOS.name,
    "nxos": CiscoNXOS.name,
    "nexus": CiscoNXOS.name,
    "nx_os": CiscoNXOS.name,
    "juniper": JuniperJunos.name,
    "junos": JuniperJunos.name,
    "arista": AristaEOS.name,
    "eos": AristaEOS.name,
    "huawei": HuaweiVRP.name,
    "vrp": HuaweiVRP.name,
    "fortinet": FortiOS.name,
    "fortigate": FortiOS.name,
    "forti": FortiOS.name,
}


def resolve_vendor(name: str) -> Type[Personality]:
    key = name.lower().replace("-", "_")
    key = ALIASES.get(key, key)
    if key not in VENDORS:
        known = ", ".join(sorted(VENDORS))
        raise KeyError(f"unknown vendor {name!r} (known: {known})")
    return VENDORS[key]
