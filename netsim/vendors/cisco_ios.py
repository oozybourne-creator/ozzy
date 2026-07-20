"""Cisco IOS personality."""

from __future__ import annotations

import ipaddress
from typing import Dict

from ..engine import Session
from .base import HardwareProfile, Personality
from .ifnames import expand

MODES = ("exec", "priv", "config", "config-if", "config-vlan",
         "config-router-ospf", "config-router-bgp")
CONFIG_MODES = ("config", "config-if", "config-vlan",
                "config-router-ospf", "config-router-bgp")

IF_PREFIXES = ("GigabitEthernet", "FastEthernet", "TenGigabitEthernet",
               "Ethernet", "Loopback", "Vlan", "Serial")

# IOS-XE release code names, keyed by major.minor.
XE_RELEASE_NAMES = {
    "16.12": "Gibraltar",
    "17.3": "Amsterdam",
    "17.6": "Bengaluru",
    "17.9": "Cupertino",
    "17.12": "Dublin",
}


def _mask_to_prefixlen(mask: str) -> int:
    return ipaddress.ip_network(f"0.0.0.0/{mask}").prefixlen


_SHORT_NAMES = (("TenGigabitEthernet", "Te"), ("GigabitEthernet", "Gi"),
                ("FastEthernet", "Fa"), ("Ethernet", "Eth"),
                ("Management", "Ma"), ("Loopback", "Lo"), ("Vlan", "Vl"),
                ("Port-channel", "Po"), ("Serial", "Se"), ("mgmt", "mgmt"))

# Interface classes that can be L2 switchports on switch platforms.
_PHYS_PREFIXES = ("GigabitEthernet", "TenGigabitEthernet", "FastEthernet",
                  "Ethernet")

VALID_LICENSE_BASE = ("network-essentials", "network-advantage")
VALID_LICENSE_ADDON = ("dna-essentials", "dna-advantage")


def short_ifname(name: str) -> str:
    for long, short in _SHORT_NAMES:
        if name.startswith(long):
            return short + name[len(long):]
    return name


class CiscoIOS(Personality):
    name = "cisco_ios"
    display_name = "Cisco IOS"

    profiles = {
        "csr1000v": HardwareProfile(
            key="csr1000v", model="CSR1000V",
            interfaces=("GigabitEthernet0/0", "GigabitEthernet0/1",
                        "GigabitEthernet0/2", "Loopback0"),
            versions=("17.3.5", "16.12.4"),
            aliases=("csr", "csr1kv"),
            extra={"family": "iosxe", "sw_name": "CSR1000V",
                   "image": "X86_64_LINUX_IOSD-UNIVERSALK9-M",
                   "proc": "cisco CSR1000V (VXE) processor (revision VXE) "
                           "with 2190795K/3075K bytes of memory.",
                   "pid": "CSR1000V", "sn": "9SIMCSR000A",
                   "descr": "Cisco CSR1000V Chassis"}),
        "c9200": HardwareProfile(
            key="c9200", model="C9200-24T",
            interfaces=tuple(f"GigabitEthernet1/0/{i}" for i in range(1, 25)),
            versions=("17.6.5", "17.9.4", "17.3.5"),
            aliases=("cat9200", "catalyst9200", "9200"),
            extra={"family": "iosxe", "sw_name": "Catalyst L3 Switch",
                   "image": "CAT9K_LITE_IOSXE",
                   "proc": "cisco C9200-24T (ARM64) processor with "
                           "599997K/3071K bytes of memory.",
                   "switch": "yes", "stackable": "yes",
                   "licensing": "dna",
                   "default_license": "network-essentials",
                   "default_addon": "dna-essentials",
                   "pid": "C9200-24T", "sn": "JAE0000A0AA",
                   "descr": "C9200-24T"}),
        "c9300": HardwareProfile(
            key="c9300", model="C9300-24T",
            interfaces=tuple(f"GigabitEthernet1/0/{i}" for i in range(1, 25)),
            versions=("17.6.5", "17.9.4", "17.12.3"),
            aliases=("cat9300", "catalyst9300", "9300"),
            extra={"family": "iosxe", "sw_name": "Catalyst L3 Switch",
                   "image": "CAT9K_IOSXE",
                   "proc": "cisco C9300-24T (X86) processor with "
                           "1300000K/6147K bytes of memory.",
                   "switch": "yes", "stackable": "yes",
                   "licensing": "dna",
                   "default_license": "network-advantage",
                   "default_addon": "dna-advantage",
                   "pid": "C9300-24T", "sn": "FCW0000A0AA",
                   "descr": "c93xx Stack"}),
        "c8300": HardwareProfile(
            key="c8300", model="C8300-1N1S-6T",
            interfaces=tuple(f"GigabitEthernet0/0/{i}" for i in range(6))
                       + ("Loopback0",),
            versions=("17.9.4", "17.6.5", "17.12.3"),
            aliases=("cat8300", "catalyst8300", "8300"),
            extra={"family": "iosxe", "sw_name": "c8000be",
                   "image": "X86_64_LINUX_IOSD-UNIVERSALK9-M",
                   "proc": "cisco C8300-1N1S-6T (1RU) processor with "
                           "3763002K/6147K bytes of memory.",
                   "licensing": "dna",
                   "default_license": "network-advantage",
                   "default_addon": "",
                   "pid": "C8300-1N1S-6T", "sn": "FDO0000A0AA",
                   "descr": "Cisco C8300-1N1S-6T Chassis"}),
        "iosv": HardwareProfile(
            key="iosv", model="IOSv",
            interfaces=("GigabitEthernet0/0", "GigabitEthernet0/1",
                        "GigabitEthernet0/2", "Loopback0"),
            versions=("15.9(3)M6", "15.7(3)M3"),
            aliases=("ios15", "classic"),
            extra={"family": "ios", "sw_name": "IOSv",
                   "image": "VIOS-ADVENTERPRISEK9-M",
                   "proc": "cisco IOSv (revision 1.0) with "
                           "460017K/65536K bytes of memory."}),
    }
    default_profile = "csr1000v"

    def __init__(self, device, model=None, os_version=None):
        # (base level, dna addon or None); pending takes effect on reload
        self.license_current = None
        self.license_pending = None
        # stack member number -> {"priority": int, "model": str}
        self.stack = {}
        super().__init__(device, model=model, os_version=os_version)
        ext = self.profile.extra
        if ext.get("licensing") == "dna":
            self.license_current = (ext["default_license"],
                                    ext.get("default_addon") or None)
        if ext.get("stackable"):
            self.stack = {1: {"priority": 1, "model": self.model}}

    # -- session ----------------------------------------------------------

    def initial_mode(self) -> str:
        return "exec"

    def prompt(self, session: Session) -> str:
        h = self.device.hostname
        return {
            "exec": f"{h}>",
            "priv": f"{h}#",
            "config": f"{h}(config)#",
            "config-if": f"{h}(config-if)#",
            "config-vlan": f"{h}(config-vlan)#",
            "config-router-ospf": f"{h}(config-router)#",
            "config-router-bgp": f"{h}(config-router)#",
        }[session.mode]

    def banner(self) -> str:
        return "User Access Verification\n"

    # -- errors -----------------------------------------------------------

    def error_invalid(self, session: Session, line: str, caret: int) -> None:
        pad = " " * (len(self.prompt(session)) + caret)
        session.write(pad + "^")
        session.write("% Invalid input detected at '^' marker.")
        session.write("")

    def error_incomplete(self, session: Session, line: str) -> None:
        session.write("% Incomplete command.")
        session.write("")

    def error_ambiguous(self, session: Session, line: str, token: str) -> None:
        session.write(f'% Ambiguous command:  "{line}"')
        session.write("")

    def render_help(self, session: Session, options: Dict[str, str],
                    completing_word: bool) -> None:
        if not options:
            self.error_invalid(session, "?", 0)
            return
        for word in sorted(options):
            session.write(f"  {word:<20} {options[word]}".rstrip())
        session.write("")

    # -- command registration --------------------------------------------

    def register_commands(self) -> None:
        add = self.engine.add
        # mode changes
        add("enable", self.cmd_enable, "Turn on privileged commands", ["exec"])
        add("disable", self.cmd_disable, "Turn off privileged commands", ["priv"])
        add("configure terminal", self.cmd_conf_t, "Enter configuration mode", ["priv"])
        add("exit", self.cmd_exit, "Exit from the EXEC", list(MODES))
        add("end", self.cmd_end, "Exit from configure mode", list(CONFIG_MODES))
        add("logout", self.cmd_logout, "Exit from the EXEC", ["exec", "priv"])
        # exec/priv
        show_modes = ["exec", "priv"]
        add("show version", self.cmd_show_version, "System hardware and software status", show_modes)
        add("show ip interface brief", self.cmd_show_ip_int_brief, "Brief summary of IP status and configuration", show_modes)
        add("show ip route", self.cmd_show_ip_route, "IP routing table", show_modes)
        add("show interfaces", self.cmd_show_interfaces, "Interface status and configuration", show_modes)
        add("show interfaces <ifname>", self.cmd_show_interfaces, "Interface status and configuration", show_modes)
        add("show vlan brief", self.cmd_show_vlan_brief, "VLAN status in brief", show_modes)
        add("show running-config", self.cmd_show_run, "Current operating configuration", ["priv"])
        add("show startup-config", self.cmd_show_run, "Contents of startup configuration", ["priv"])
        add("show clock", self.cmd_show_clock, "Display the system clock", show_modes)
        add("ping <target>", self.cmd_ping, "Send echo messages", show_modes)
        add("traceroute <target>", self.cmd_traceroute, "Trace route to destination", show_modes)
        add("write memory", self.cmd_write, "Write to NV memory", ["priv"])
        add("copy running-config startup-config", self.cmd_write, "Copy configuration", ["priv"])
        add("terminal length <lines>", self.cmd_noop, "Set number of lines on a screen", show_modes)
        add("do <command...>", self.cmd_do, "To run exec commands in config mode", list(CONFIG_MODES))
        # global config
        add("hostname <name>", self.cmd_hostname, "Set system's network name", ["config"])
        add("interface <ifname>", self.cmd_interface, "Select an interface to configure", ["config"])
        add("vlan <vlanid>", self.cmd_vlan, "Vlan commands", ["config"])
        add("no vlan <vlanid>", self.cmd_no_vlan, "Delete a VLAN", ["config"])
        add("ip route <network> <mask> <nexthop>", self.cmd_ip_route, "Establish static routes", ["config"])
        add("no ip route <network> <mask> <nexthop>", self.cmd_no_ip_route, "Remove static route", ["config"])
        add("ip domain-name <domain>", self.cmd_domain, "Define the default domain name", ["config"])
        # interface config
        add("ip address <ip> <mask>", self.cmd_ip_address, "Set the IP address of an interface", ["config-if"])
        add("no ip address", self.cmd_no_ip_address, "Delete IP address", ["config-if"])
        add("shutdown", self.cmd_shutdown, "Shutdown the selected interface", ["config-if"])
        add("no shutdown", self.cmd_no_shutdown, "Enable the selected interface", ["config-if"])
        add("description <text...>", self.cmd_description, "Interface specific description", ["config-if"])
        add("no description", self.cmd_no_description, "Remove description", ["config-if"])
        # vlan config
        add("name <vlanname>", self.cmd_vlan_name, "Ascii name of the VLAN", ["config-vlan"])
        # routing protocols / BFD
        add("router ospf <pid>", self.cmd_router_ospf, "Open Shortest Path First (OSPF)", ["config"])
        add("no router ospf <pid>", self.cmd_no_router_ospf, "Disable OSPF", ["config"])
        add("router bgp <asn>", self.cmd_router_bgp, "Border Gateway Protocol (BGP)", ["config"])
        add("no router bgp <asn>", self.cmd_no_router_bgp, "Disable BGP", ["config"])
        ospf_mode = ["config-router-ospf"]
        add("router-id <rid>", self.cmd_ospf_router_id, "router-id for this OSPF process", ospf_mode)
        add("network <addr> <wildcard> area <area>", self.cmd_ospf_network, "Enable routing on an IP network", ospf_mode)
        bgp_mode = ["config-router-bgp"]
        add("neighbor <ip> remote-as <asn>", self.cmd_bgp_neighbor, "Specify a BGP neighbor", bgp_mode)
        add("no neighbor <ip> remote-as <asn>", self.cmd_no_bgp_neighbor, "Remove a BGP neighbor", bgp_mode)
        add("bgp router-id <rid>", self.cmd_bgp_router_id, "Override configured router identifier", bgp_mode)
        add("ip ospf <pid> area <area>", self.cmd_if_ospf, "Enable OSPF on this interface", ["config-if"])
        add("bfd interval <tx> min_rx <rx> multiplier <mult>", self.cmd_bfd_interval, "Transmit interval between BFD packets", ["config-if"])
        add("no bfd interval", self.cmd_no_bfd, "Disable BFD on this interface", ["config-if"])
        add("show ip ospf neighbor", self.cmd_show_ospf_neighbor, "OSPF neighbor list", show_modes)
        add("show ip bgp summary", self.cmd_show_bgp_summary, "Summary of BGP neighbor status", show_modes)
        add("show bfd neighbors", self.cmd_show_bfd, "BFD neighbors", show_modes)
        # platform-dependent commands
        add("show inventory", self.cmd_show_inventory, "Show the physical inventory", show_modes)
        add("reload", self.cmd_reload, "Halt and perform a cold restart", ["priv"])
        ext = self.profile.extra
        if ext.get("switch"):
            add("switchport", self.cmd_switchport_on, "Set switching mode characteristics", ["config-if"])
            add("no switchport", self.cmd_switchport_off, "Make interface a routed port", ["config-if"])
            add("switchport mode <mode>", self.cmd_switchport_mode, "Set trunking mode of the interface", ["config-if"])
            add("switchport access vlan <vlanid>", self.cmd_switchport_access_vlan, "Set VLAN when interface is in access mode", ["config-if"])
            add("switchport trunk allowed vlan <vlans>", self.cmd_switchport_trunk_allowed, "Set allowed VLANs when interface is in trunking mode", ["config-if"])
            add("show interfaces status", self.cmd_show_int_status, "Show interface line status", show_modes)
            add("show interfaces trunk", self.cmd_show_int_trunk, "Show interface trunk information", show_modes)
        if ext.get("stackable"):
            add("show switch", self.cmd_show_switch, "Show information of switch stack", show_modes)
            add("switch <num> priority <pri>", self.cmd_switch_priority, "Set switch priority", ["priv"])
            add("switch <num> provision <smodel>", self.cmd_switch_provision, "Provision a switch stack member", ["config"])
            add("no switch <num> provision", self.cmd_no_switch_provision, "Remove a provisioned stack member", ["config"])
        if ext.get("licensing") == "dna":
            add("show license summary", self.cmd_show_license_summary, "Show license summary information", show_modes)
            add("show license status", self.cmd_show_license_status, "Show license status information", show_modes)
            add("show license usage", self.cmd_show_license_usage, "Show license usage information", show_modes)
            add("license boot level <base>", self.cmd_license_boot, "Boot level license", ["config"])
            add("license boot level <base> addon <addon>", self.cmd_license_boot, "Boot level license with addon", ["config"])

    # -- mode handlers ----------------------------------------------------

    def cmd_enable(self, session: Session, args) -> None:
        session.mode = "priv"

    def cmd_disable(self, session: Session, args) -> None:
        session.mode = "exec"

    def cmd_conf_t(self, session: Session, args) -> None:
        session.write("Enter configuration commands, one per line.  End with CNTL/Z.")
        session.mode = "config"

    def cmd_exit(self, session: Session, args) -> None:
        if session.mode in ("config-if", "config-vlan",
                            "config-router-ospf", "config-router-bgp"):
            session.mode = "config"
        elif session.mode == "config":
            session.mode = "priv"
        else:
            session.done = True

    def cmd_end(self, session: Session, args) -> None:
        session.mode = "priv"

    def cmd_logout(self, session: Session, args) -> None:
        session.done = True

    def cmd_do(self, session: Session, args) -> None:
        self.engine.execute(session, args["command"], mode_override="priv")

    def cmd_noop(self, session: Session, args) -> None:
        pass

    def cmd_write(self, session: Session, args) -> None:
        session.write("Building configuration...")
        session.write("[OK]")

    def cmd_reload(self, session: Session, args) -> None:
        session.write("Proceed with reload? [confirm]")

        def confirm(line: str) -> None:
            if line.strip().lower() in ("n", "no"):
                return
            self._do_reload(session)
        session.pending_confirm = confirm

    def _do_reload(self, session: Session) -> None:
        import time as _time
        if self.license_pending is not None:
            self.license_current = self.license_pending
            self.license_pending = None
        self.device.boot_time = _time.time()
        session.write("")
        session.write("Reload requested by console.")
        session.write("%SYS-5-RELOAD: Reload requested by console. "
                      "Reload Reason: Reload Command.")
        session.done = True

    # -- L2/L3 switchport model -------------------------------------------

    def _is_switchport(self, iface) -> bool:
        """True when *iface* currently operates as an L2 switchport."""
        if not self.profile.extra.get("switch"):
            return False
        if not iface.name.startswith(_PHYS_PREFIXES):
            return False
        return iface.switchport is not False   # platform default is L2

    def _l2_error(self, session: Session) -> None:
        session.write("% IP addresses may not be configured on L2 links.")

    def cmd_switchport_on(self, session: Session, args) -> None:
        iface = self.device.get_interface(session.ctx["ifname"])
        if not iface.name.startswith(_PHYS_PREFIXES):
            self.error_invalid(session, "switchport", 0)
            return
        iface.switchport = True
        iface.clear_address()   # returning to L2 wipes the IP config

    def cmd_switchport_off(self, session: Session, args) -> None:
        iface = self.device.get_interface(session.ctx["ifname"])
        if not iface.name.startswith(_PHYS_PREFIXES):
            self.error_invalid(session, "switchport", 0)
            return
        iface.switchport = False

    def cmd_switchport_mode(self, session: Session, args) -> None:
        mode = args["mode"].lower()
        matches = [m for m in ("access", "trunk") if m.startswith(mode)]
        if len(matches) != 1:
            self.error_invalid(session, args["mode"], 0)
            return
        self.device.get_interface(session.ctx["ifname"]).mode = matches[0]

    def cmd_switchport_access_vlan(self, session: Session, args) -> None:
        try:
            vid = int(args["vlanid"])
        except ValueError:
            self.error_invalid(session, args["vlanid"], 0)
            return
        if not 1 <= vid <= 4094:
            session.write("% Bad VLAN list")
            return
        if vid not in self.device.vlans:
            session.write(f"% Access VLAN does not exist. Creating vlan {vid}")
            self.device.vlans[vid] = f"VLAN{vid:04d}"
        self.device.get_interface(session.ctx["ifname"]).access_vlan = vid

    def cmd_switchport_trunk_allowed(self, session: Session, args) -> None:
        self.device.get_interface(session.ctx["ifname"]).trunk_allowed = args["vlans"]

    def cmd_show_int_status(self, session: Session, args) -> None:
        session.write(f"{'Port':<10}{'Name':<19}{'Status':<13}{'Vlan':<11}"
                      f"{'Duplex':<8}{'Speed':<7}Type")
        for iface in self.device.sorted_interfaces():
            if not iface.name.startswith(_PHYS_PREFIXES):
                continue
            if not iface.admin_up:
                status = "disabled"
            else:
                status = "connected" if iface.oper_up else "notconnect"
            if not self._is_switchport(iface):
                vlan = "routed"
            elif iface.mode == "trunk":
                vlan = "trunk"
            else:
                vlan = str(iface.access_vlan)
            session.write(f"{short_ifname(iface.name):<10}"
                          f"{iface.description[:18]:<19}{status:<13}"
                          f"{vlan:<11}{'a-full':<8}{'a-1000':<7}"
                          "10/100/1000BaseTX")

    def cmd_show_int_trunk(self, session: Session, args) -> None:
        trunks = [i for i in self.device.sorted_interfaces()
                  if self._is_switchport(i) and i.mode == "trunk"
                  and i.admin_up]
        if not trunks:
            return
        session.write(f"{'Port':<12}{'Mode':<17}{'Encapsulation':<15}"
                      f"{'Status':<14}Native vlan")
        for iface in trunks:
            session.write(f"{short_ifname(iface.name):<12}{'on':<17}"
                          f"{'802.1q':<15}{'trunking':<14}1")
        session.write("")
        session.write(f"{'Port':<12}Vlans allowed on trunk")
        for iface in trunks:
            session.write(f"{short_ifname(iface.name):<12}{iface.trunk_allowed}")

    # -- routing protocols ------------------------------------------------

    def cmd_router_ospf(self, session: Session, args) -> None:
        try:
            pid = int(args["pid"])
        except ValueError:
            self.error_invalid(session, args["pid"], 0)
            return
        self.device.ospf["process"] = pid
        session.mode = "config-router-ospf"

    def cmd_no_router_ospf(self, session: Session, args) -> None:
        self.device.ospf = {"process": None, "router_id": None, "areas": {}}

    def cmd_ospf_router_id(self, session: Session, args) -> None:
        try:
            ipaddress.ip_address(args["rid"])
        except ValueError:
            self.error_invalid(session, args["rid"], 0)
            return
        self.device.ospf["router_id"] = args["rid"]
        session.write("Reload or use \"clear ip ospf process\" command, "
                      "for this to take effect")

    def cmd_ospf_network(self, session: Session, args) -> None:
        from ..state import parse_area, wildcard_to_prefixlen
        try:
            prefixlen = wildcard_to_prefixlen(args["wildcard"])
            net = ipaddress.ip_network(f"{args['addr']}/{prefixlen}",
                                       strict=False)
            area = parse_area(args["area"])
        except ValueError:
            self.error_invalid(session, args["addr"], 0)
            return
        for iface in self.device.interfaces.values():
            if iface.ip and ipaddress.ip_address(iface.ip) in net:
                self.device.ospf["areas"][iface.name] = area

    def cmd_if_ospf(self, session: Session, args) -> None:
        from ..state import parse_area
        try:
            int(args["pid"])
            area = parse_area(args["area"])
        except ValueError:
            self.error_invalid(session, args["pid"], 0)
            return
        if self.device.ospf["process"] is None:
            self.device.ospf["process"] = int(args["pid"])
        self.device.ospf["areas"][session.ctx["ifname"]] = area

    def cmd_router_bgp(self, session: Session, args) -> None:
        try:
            asn = int(args["asn"])
        except ValueError:
            self.error_invalid(session, args["asn"], 0)
            return
        if self.device.bgp["asn"] is not None and self.device.bgp["asn"] != asn:
            session.write(f"BGP is already running; AS is {self.device.bgp['asn']}")
            return
        self.device.bgp["asn"] = asn
        session.mode = "config-router-bgp"

    def cmd_no_router_bgp(self, session: Session, args) -> None:
        self.device.bgp = {"asn": None, "router_id": None, "neighbors": {}}

    def cmd_bgp_neighbor(self, session: Session, args) -> None:
        try:
            ipaddress.ip_address(args["ip"])
            remote_as = int(args["asn"])
        except ValueError:
            self.error_invalid(session, args["ip"], 0)
            return
        self.device.bgp["neighbors"][args["ip"]] = remote_as

    def cmd_no_bgp_neighbor(self, session: Session, args) -> None:
        self.device.bgp["neighbors"].pop(args["ip"], None)

    def cmd_bgp_router_id(self, session: Session, args) -> None:
        self.device.bgp["router_id"] = args["rid"]

    def cmd_bfd_interval(self, session: Session, args) -> None:
        try:
            int(args["tx"]), int(args["rx"]), int(args["mult"])
        except ValueError:
            self.error_invalid(session, args["tx"], 0)
            return
        self.device.get_interface(session.ctx["ifname"]).bfd = True

    def cmd_no_bfd(self, session: Session, args) -> None:
        self.device.get_interface(session.ctx["ifname"]).bfd = False

    def cmd_show_ospf_neighbor(self, session: Session, args) -> None:
        neighbors = self.device.ospf_neighbors()
        if not neighbors:
            return
        session.write(f"{'Neighbor ID':<16}{'Pri':>3}   {'State':<16}"
                      f"{'Dead Time':<12}{'Address':<16}Interface")
        for nb in neighbors:
            session.write(f"{nb['router_id']:<16}{'1':>3}   {'FULL/DR':<16}"
                          f"{'00:00:35':<12}{nb['peer_ip']:<16}{nb['iface']}")

    def cmd_show_bgp_summary(self, session: Session, args) -> None:
        bgp = self.device.bgp
        if bgp["asn"] is None:
            session.write("% BGP not active")
            return
        rid = self.device.effective_router_id(bgp)
        session.write(f"BGP router identifier {rid}, local AS number {bgp['asn']}")
        session.write("BGP table version is 1, main routing table version 1")
        session.write("")
        session.write(f"{'Neighbor':<16}{'V':>2}{'AS':>12}{'MsgRcvd':>8}"
                      f"{'MsgSent':>8}{'TblVer':>8}{'InQ':>5}{'OutQ':>5} "
                      f"{'Up/Down':<9}State/PfxRcd")
        for peer_ip in sorted(bgp["neighbors"]):
            remote_as = bgp["neighbors"][peer_ip]
            state, prefixes = self.device.bgp_neighbor_state(peer_ip, remote_as)
            tail = str(prefixes) if state == "Established" else state
            updown = "00:05:00" if state == "Established" else "never"
            session.write(f"{peer_ip:<16}{'4':>2}{remote_as:>12}{'10':>8}"
                          f"{'12':>8}{'1':>8}{'0':>5}{'0':>5} "
                          f"{updown:<9}{tail}")

    def cmd_show_bfd(self, session: Session, args) -> None:
        sessions = self.device.bfd_sessions()
        if not sessions:
            return
        session.write("IPv4 Sessions")
        session.write(f"{'NeighAddr':<26}{'LD/RD':<14}{'RH/RS':<10}"
                      f"{'State':<10}Int")
        for i, sess in enumerate(sessions, 1):
            session.write(f"{sess['peer_ip']:<26}{f'{i}/{i}':<14}{'Up':<10}"
                          f"{'Up':<10}{short_ifname(sess['iface'])}")

    # -- stack / inventory ------------------------------------------------

    def _stack_roles(self) -> dict:
        """member number -> role, by priority then lowest member number."""
        order = sorted(self.stack, key=lambda n: (-self.stack[n]["priority"], n))
        roles = {}
        for i, num in enumerate(order):
            roles[num] = "Active" if i == 0 else \
                         "Standby" if i == 1 else "Member"
        return roles

    def cmd_show_switch(self, session: Session, args) -> None:
        roles = self._stack_roles()
        session.write("Switch/Stack Mac Address : 001c.7300.0001 - Local Mac Address")
        session.write("Mac persistency wait time: Indefinite")
        session.write("                                             H/W   Current")
        session.write("Switch#   Role    Mac Address     Priority Version  State")
        session.write("-------------------------------------------------------------------")
        for num in sorted(self.stack):
            marker = "*" if roles[num] == "Active" else " "
            mac = f"001c.7300.000{num}"
            session.write(f"{marker}{num}       {roles[num]:<8} {mac:<15}"
                          f"{self.stack[num]['priority']:>5}      V01     Ready")

    def cmd_switch_priority(self, session: Session, args) -> None:
        try:
            num = int(args["num"])
            pri = int(args["pri"])
        except ValueError:
            self.error_invalid(session, args["num"], 0)
            return
        if num not in self.stack:
            session.write(f"%Switch {num} is not present in the stack")
            return
        if not 1 <= pri <= 15:
            session.write("%Invalid priority value: valid range is 1 to 15")
            return
        session.write(f"WARNING: Changing the Switch Priority of Switch "
                      f"Number {num} to {pri}")
        session.write("Do you want to continue?[y/n]? [yes]:")

        def confirm(line: str) -> None:
            if line.strip().lower() in ("n", "no"):
                return
            self.stack[num]["priority"] = pri
            session.write(f"Changing the Switch Priority of Switch Number "
                          f"{num} to {pri}")
        session.pending_confirm = confirm

    def cmd_switch_provision(self, session: Session, args) -> None:
        try:
            num = int(args["num"])
        except ValueError:
            self.error_invalid(session, args["num"], 0)
            return
        if not 1 <= num <= 8:
            session.write("%Invalid switch number: valid range is 1 to 8")
            return
        self.stack.setdefault(num, {"priority": 1, "model": args["smodel"]})
        for port in range(1, 25):
            self.device.get_interface(f"GigabitEthernet{num}/0/{port}",
                                      create=True)

    def cmd_no_switch_provision(self, session: Session, args) -> None:
        try:
            num = int(args["num"])
        except ValueError:
            return
        if num == 1:
            session.write("%Cannot remove the active switch")
            return
        self.stack.pop(num, None)
        prefix = f"GigabitEthernet{num}/0/"
        for name in [n for n in self.device.interfaces
                     if n.startswith(prefix)]:
            del self.device.interfaces[name]

    def cmd_show_inventory(self, session: Session, args) -> None:
        ext = self.profile.extra
        descr = ext.get("descr", self.model)
        pid = ext.get("pid", self.model)
        sn = ext.get("sn", "SIM00000000")
        if self.stack:
            for num in sorted(self.stack):
                member = self.stack[num]
                session.write(f'NAME: "Switch {num}", DESCR: "{member["model"]}"')
                session.write(f"PID: {member['model']:<18}, VID: V03  , "
                              f"SN: {sn[:-1]}{num}")
                session.write("")
        else:
            session.write(f'NAME: "{descr}", DESCR: "{descr}"')
            session.write(f"PID: {pid:<18}, VID: V03  , SN: {sn}")
            session.write("")

    # -- licensing --------------------------------------------------------

    def _license_tag(self, lic: str) -> str:
        return f"({self.profile.extra['pid']} {lic.title().replace('-', ' ')})"

    def cmd_show_license_summary(self, session: Session, args) -> None:
        session.write("License Usage:")
        session.write(f"  {'License':<24}{'Entitlement Tag':<34}{'Count':<6}Status")
        session.write("  " + "-" * 72)
        base, addon = self.license_current
        session.write(f"  {base:<24}{self._license_tag(base):<34}{'1':<6}IN USE")
        if addon:
            session.write(f"  {addon:<24}{self._license_tag(addon):<34}{'1':<6}IN USE")

    def cmd_show_license_status(self, session: Session, args) -> None:
        session.write_block("""\
Utility:
  Status: DISABLED

Smart Licensing Using Policy:
  Status: ENABLED

Data Privacy:
  Sending Hostname: yes
  Callhome hostname privacy: DISABLED
  Smart Licensing hostname privacy: DISABLED
  Version privacy: DISABLED

Transport:
  Type: Smart
  URL: https://smartreceiver.cisco.com/licservice/license
  Proxy:
    Not Configured

Policy:
  Policy in use: Merged from multiple sources.
  Reporting ACK required: yes (CISCO default)

Miscellaneous:
  Custom Id: <empty>""")

    def cmd_show_license_usage(self, session: Session, args) -> None:
        session.write("License Authorization:")
        session.write("  Status: Not Applicable")
        session.write("")
        base, addon = self.license_current
        for lic in filter(None, (base, addon)):
            session.write(f"{lic} {self._license_tag(lic)}:")
            session.write(f"  Description: {lic}")
            session.write("  Count: 1")
            session.write("  Version: 1.0")
            session.write("  Status: IN USE")
            session.write("  Export status: NOT RESTRICTED")
            session.write("")

    def cmd_license_boot(self, session: Session, args) -> None:
        base = args["base"].lower()
        addon = args.get("addon", "").lower() or None
        if base not in VALID_LICENSE_BASE:
            self.error_invalid(session, base, 0)
            return
        if addon is not None and addon not in VALID_LICENSE_ADDON:
            self.error_invalid(session, addon, 0)
            return
        self.license_pending = (base, addon)
        session.write("% use 'write' command to make license boot config "
                      "take effect on next boot")

    # -- show handlers ----------------------------------------------------

    def cmd_show_version(self, session: Session, args) -> None:
        d = self.device
        extra = self.profile.extra
        gige = len([i for i in d.interfaces if "GigabitEthernet" in i])
        if extra.get("family") == "iosxe":
            padded = ".".join(p.zfill(2) for p in self.version.split("."))
            major_minor = ".".join(self.version.split(".")[:2])
            release = XE_RELEASE_NAMES.get(major_minor, "")
            release_tag = f" [{release}]" if release else ""
            session.write_block(f"""\
Cisco IOS XE Software, Version {padded}
Cisco IOS Software{release_tag}, {extra['sw_name']} Software ({extra['image']}), Version {self.version}, RELEASE SOFTWARE (fc2)
Technical Support: http://www.cisco.com/techsupport
Copyright (c) 1986-2023 by Cisco Systems, Inc.

ROM: IOS-XE ROMMON

{d.hostname} uptime is {d.uptime_text()}
Uptime for this control processor is {d.uptime_text()}
System image file is "flash:packages.conf"

{extra['proc']}
{gige} Gigabit Ethernet interfaces
2048K bytes of non-volatile configuration memory.

Configuration register is 0x102
""")
            if extra.get("licensing") == "dna":
                base, addon = self.license_current
                nbase, naddon = self.license_pending or (base, addon)
                session.write("Technology Package License Information:")
                session.write("")
                session.write("-" * 78)
                session.write(f"{'Technology-package':<31}{'':<28}Technology-package")
                session.write(f"{'Current':<31}{'Type':<28}Next reboot")
                session.write("-" * 78)
                session.write(f"{base:<31}{'Smart License':<28}{nbase}")
                if addon or naddon:
                    session.write(f"{addon or 'None':<31}"
                                  f"{'Subscription Smart License':<28}"
                                  f"{naddon or 'None'}")
                session.write("")
        else:
            session.write_block(f"""\
Cisco IOS Software, {extra['sw_name']} Software ({extra['image']}), Version {self.version}, RELEASE SOFTWARE (fc2)
Technical Support: http://www.cisco.com/techsupport
Copyright (c) 1986-2023 by Cisco Systems, Inc.

{d.hostname} uptime is {d.uptime_text()}
System image file is "flash0:/vios-adventerprisek9-m"

{extra['proc']}
{gige} Gigabit Ethernet interfaces
256K bytes of non-volatile configuration memory.

Configuration register is 0x0
""")

    def cmd_show_ip_int_brief(self, session: Session, args) -> None:
        session.write(f"{'Interface':<27}{'IP-Address':<16}OK? Method Status                Protocol")
        for iface in self.device.sorted_interfaces():
            ip = iface.ip or "unassigned"
            method = "manual" if iface.ip else "unset"
            if iface.admin_up:
                status, proto = "up", "up"
            else:
                status, proto = "administratively down", "down"
            session.write(f"{iface.name:<27}{ip:<16}YES {method:<6} {status:<21} {proto}")

    def cmd_show_interfaces(self, session: Session, args) -> None:
        target = None
        if "ifname" in args:
            target = self._resolve_ifname(session, args["ifname"])
            if target is None:
                return
        for iface in self.device.sorted_interfaces():
            if target and iface.name != target:
                continue
            state = "up" if iface.admin_up else "administratively down"
            proto = "up" if iface.oper_up else "down"
            session.write(f"{iface.name} is {state}, line protocol is {proto}")
            session.write(f"  Hardware is CSR vNIC, address is {iface.mac} (bia {iface.mac})")
            if iface.description:
                session.write(f"  Description: {iface.description}")
            if iface.cidr:
                session.write(f"  Internet address is {iface.cidr}")
            session.write(f"  MTU {iface.mtu} bytes, BW {iface.speed_mbps * 1000} Kbit/sec, DLY 10 usec,")
            session.write("     reliability 255/255, txload 1/255, rxload 1/255")
            session.write(f"     {iface.rx_packets} packets input, {iface.tx_packets} packets output")

    def cmd_show_vlan_brief(self, session: Session, args) -> None:
        session.write(f"{'VLAN':<5}{'Name':<33}{'Status':<10}Ports")
        session.write(f"{'-' * 4:<5}{'-' * 32:<33}{'-' * 9:<10}{'-' * 30}")
        for vid in sorted(self.device.vlans):
            session.write(f"{vid:<5}{self.device.vlans[vid]:<33}{'active':<10}")

    def cmd_show_ip_route(self, session: Session, args) -> None:
        session.write("Codes: L - local, C - connected, S - static, R - RIP, M - mobile, B - BGP")
        session.write("       D - EIGRP, O - OSPF, IA - OSPF inter area")
        session.write("")
        session.write("Gateway of last resort is not set")
        session.write("")
        for iface in self.device.sorted_interfaces():
            net = iface.network()
            if net is None or not iface.oper_up:
                continue
            session.write(f"C        {net} is directly connected, {iface.name}")
            session.write(f"L        {iface.ip}/32 is directly connected, {iface.name}")
        for route in self.device.static_routes:
            session.write(f"S        {route.network} [1/0] via {route.next_hop}")
        for net, via, ifname in self.device.ospf_routes():
            session.write(f"O        {net} [110/2] via {via}, 00:01:00, {ifname}")

    def cmd_show_run(self, session: Session, args) -> None:
        d = self.device
        session.write("Building configuration...")
        session.write("")
        session.write("Current configuration : 1024 bytes")
        session.write("!")
        session.write(f"version {self.version.split('(')[0]}")
        session.write(f"hostname {d.hostname}")
        session.write("!")
        if d.domain_name:
            session.write(f"ip domain-name {d.domain_name}")
            session.write("!")
        for vid in sorted(d.vlans):
            if vid == 1:
                continue
            session.write(f"vlan {vid}")
            session.write(f" name {d.vlans[vid]}")
            session.write("!")
        for iface in d.sorted_interfaces():
            session.write(f"interface {iface.name}")
            if iface.description:
                session.write(f" description {iface.description}")
            if self._is_switchport(iface):
                if iface.mode == "trunk":
                    if iface.trunk_allowed != "1-4094":
                        session.write(f" switchport trunk allowed vlan {iface.trunk_allowed}")
                    session.write(" switchport mode trunk")
                elif iface.access_vlan != 1:
                    session.write(f" switchport access vlan {iface.access_vlan}")
                    session.write(" switchport mode access")
            else:
                if (self.profile.extra.get("switch")
                        and iface.name.startswith(_PHYS_PREFIXES)):
                    session.write(" no switchport")
                if iface.ip:
                    session.write(f" ip address {iface.ip} {iface.netmask}")
                else:
                    session.write(" no ip address")
            if not iface.admin_up:
                session.write(" shutdown")
            session.write("!")
        if self.profile.extra.get("licensing") == "dna" and self.license_pending:
            base, addon = self.license_pending
            line = f"license boot level {base}"
            if addon:
                line += f" addon {addon}"
            session.write(line)
            session.write("!")
        self._render_router_blocks(session)
        for route in d.static_routes:
            net = ipaddress.ip_network(route.network)
            session.write(f"ip route {net.network_address} {net.netmask} {route.next_hop}")
        session.write("!")
        session.write("end")

    def _render_router_blocks(self, session: Session) -> None:
        """router ospf / router bgp blocks for show running-config."""
        d = self.device
        if d.ospf["process"] is not None:
            session.write(f"router ospf {d.ospf['process']}")
            if d.ospf["router_id"]:
                session.write(f" router-id {d.ospf['router_id']}")
            emitted = set()
            for ifname in sorted(d.ospf["areas"]):
                iface = d.get_interface(ifname)
                area = d.ospf["areas"][ifname]
                if iface is None or iface.network() is None:
                    continue
                net = iface.network()
                key = (str(net), area)
                if key in emitted:
                    continue
                emitted.add(key)
                wildcard = str(net.hostmask)
                session.write(f" network {net.network_address} {wildcard} area {area}")
            session.write("!")
        if d.bgp["asn"] is not None:
            session.write(f"router bgp {d.bgp['asn']}")
            if d.bgp["router_id"]:
                session.write(f" bgp router-id {d.bgp['router_id']}")
            for peer_ip in sorted(d.bgp["neighbors"]):
                session.write(f" neighbor {peer_ip} remote-as "
                              f"{d.bgp['neighbors'][peer_ip]}")
            session.write("!")

    def cmd_show_clock(self, session: Session, args) -> None:
        import time
        session.write("*" + time.strftime("%H:%M:%S.000 UTC %a %b %d %Y", time.gmtime()))

    # -- ping / traceroute -----------------------------------------------

    def cmd_ping(self, session: Session, args) -> None:
        target = args["target"]
        ok = self.ping_reachable(target)
        session.write("Type escape sequence to abort.")
        session.write(f"Sending 5, 100-byte ICMP Echos to {target}, timeout is 2 seconds:")
        if ok:
            session.write("!!!!!")
            session.write("Success rate is 100 percent (5/5), round-trip min/avg/max = 1/1/2 ms")
        else:
            session.write(".....")
            session.write("Success rate is 0 percent (0/5)")

    def cmd_traceroute(self, session: Session, args) -> None:
        target = args["target"]
        session.write(f"Type escape sequence to abort.")
        session.write(f"Tracing the route to {target}")
        if self.ping_reachable(target):
            session.write(f"  1 {target} 1 msec 1 msec 1 msec")
        else:
            session.write("  1  *  *  *")
            session.write("  2  *  *  *")
            session.write("  3  *  *  *")

    # -- config handlers --------------------------------------------------

    def cmd_hostname(self, session: Session, args) -> None:
        self.device.hostname = args["name"]

    def _resolve_ifname(self, session: Session, raw: str):
        full = expand(raw, IF_PREFIXES)
        if full is None:
            self.error_invalid(session, raw, 0)
            return None
        return full

    def cmd_interface(self, session: Session, args) -> None:
        full = self._resolve_ifname(session, args["ifname"])
        if full is None:
            return
        self.device.get_interface(full, create=True)
        session.ctx["ifname"] = full
        session.mode = "config-if"

    def cmd_ip_address(self, session: Session, args) -> None:
        iface = self.device.get_interface(session.ctx["ifname"])
        if self._is_switchport(iface):
            self._l2_error(session)
            return
        try:
            prefixlen = _mask_to_prefixlen(args["mask"])
            iface.set_address(args["ip"], prefixlen)
        except ValueError:
            session.write("% Invalid input detected.")
            session.write("")

    def cmd_no_ip_address(self, session: Session, args) -> None:
        self.device.get_interface(session.ctx["ifname"]).clear_address()

    def cmd_shutdown(self, session: Session, args) -> None:
        iface = self.device.get_interface(session.ctx["ifname"])
        if iface.admin_up:
            iface.admin_up = False
            session.write(f"%LINK-5-CHANGED: Interface {iface.name}, changed state to administratively down")

    def cmd_no_shutdown(self, session: Session, args) -> None:
        iface = self.device.get_interface(session.ctx["ifname"])
        if not iface.admin_up:
            iface.admin_up = True
            session.write(f"%LINK-3-UPDOWN: Interface {iface.name}, changed state to up")
            session.write(f"%LINEPROTO-5-UPDOWN: Line protocol on Interface {iface.name}, changed state to up")

    def cmd_description(self, session: Session, args) -> None:
        self.device.get_interface(session.ctx["ifname"]).description = args["text"]

    def cmd_no_description(self, session: Session, args) -> None:
        self.device.get_interface(session.ctx["ifname"]).description = ""

    def cmd_vlan(self, session: Session, args) -> None:
        try:
            vid = int(args["vlanid"])
        except ValueError:
            self.error_invalid(session, args["vlanid"], 0)
            return
        if not 1 <= vid <= 4094:
            session.write("% Bad VLAN list")
            return
        self.device.vlans.setdefault(vid, f"VLAN{vid:04d}")
        session.ctx["vlanid"] = vid
        session.mode = "config-vlan"

    def cmd_no_vlan(self, session: Session, args) -> None:
        try:
            vid = int(args["vlanid"])
        except ValueError:
            self.error_invalid(session, args["vlanid"], 0)
            return
        if vid == 1:
            session.write("% Default VLAN 1 may not be deleted.")
            return
        self.device.vlans.pop(vid, None)

    def cmd_vlan_name(self, session: Session, args) -> None:
        self.device.vlans[session.ctx["vlanid"]] = args["vlanname"]

    def cmd_ip_route(self, session: Session, args) -> None:
        from ..state import StaticRoute
        try:
            net = ipaddress.ip_network(f"{args['network']}/{args['mask']}")
            ipaddress.ip_address(args["nexthop"])
        except ValueError:
            session.write("%Invalid destination prefix")
            return
        self.device.static_routes.append(StaticRoute(str(net), args["nexthop"]))

    def cmd_no_ip_route(self, session: Session, args) -> None:
        try:
            net = str(ipaddress.ip_network(f"{args['network']}/{args['mask']}"))
        except ValueError:
            session.write("%Invalid destination prefix")
            return
        self.device.static_routes = [
            r for r in self.device.static_routes
            if not (r.network == net and r.next_hop == args["nexthop"])
        ]

    def cmd_domain(self, session: Session, args) -> None:
        self.device.domain_name = args["domain"]
