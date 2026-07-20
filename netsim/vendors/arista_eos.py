"""Arista EOS personality.

EOS is IOS-like in syntax, so this personality reuses the Cisco command
tree and overrides the parts where Arista differs: interface naming
(Ethernet1, Management1), show version output, Linux-style ping, and a
few EOS-specific commands.
"""

from __future__ import annotations

from ..engine import Session
from .base import HardwareProfile
from .cisco_ios import CiscoIOS

IF_PREFIXES = ("Ethernet", "Management", "Loopback", "Vlan", "Port-Channel")


class AristaEOS(CiscoIOS):
    name = "arista_eos"
    display_name = "Arista EOS"

    profiles = {
        "veos": HardwareProfile(
            key="veos", model="vEOS-lab",
            interfaces=("Ethernet1", "Ethernet2", "Ethernet3", "Management1"),
            versions=("4.30.4M", "4.28.10.1M", "4.32.2F"),
            aliases=("veos-lab",),
            extra={"switch": "yes",
                   "pid": "vEOS-lab", "sn": "SIM00EOS0001",
                   "descr": "Arista vEOS-lab"}),
    }
    default_profile = "veos"

    def _l2_error(self, session: Session) -> None:
        session.write("% IP address cannot be assigned to a switched interface")

    def banner(self) -> str:
        return ""

    def register_commands(self) -> None:
        super().register_commands()
        add = self.engine.add
        add("show hostname", self.cmd_show_hostname, "Show hostname and FQDN",
            ["exec", "priv"])
        add("show ip route summary", self.cmd_show_route_summary,
            "Summary of all routes", ["exec", "priv"])
        add("write", self.cmd_write, "Copy running-config to startup-config", ["priv"])

    def _resolve_ifname(self, session: Session, raw: str):
        from .ifnames import expand
        full = expand(raw, IF_PREFIXES)
        if full is None:
            self.error_invalid(session, raw, 0)
            return None
        return full

    # -- EOS-specific output ---------------------------------------------

    def cmd_show_version(self, session: Session, args) -> None:
        d = self.device
        session.write_block(f"""\
Arista {self.model}
Hardware version:
Serial number: SIM{abs(hash(d.hostname)) % 100000000:08d}
Hardware MAC address: 001c.7300.0001
System MAC address: 001c.7300.0001

Software image version: {self.version}
Architecture: x86_64
Internal build version: {self.version}-33562005.4304M
Internal build ID: 2babf355-59b8-4e60-be3a-8e0169d40d15
Image format version: 3.0
Image optimization: Sandbox-4GB

Uptime: {d.uptime_text()}
Total memory: 3958140 kB
Free memory: 2578492 kB
""")

    def cmd_show_hostname(self, session: Session, args) -> None:
        d = self.device
        fqdn = f"{d.hostname}.{d.domain_name}" if d.domain_name else d.hostname
        session.write(f"Hostname: {d.hostname}")
        session.write(f"FQDN:     {fqdn}")

    def cmd_show_route_summary(self, session: Session, args) -> None:
        connected = len([i for i in self.device.interfaces.values()
                         if i.oper_up and i.network() is not None])
        session.write("Route Source            Number of Routes")
        session.write(f"{'connected':<24}{connected}")
        session.write(f"{'static':<24}{len(self.device.static_routes)}")

    # EOS ping is Linux ping underneath.
    def cmd_ping(self, session: Session, args) -> None:
        target = args["target"]
        ok = self.ping_reachable(target)
        session.write(f"PING {target} ({target}) 72(100) bytes of data.")
        if ok:
            for seq in range(1, 6):
                session.write(f"80 bytes from {target}: icmp_seq={seq} ttl=64 time=0.1{seq} ms")
            session.write("")
            session.write(f"--- {target} ping statistics ---")
            session.write("5 packets transmitted, 5 received, 0% packet loss, time 4ms")
            session.write("rtt min/avg/max/mdev = 0.11/0.13/0.15/0.01 ms")
        else:
            session.write("")
            session.write(f"--- {target} ping statistics ---")
            session.write("5 packets transmitted, 0 received, 100% packet loss, time 4008ms")

    def cmd_write(self, session: Session, args) -> None:
        session.write("Copy completed successfully.")
