"""Multi-device topologies loaded from a JSON file.

Format::

    {
      "devices": [
        {"name": "R1", "vendor": "cisco_ios", "port": 2001,
         "interfaces": {"GigabitEthernet0/0": {"ip": "10.0.12.1/24"}}},
        {"name": "R2", "vendor": "juniper_junos", "port": 2002,
         "interfaces": {"ge-0/0/0": {"ip": "10.0.12.2/24"}}}
      ],
      "links": [["R1:GigabitEthernet0/0", "R2:ge-0/0/0"]]
    }

Ping between devices succeeds when the target address belongs to a
device in the same connected component of the link graph (walking only
links whose endpoint interfaces are up).
"""

from __future__ import annotations

import json
from typing import Dict, List, Optional, Set, Tuple

from .state import DeviceState
from .vendors import resolve_vendor
from .vendors.base import Personality


class SimDevice:
    def __init__(self, state: DeviceState, personality: Personality,
                 port: Optional[int]):
        self.state = state
        self.personality = personality
        self.port = port

    @property
    def name(self) -> str:
        return self.state.hostname


class Topology:
    def __init__(self):
        self.devices: Dict[str, SimDevice] = {}
        # links as pairs of (device_name, interface_name)
        self.links: List[Tuple[Tuple[str, str], Tuple[str, str]]] = []

    # -- construction -----------------------------------------------------

    def add_device(self, name: str, vendor: str,
                   port: Optional[int] = None,
                   interfaces: Optional[dict] = None,
                   model: Optional[str] = None,
                   os_version: Optional[str] = None) -> SimDevice:
        cls = resolve_vendor(vendor)
        state = DeviceState(hostname=name, vendor=cls.name)
        personality = cls(state, model=model, os_version=os_version)
        if interfaces:
            for ifname, conf in interfaces.items():
                iface = state.get_interface(ifname, create=True)
                if conf.get("ip"):
                    ip, plen = conf["ip"].split("/")
                    iface.set_address(ip, int(plen))
                    # An addressed port in the topology is a routed port,
                    # even on platforms whose ports default to L2.
                    iface.switchport = False
                if conf.get("description"):
                    iface.description = conf["description"]
                if conf.get("shutdown"):
                    iface.admin_up = False
        state.topology = self
        dev = SimDevice(state, personality, port)
        self.devices[name] = dev
        return dev

    def add_link(self, end_a: str, end_b: str) -> None:
        self.links.append((self._parse_end(end_a), self._parse_end(end_b)))

    def _parse_end(self, end: str) -> Tuple[str, str]:
        if ":" not in end:
            raise ValueError(f"link endpoint {end!r} must be 'device:interface'")
        dev, ifname = end.split(":", 1)
        if dev not in self.devices:
            raise ValueError(f"link references unknown device {dev!r}")
        if self.devices[dev].state.get_interface(ifname) is None:
            raise ValueError(f"link references unknown interface {end!r}")
        return (dev, ifname)

    @classmethod
    def from_file(cls, path: str) -> "Topology":
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return cls.from_dict(data)

    @classmethod
    def from_dict(cls, data: dict) -> "Topology":
        topo = cls()
        for dev in data.get("devices", []):
            topo.add_device(dev["name"], dev["vendor"],
                            port=dev.get("port"),
                            interfaces=dev.get("interfaces"),
                            model=dev.get("model"),
                            os_version=dev.get("os_version"))
        for link in data.get("links", []):
            topo.add_link(link[0], link[1])
        return topo

    # -- reachability -----------------------------------------------------

    def _link_up(self, end_a: Tuple[str, str], end_b: Tuple[str, str]) -> bool:
        for dev_name, ifname in (end_a, end_b):
            iface = self.devices[dev_name].state.get_interface(ifname)
            if iface is None or not iface.oper_up:
                return False
        return True

    def _component(self, start: str) -> Set[str]:
        seen = {start}
        queue = [start]
        while queue:
            cur = queue.pop()
            for end_a, end_b in self.links:
                if not self._link_up(end_a, end_b):
                    continue
                pair = {end_a[0], end_b[0]}
                if cur in pair:
                    other = (pair - {cur}).pop() if len(pair) == 2 else cur
                    if other not in seen:
                        seen.add(other)
                        queue.append(other)
        return seen

    def _name_of(self, state: DeviceState) -> Optional[str]:
        for name, dev in self.devices.items():
            if dev.state is state:
                return name
        return None

    def reachable(self, source: DeviceState, ip: str) -> bool:
        src_name = self._name_of(source)
        if src_name is None:
            return False
        for name in self._component(src_name):
            if self.devices[name].state.owns_ip(ip):
                return True
        return False
