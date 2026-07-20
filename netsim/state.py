"""Vendor-neutral device state shared by all CLI personalities."""

from __future__ import annotations

import ipaddress
import random
import re
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional


def _random_mac() -> str:
    octets = [0x02, 0x00, 0x00] + [random.randint(0, 255) for _ in range(3)]
    return ":".join(f"{o:02x}" for o in octets)


def parse_area(text: str) -> int:
    """OSPF area in either notation ("0" / "0.0.0.0") -> integer."""
    if "." in text:
        return int(ipaddress.ip_address(text))
    return int(text)


def area_to_dotted(area: int) -> str:
    return str(ipaddress.ip_address(area))


def wildcard_to_prefixlen(wildcard: str) -> int:
    """Inverse-mask wildcard ("0.0.0.255") -> prefix length (24)."""
    octets = wildcard.split(".")
    if len(octets) != 4:
        raise ValueError(wildcard)
    mask = ".".join(str(255 - int(o)) for o in octets)
    return ipaddress.ip_network(f"0.0.0.0/{mask}").prefixlen


@dataclass
class Interface:
    name: str
    ip: Optional[str] = None          # dotted address, e.g. "10.0.0.1"
    prefixlen: Optional[int] = None   # e.g. 24
    admin_up: bool = True
    description: str = ""
    mac: str = field(default_factory=_random_mac)
    mtu: int = 1500
    speed_mbps: int = 1000
    rx_packets: int = field(default_factory=lambda: random.randint(1000, 200000))
    tx_packets: int = field(default_factory=lambda: random.randint(1000, 200000))
    # L2/L3 role on switch platforms.  None = platform default (L2 on
    # switches, routed on routers); True = forced switchport; False =
    # routed port ("no switchport").
    switchport: Optional[bool] = None
    mode: str = "access"              # "access" | "trunk"
    access_vlan: int = 1
    trunk_allowed: str = "1-4094"
    # BFD enabled on this interface (sessions form when both link ends
    # have it enabled).
    bfd: bool = False

    @property
    def oper_up(self) -> bool:
        return self.admin_up

    @property
    def netmask(self) -> Optional[str]:
        if self.prefixlen is None:
            return None
        return str(ipaddress.ip_network(f"0.0.0.0/{self.prefixlen}").netmask)

    @property
    def cidr(self) -> Optional[str]:
        if self.ip is None or self.prefixlen is None:
            return None
        return f"{self.ip}/{self.prefixlen}"

    def network(self) -> Optional[ipaddress.IPv4Network]:
        if self.ip is None or self.prefixlen is None:
            return None
        return ipaddress.ip_interface(f"{self.ip}/{self.prefixlen}").network

    def set_address(self, ip: str, prefixlen: int) -> None:
        ipaddress.ip_address(ip)  # validate
        self.ip = ip
        self.prefixlen = int(prefixlen)

    def clear_address(self) -> None:
        self.ip = None
        self.prefixlen = None


@dataclass
class StaticRoute:
    network: str      # e.g. "192.168.10.0/24"
    next_hop: str     # e.g. "10.0.0.2"


class DeviceState:
    """Mutable state of one simulated device.

    The state is deliberately vendor-neutral; each personality renders it
    in that vendor's own output format.
    """

    def __init__(self, hostname: str, vendor: str):
        self.hostname = hostname
        self.vendor = vendor
        self.interfaces: Dict[str, Interface] = {}
        self.vlans: Dict[int, str] = {1: "default"}
        self.static_routes: List[StaticRoute] = []
        self.domain_name: str = ""
        # Routing protocol state, vendor-neutral.  "areas" maps interface
        # name -> integer OSPF area; "neighbors" maps peer IP -> remote AS.
        self.ospf: Dict[str, object] = {"process": None, "router_id": None,
                                        "areas": {}}
        self.bgp: Dict[str, object] = {"asn": None, "router_id": None,
                                       "neighbors": {}}
        self.boot_time: float = time.time()
        # Vendor-specific state (e.g. Junos security zones) keyed by the
        # personality that owns it; kept here so config models that
        # snapshot/restore device state can include it.
        self.extras: Dict[str, object] = {}
        # Set by Topology when the device participates in one.
        self.topology = None

    # -- interfaces -------------------------------------------------------

    def get_interface(self, name: str, create: bool = False) -> Optional[Interface]:
        if name in self.interfaces:
            return self.interfaces[name]
        for ifname, iface in self.interfaces.items():
            if ifname.lower() == name.lower():
                return iface
        if create:
            iface = Interface(name=name)
            self.interfaces[name] = iface
            return iface
        return None

    def sorted_interfaces(self) -> List[Interface]:
        def natural(name: str):
            return [int(t) if t.isdigit() else t
                    for t in re.split(r"(\d+)", name)]
        return [self.interfaces[k] for k in sorted(self.interfaces, key=natural)]

    # -- routing / reachability ------------------------------------------

    def connected_networks(self) -> List[ipaddress.IPv4Network]:
        nets = []
        for iface in self.interfaces.values():
            if iface.oper_up and iface.network() is not None:
                nets.append(iface.network())
        return nets

    def owns_ip(self, ip: str) -> bool:
        return any(i.ip == ip and i.oper_up for i in self.interfaces.values())

    def can_reach(self, ip: str) -> bool:
        """True if a ping from this device to *ip* should succeed."""
        try:
            addr = ipaddress.ip_address(ip)
        except ValueError:
            return False
        if self.owns_ip(ip):
            return True
        if self.topology is not None:
            return self.topology.reachable(self, str(addr))
        # Standalone device: anything on a directly connected subnet
        # other than our own address is assumed absent.
        return False

    # -- routing protocol views ------------------------------------------

    def effective_router_id(self, proto: dict) -> str:
        """Explicit router-id, else highest loopback IP, else highest IP."""
        if proto.get("router_id"):
            return proto["router_id"]
        loopbacks = [i.ip for i in self.interfaces.values()
                     if i.ip and i.name.lower().startswith("lo")]
        candidates = loopbacks or [i.ip for i in self.interfaces.values() if i.ip]
        if not candidates:
            return "0.0.0.0"
        return max(candidates, key=lambda ip: int(ipaddress.ip_address(ip)))

    def ospf_neighbors(self) -> list:
        if self.topology is None:
            return []
        return self.topology.ospf_neighbors(self)

    def ospf_routes(self) -> list:
        if self.topology is None:
            return []
        return self.topology.ospf_routes(self)

    def bgp_neighbor_state(self, peer_ip: str, remote_as: int):
        if self.topology is None:
            return ("Active", 0)
        return self.topology.bgp_state(self, peer_ip, remote_as)

    def bfd_sessions(self) -> list:
        if self.topology is None:
            return []
        return self.topology.bfd_sessions(self)

    # -- misc -------------------------------------------------------------

    def uptime_seconds(self) -> int:
        return int(time.time() - self.boot_time)

    def uptime_text(self) -> str:
        secs = self.uptime_seconds()
        weeks, secs = divmod(secs, 7 * 86400)
        days, secs = divmod(secs, 86400)
        hours, secs = divmod(secs, 3600)
        minutes, _ = divmod(secs, 60)
        parts = []
        if weeks:
            parts.append(f"{weeks} week{'s' if weeks != 1 else ''}")
        if days:
            parts.append(f"{days} day{'s' if days != 1 else ''}")
        if hours:
            parts.append(f"{hours} hour{'s' if hours != 1 else ''}")
        parts.append(f"{minutes} minute{'s' if minutes != 1 else ''}")
        return ", ".join(parts)
