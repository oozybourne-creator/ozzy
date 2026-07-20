"""Cisco NX-OS (Nexus) personality.

NX-OS shares the IOS command style, so this personality extends the IOS
tree and overrides what differs on Nexus: login lands directly in
privileged EXEC, interface naming (Ethernet1/1, mgmt0), NX-OS error
wording ("% Invalid command at '^' marker."), NX-OS show outputs,
CIDR-style ``ip address``, Linux-style ping, and the ``feature`` model.
"""

from __future__ import annotations

import ipaddress
from typing import Set

from ..engine import Session
from .base import HardwareProfile
from .cisco_ios import CiscoIOS
from .ifnames import expand

IF_PREFIXES = ("Ethernet", "mgmt", "loopback", "port-channel", "Vlan")

AVAILABLE_FEATURES = ("bgp", "ospf", "eigrp", "interface-vlan", "hsrp",
                      "lacp", "vpc", "pim", "bfd")

_NXOS_VERSIONS = ("10.3(3)", "10.2(5)", "9.3(13)")


class CiscoNXOS(CiscoIOS):
    name = "cisco_nxos"
    display_name = "Cisco NX-OS"

    profiles = {
        "n9300v": HardwareProfile(
            key="n9300v", model="Nexus9000 C9300v",
            interfaces=("Ethernet1/1", "Ethernet1/2", "Ethernet1/3", "mgmt0"),
            versions=_NXOS_VERSIONS,
            aliases=("9300v", "nexus9300v"),
            extra={"cpu": "Intel(R) Xeon(R) Platinum CPU with 8154836 kB of memory.",
                   "switch": "yes",
                   "pid": "N9K-9000v", "sn": "9SIMNXOS00A",
                   "descr": "Nexus9000 9000v Chassis",
                   "mod_ports": "64",
                   "mod_type": "Nexus 9000v 64 port Ethernet Module"}),
        "n9200": HardwareProfile(
            key="n9200", model="Nexus9000 C9236C",
            interfaces=tuple(f"Ethernet1/{i}" for i in range(1, 37)) + ("mgmt0",),
            versions=_NXOS_VERSIONS,
            aliases=("nexus9200", "9236c", "n9k-c9236c", "9200"),
            extra={"cpu": "Intel(R) Xeon(R) CPU D-1528 @ 1.90GHz with "
                          "16400744 kB of memory.",
                   "switch": "yes",
                   "pid": "N9K-C9236C", "sn": "FDO0000B0BB",
                   "descr": "Nexus9000 C9236C Chassis",
                   "mod_ports": "36",
                   "mod_type": "36x40/100G QSFP28 Ethernet Module"}),
    }
    default_profile = "n9300v"

    def __init__(self, device, model=None, os_version=None):
        self.features: Set[str] = set()
        self.checkpoints = {}   # name -> device state snapshot
        super().__init__(device, model=model, os_version=os_version)

    # NX-OS logs straight into privileged EXEC.
    def initial_mode(self) -> str:
        return "priv"

    def banner(self) -> str:
        return ("User Access Verification\n"
                "Cisco NX-OS Software - for lab/simulation use\n")

    # -- errors (NX-OS wording) ------------------------------------------

    def error_invalid(self, session: Session, line: str, caret: int) -> None:
        pad = " " * (len(self.prompt(session)) + caret)
        session.write(pad + "^")
        session.write("% Invalid command at '^' marker.")
        session.write("")

    def error_incomplete(self, session: Session, line: str) -> None:
        session.write("% Incomplete command at '^' marker.")
        session.write("")

    # -- command registration --------------------------------------------

    def register_commands(self) -> None:
        super().register_commands()
        add = self.engine.add
        show_modes = ["exec", "priv"]
        add("show interface brief", self.cmd_show_int_brief, "Show brief info of interface", show_modes)
        add("show feature", self.cmd_show_feature, "Show feature information", show_modes)
        add("show switchname", self.cmd_show_switchname, "Show switch's name", show_modes)
        add("feature <feature>", self.cmd_feature, "Enable a feature", ["config"])
        add("no feature <feature>", self.cmd_no_feature, "Disable a feature", ["config"])
        add("switchname <name>", self.cmd_hostname, "Configure system's network name", ["config"])
        # NX-OS interface addressing is CIDR-style: ip address 10.0.0.1/24
        add("ip address <cidr>", self.cmd_ip_address_cidr, "Configure IP address (addr/prefix)", ["config-if"])
        add("show module", self.cmd_show_module, "Show module information", show_modes)
        add("show license usage", self.cmd_show_license_usage, "Show current license usage", show_modes)
        add("checkpoint <name>", self.cmd_checkpoint, "Create a configuration checkpoint", ["priv"])
        add("show checkpoint summary", self.cmd_show_checkpoints, "Summary of checkpoints", show_modes)
        add("rollback running-config checkpoint <name>", self.cmd_rollback, "Rollback to a checkpoint", ["priv"])
        # NX-OS syntax variants for routing/BFD
        add("ip router ospf <pid> area <area>", self.cmd_nx_if_ospf, "Assign interface to OSPF process/area", ["config-if"])
        add("show ip ospf neighbors", self.cmd_show_ospf_neighbor, "OSPF neighbor list", show_modes)
        add("show bgp ipv4 unicast summary", self.cmd_show_bgp_summary, "BGP summary", show_modes)

    def _resolve_ifname(self, session: Session, raw: str):
        full = expand(raw, IF_PREFIXES)
        if full is None:
            self.error_invalid(session, raw, 0)
            return None
        return full

    # -- NX-OS specific handlers -----------------------------------------

    def cmd_show_version(self, session: Session, args) -> None:
        d = self.device
        dotted = self.version.replace("(", ".").replace(")", "")
        # 9.x images are named nxos.*, 10.x+ images nxos64-cs.*
        image = (f"nxos64-cs.{dotted}.bin" if not self.version.startswith("9")
                 else f"nxos.{dotted}.bin")
        session.write_block(f"""\
Cisco Nexus Operating System (NX-OS) Software
TAC support: http://www.cisco.com/tac
Copyright (C) 2002-2023, Cisco and/or its affiliates.
All rights reserved.

Software
  BIOS: version
  NXOS: version {self.version}
  NXOS image file is: bootflash:///{image}
  NXOS compile time: 4/20/2023 12:00:00

Hardware
  cisco {self.model} Chassis
  {self.profile.extra['cpu']}
  Processor Board ID 9SIM00000A1

  Device name: {d.hostname}
  bootflash:    4287040 kB

Kernel uptime is {d.uptime_text()}

plugin
  Core Plugin, Ethernet Plugin

Active Package(s):
""")

    def cmd_show_int_brief(self, session: Session, args) -> None:
        line = "-" * 80
        session.write(line)
        session.write(f"{'Port':<14}{'VRF':<8}{'Status':<9}{'IP Address':<18}{'Speed':<9}MTU")
        session.write(line)
        for iface in self.device.sorted_interfaces():
            status = "up" if iface.oper_up else "down"
            ip = iface.cidr or "--"
            session.write(f"{iface.name:<14}{'--':<8}{status:<9}{ip:<18}{'1000':<9}{iface.mtu}")

    def cmd_show_ip_int_brief(self, session: Session, args) -> None:
        session.write('IP Interface Status for VRF "default"(1)')
        session.write(f"{'Interface':<21}{'IP Address':<16}Interface Status")
        for iface in self.device.sorted_interfaces():
            if not iface.ip:
                continue
            proto = "protocol-up" if iface.oper_up else "protocol-down"
            link = "link-up" if iface.oper_up else "link-down"
            admin = "admin-up" if iface.admin_up else "admin-down"
            session.write(f"{iface.name:<21}{iface.ip:<16}{proto}/{link}/{admin}")

    def cmd_show_switchname(self, session: Session, args) -> None:
        session.write(self.device.hostname)

    def _l2_error(self, session: Session) -> None:
        session.write("ERROR: IP addresses may not be configured on L2 links")

    # NX-OS gates routing/BFD commands behind their features.
    def _require_feature(self, session: Session, feature: str) -> bool:
        if feature not in self.features:
            self.error_invalid(session, feature, 0)
            return False
        return True

    def cmd_router_ospf(self, session: Session, args) -> None:
        if self._require_feature(session, "ospf"):
            super().cmd_router_ospf(session, args)

    def cmd_router_bgp(self, session: Session, args) -> None:
        if self._require_feature(session, "bgp"):
            super().cmd_router_bgp(session, args)

    def cmd_nx_if_ospf(self, session: Session, args) -> None:
        if self._require_feature(session, "ospf"):
            super().cmd_if_ospf(session, args)

    def cmd_bfd_interval(self, session: Session, args) -> None:
        if self._require_feature(session, "bfd"):
            super().cmd_bfd_interval(session, args)

    def cmd_reload(self, session: Session, args) -> None:
        session.write("This command will reboot the system. (y/n)?  [n]")

        def confirm(line: str) -> None:
            if line.strip().lower() not in ("y", "yes"):
                return
            import time as _time
            self.device.boot_time = _time.time()
            session.write("")
            session.write("%$ VDC-1 %$ %PLATFORM-2-PFM_SYSTEM_RESET: "
                          "Manual system restart from Command Line Interface")
            session.done = True
        session.pending_confirm = confirm

    def cmd_show_module(self, session: Session, args) -> None:
        ext = self.profile.extra
        session.write(f"{'Mod':<4}{'Ports':<7}{'Module-Type':<40}"
                      f"{'Model':<22}Status")
        session.write(f"{'-' * 3:<4}{'-' * 5:<7}{'-' * 38:<40}"
                      f"{'-' * 20:<22}{'-' * 9}")
        session.write(f"{'1':<4}{ext['mod_ports']:<7}{ext['mod_type']:<40}"
                      f"{ext['pid']:<22}active *")
        session.write("")
        session.write(f"{'Mod':<4}{'Sw':<24}{'Hw':<9}Slot")
        session.write(f"{'-' * 3:<4}{'-' * 22:<24}{'-' * 7:<9}{'-' * 4}")
        session.write(f"{'1':<4}{self.version:<24}{'1.0':<9}NA")

    def cmd_show_license_usage(self, session: Session, args) -> None:
        # LAN_ENTERPRISE covers routing protocol features on N9K.
        ent_used = bool(self.features & {"bgp", "ospf", "eigrp", "pim"})
        session.write(f"{'Feature':<30}{'Ins':<5}{'Lic':<6}{'Status':<7}"
                      f"{'Expiry Date':<12}Comments")
        session.write(f"{'':<35}{'Count':<6}")
        session.write("-" * 80)
        status = "In use" if ent_used else "Unused"
        session.write(f"{'LAN_ENTERPRISE_SERVICES_PKG':<30}{'No':<5}{'-':<6}"
                      f"{status:<7}{'':<12}-")
        session.write(f"{'NXOS_ESSENTIALS':<30}{'No':<5}{'-':<6}"
                      f"{'Unused':<7}{'':<12}-")
        session.write("-" * 80)

    # -- checkpoint / rollback -------------------------------------------

    def _snapshot_config(self) -> dict:
        d = self.device
        return {
            "hostname": d.hostname,
            "features": set(self.features),
            "vlans": dict(d.vlans),
            "ospf": {"process": d.ospf["process"],
                     "router_id": d.ospf["router_id"],
                     "areas": dict(d.ospf["areas"])},
            "bgp": {"asn": d.bgp["asn"], "router_id": d.bgp["router_id"],
                    "neighbors": dict(d.bgp["neighbors"])},
            "interfaces": {
                name: (i.ip, i.prefixlen, i.admin_up, i.description,
                       i.switchport, i.mode, i.access_vlan, i.bfd)
                for name, i in d.interfaces.items()
            },
        }

    def _restore_config(self, snap: dict) -> None:
        d = self.device
        d.hostname = snap["hostname"]
        self.features = set(snap["features"])
        d.vlans = dict(snap["vlans"])
        d.ospf = {"process": snap["ospf"]["process"],
                  "router_id": snap["ospf"]["router_id"],
                  "areas": dict(snap["ospf"]["areas"])}
        d.bgp = {"asn": snap["bgp"]["asn"],
                 "router_id": snap["bgp"]["router_id"],
                 "neighbors": dict(snap["bgp"]["neighbors"])}
        for name in list(d.interfaces):
            if name not in snap["interfaces"]:
                del d.interfaces[name]
        for name, (ip, plen, admin_up, descr, swport, mode, avlan, bfd) \
                in snap["interfaces"].items():
            iface = d.get_interface(name, create=True)
            if ip is not None:
                iface.set_address(ip, plen)
            else:
                iface.clear_address()
            iface.admin_up = admin_up
            iface.description = descr
            iface.switchport = swport
            iface.mode = mode
            iface.access_vlan = avlan
            iface.bfd = bfd

    def cmd_checkpoint(self, session: Session, args) -> None:
        self.checkpoints[args["name"]] = self._snapshot_config()
        session.write("............Done")

    def cmd_show_checkpoints(self, session: Session, args) -> None:
        if not self.checkpoints:
            session.write("No checkpoints found")
            return
        for i, name in enumerate(self.checkpoints, 1):
            session.write(f"{i}) {name}:")
            session.write("   Created by admin")
            session.write("   Description: None")
            session.write("")

    def cmd_rollback(self, session: Session, args) -> None:
        name = args["name"]
        if name not in self.checkpoints:
            session.write(f"ERROR: checkpoint {name} does not exist")
            return
        self._restore_config(self.checkpoints[name])
        session.write("Note: Applying config parallelly may fail Rollback verification")
        session.write("Collecting Running-Config")
        session.write("Generating Rollback Patch")
        session.write("Executing Rollback Patch")
        session.write("Generating Running-config for verification")
        session.write("Generating Patch for verification")
        session.write("Verification is Successful.")
        session.write("")
        session.write("Rollback completed successfully.")

    def cmd_feature(self, session: Session, args) -> None:
        feat = args["feature"].lower()
        if feat not in AVAILABLE_FEATURES:
            self.error_invalid(session, feat, 0)
            return
        self.features.add(feat)

    def cmd_no_feature(self, session: Session, args) -> None:
        self.features.discard(args["feature"].lower())

    def cmd_show_feature(self, session: Session, args) -> None:
        session.write(f"{'Feature Name':<22}{'Instance':<10}State")
        session.write(f"{'-' * 20:<22}{'-' * 8:<10}{'-' * 8}")
        for feat in AVAILABLE_FEATURES:
            state = "enabled" if feat in self.features else "disabled"
            session.write(f"{feat:<22}{'1':<10}{state}")

    def cmd_ip_address_cidr(self, session: Session, args) -> None:
        iface = self.device.get_interface(session.ctx["ifname"])
        if self._is_switchport(iface):
            self._l2_error(session)
            return
        try:
            parsed = ipaddress.ip_interface(args["cidr"])
            if "/" not in args["cidr"]:
                raise ValueError
        except ValueError:
            session.write("% Invalid IP address")
            return
        iface.set_address(str(parsed.ip), parsed.network.prefixlen)

    def cmd_show_run(self, session: Session, args) -> None:
        d = self.device
        session.write("!Command: show running-config")
        session.write(f"!Running configuration last done at: Sun Jul 20 12:00:00 2026")
        session.write(f"version {self.version} Bios:version")
        session.write(f"hostname {d.hostname}")
        session.write("")
        for feat in sorted(self.features):
            session.write(f"feature {feat}")
        if self.features:
            session.write("")
        for vid in sorted(d.vlans):
            if vid == 1:
                continue
            session.write(f"vlan {vid}")
            session.write(f"  name {d.vlans[vid]}")
        for iface in d.sorted_interfaces():
            session.write("")
            session.write(f"interface {iface.name}")
            if iface.description:
                session.write(f"  description {iface.description}")
            if iface.cidr:
                session.write(f"  ip address {iface.cidr}")
            if iface.name in d.ospf["areas"]:
                from ..state import area_to_dotted
                session.write(f"  ip router ospf {d.ospf['process']} area "
                              f"{area_to_dotted(d.ospf['areas'][iface.name])}")
            if iface.bfd:
                session.write("  bfd interval 250 min_rx 250 multiplier 3")
            if not iface.admin_up:
                session.write("  shutdown")
            else:
                session.write("  no shutdown")
        if d.ospf["process"] is not None:
            session.write("")
            session.write(f"router ospf {d.ospf['process']}")
            if d.ospf["router_id"]:
                session.write(f"  router-id {d.ospf['router_id']}")
        if d.bgp["asn"] is not None:
            session.write("")
            session.write(f"router bgp {d.bgp['asn']}")
            if d.bgp["router_id"]:
                session.write(f"  router-id {d.bgp['router_id']}")
            for peer_ip in sorted(d.bgp["neighbors"]):
                session.write(f"  neighbor {peer_ip}")
                session.write(f"    remote-as {d.bgp['neighbors'][peer_ip]}")
        for route in d.static_routes:
            session.write(f"ip route {route.network} {route.next_hop}")

    def cmd_write(self, session: Session, args) -> None:
        session.write("[########################################] 100%")
        session.write("Copy complete, now saving to disk (please wait)...")
        session.write("Copy complete.")

    # NX-OS ping is Linux ping underneath.
    def cmd_ping(self, session: Session, args) -> None:
        target = args["target"]
        ok = self.ping_reachable(target)
        session.write(f"PING {target} ({target}): 56 data bytes")
        if ok:
            for seq in range(5):
                session.write(f"64 bytes from {target}: icmp_seq={seq} ttl=254 time=0.5{seq} ms")
            session.write("")
            session.write(f"--- {target} ping statistics ---")
            session.write("5 packets transmitted, 5 packets received, 0.00% packet loss")
            session.write("round-trip min/avg/max = 0.50/0.52/0.54 ms")
        else:
            for seq in range(5):
                session.write(f"Request {seq} timed out")
            session.write("")
            session.write(f"--- {target} ping statistics ---")
            session.write("5 packets transmitted, 0 packets received, 100.00% packet loss")
