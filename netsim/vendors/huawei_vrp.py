"""Huawei VRP personality."""

from __future__ import annotations

import ipaddress
from typing import Dict

from ..engine import Session
from ..state import StaticRoute
from .base import HardwareProfile, Personality
from .ifnames import expand

MODES = ("user", "system", "interface", "vlan")
IF_PREFIXES = ("GigabitEthernet", "Ethernet", "LoopBack", "Vlanif", "10GE")


def _mask_to_prefixlen(mask: str) -> int:
    return ipaddress.ip_network(f"0.0.0.0/{mask}").prefixlen


class HuaweiVRP(Personality):
    name = "huawei_vrp"
    display_name = "Huawei VRP"

    profiles = {
        "ne40e": HardwareProfile(
            key="ne40e", model="NE40E",
            interfaces=("GigabitEthernet0/0/0", "GigabitEthernet0/0/1",
                        "GigabitEthernet0/0/2", "LoopBack0"),
            versions=("8.180 (NE40E V800R011C00SPC607B607)",
                      "8.210 (NE40E V800R021C00SPC600)")),
    }
    default_profile = "ne40e"

    def __init__(self, device, model=None, os_version=None):
        self.bfd_enabled = False
        super().__init__(device, model=model, os_version=os_version)

    # -- session ----------------------------------------------------------

    def initial_mode(self) -> str:
        return "user"

    def prompt(self, session: Session) -> str:
        from ..state import area_to_dotted
        h = self.device.hostname
        if session.mode == "user":
            return f"<{h}>"
        if session.mode == "system":
            return f"[{h}]"
        if session.mode == "interface":
            return f"[{h}-{session.ctx['ifname']}]"
        if session.mode == "ospf":
            return f"[{h}-ospf-{session.ctx['ospf_pid']}]"
        if session.mode == "ospf-area":
            return (f"[{h}-ospf-{session.ctx['ospf_pid']}-area-"
                    f"{area_to_dotted(session.ctx['ospf_area'])}]")
        if session.mode == "bgp":
            return f"[{h}-bgp]"
        if session.mode == "bfd-view":
            return f"[{h}-bfd]"
        return f"[{h}-vlan{session.ctx['vlanid']}]"

    def banner(self) -> str:
        return ("Info: The max number of VTY users is 10, and the number\n"
                "      of current VTY users on line is 1.\n")

    # -- errors -----------------------------------------------------------

    def error_invalid(self, session: Session, line: str, caret: int) -> None:
        pad = " " * (len(self.prompt(session)) + caret)
        session.write(pad + "^")
        session.write("Error: Unrecognized command found at '^' position.")

    def error_incomplete(self, session: Session, line: str) -> None:
        session.write("Error: Incomplete command found at '^' position.")

    def error_ambiguous(self, session: Session, line: str, token: str) -> None:
        session.write("Error: Ambiguous command found at '^' position.")

    def render_help(self, session: Session, options: Dict[str, str],
                    completing_word: bool) -> None:
        for word in sorted(options):
            label = "STRING<1-255>" if word in ("WORD", "LINE") else word
            session.write(f"  {label:<20}{options[word]}".rstrip())
        session.write("")

    # -- command registration --------------------------------------------

    def register_commands(self) -> None:
        add = self.engine.add
        user = ["user"]
        system = ["system"]
        anyview = ["user", "system", "interface", "vlan",
                   "ospf", "ospf-area", "bgp", "bfd-view"]
        showable = anyview

        add("system-view", self.cmd_system_view, "Enter system view", user)
        add("quit", self.cmd_quit, "Exit from current mode and enter prior mode", anyview)
        add("return", self.cmd_return, "Exit to user view",
            ["system", "interface", "vlan", "ospf", "ospf-area", "bgp", "bfd-view"])

        add("display version", self.cmd_display_version, "System version", showable)
        add("display ip interface brief", self.cmd_display_ip_int_brief, "Brief IP information", showable)
        add("display interface", self.cmd_display_interface, "Interface information", showable)
        add("display interface <ifname>", self.cmd_display_interface, "Interface information", showable)
        add("display current-configuration", self.cmd_display_current, "Current configuration", showable)
        add("display ip routing-table", self.cmd_display_routing, "IP routing table", showable)
        add("display vlan", self.cmd_display_vlan, "VLAN information", showable)
        add("ping <target>", self.cmd_ping, "Ping function", anyview)
        add("save", self.cmd_save, "Save configuration", user)
        add("display license", self.cmd_display_license, "License information", showable)
        add("display device", self.cmd_display_device, "Device status", showable)
        add("display ospf peer", self.cmd_display_ospf_peer, "OSPF peer information", showable)
        add("display bgp peer", self.cmd_display_bgp_peer, "BGP peer information", showable)
        add("display bfd session all", self.cmd_display_bfd, "All BFD sessions", showable)
        add("reboot", self.cmd_reboot, "Reboot the device", user)

        add("ospf <pid>", self.cmd_ospf_view, "Enable OSPF process", system)
        add("undo ospf <pid>", self.cmd_undo_ospf, "Disable OSPF process", system)
        add("bgp <asn>", self.cmd_bgp_view, "Enable BGP", system)
        add("undo bgp", self.cmd_undo_bgp, "Disable BGP", system)
        add("bfd", self.cmd_bfd_view, "Enable BFD globally", system)
        add("area <area>", self.cmd_ospf_area, "Configure an OSPF area", ["ospf"])
        add("network <addr> <wildcard>", self.cmd_ospf_network, "Enable OSPF on interfaces in this network", ["ospf-area"])
        add("peer <ip> as-number <asn>", self.cmd_bgp_peer, "Configure a BGP peer", ["bgp"])
        add("undo peer <ip>", self.cmd_undo_bgp_peer, "Remove a BGP peer", ["bgp"])
        add("router-id <rid>", self.cmd_bgp_router_id, "Configure router ID", ["bgp"])
        add("ospf bfd enable", self.cmd_if_ospf_bfd, "Enable BFD on OSPF interface", ["interface"])
        add("undo ospf bfd enable", self.cmd_if_undo_bfd, "Disable BFD on OSPF interface", ["interface"])

        add("sysname <name>", self.cmd_sysname, "Specify the host name", system)
        add("interface <ifname>", self.cmd_interface, "Select an interface", system)
        add("vlan <vlanid>", self.cmd_vlan, "Create or modify a VLAN", system)
        add("undo vlan <vlanid>", self.cmd_undo_vlan, "Delete a VLAN", system)
        add("ip route-static <network> <mask> <nexthop>", self.cmd_ip_route, "Static route", system)
        add("undo ip route-static <network> <mask> <nexthop>", self.cmd_undo_ip_route, "Delete static route", system)

        add("ip address <ip> <mask>", self.cmd_ip_address, "Assign an IP address", ["interface"])
        add("undo ip address", self.cmd_undo_ip_address, "Delete IP address", ["interface"])
        add("shutdown", self.cmd_shutdown, "Shutdown interface", ["interface"])
        add("undo shutdown", self.cmd_undo_shutdown, "Start interface", ["interface"])
        add("description <text...>", self.cmd_description, "Interface description", ["interface"])
        add("undo description", self.cmd_undo_description, "Delete description", ["interface"])
        add("name <vlanname>", self.cmd_vlan_name, "Specify VLAN name", ["vlan"])

    # -- mode handlers ----------------------------------------------------

    def cmd_system_view(self, session: Session, args) -> None:
        session.write("Enter system view, return user view with Ctrl+Z.")
        session.mode = "system"

    def cmd_quit(self, session: Session, args) -> None:
        if session.mode == "ospf-area":
            session.mode = "ospf"
        elif session.mode in ("interface", "vlan", "ospf", "bgp", "bfd-view"):
            session.mode = "system"
        elif session.mode == "system":
            session.mode = "user"
        else:
            session.done = True

    def cmd_return(self, session: Session, args) -> None:
        session.mode = "user"

    def cmd_save(self, session: Session, args) -> None:
        session.write("The current configuration will be written to the device.")
        session.write("Info: The configuration was saved successfully.")

    def cmd_display_license(self, session: Session, args) -> None:
        session.write("Active License   : flash:/license.dat")
        session.write("License state    : Normal")
        session.write(f"{'Item name':<28}{'Item version':<15}{'Value':<8}Description")
        session.write(f"{'LCR5S00NE4001':<28}{'1.0':<15}{'1':<8}NE40E Basic Software")
        session.write(f"{'LCR5S00L3VP01':<28}{'1.0':<15}{'1':<8}L3VPN Function")

    def cmd_display_device(self, session: Session, args) -> None:
        session.write(f"{self.model}'s Device status:")
        session.write(f"{'Slot':<6}{'Sub':<5}{'Type':<14}{'Online':<9}"
                      f"{'Power':<9}{'Register':<11}{'Status':<9}Role")
        session.write("-" * 70)
        session.write(f"{'1':<6}{'--':<5}{'LPUF-120':<14}{'Present':<9}"
                      f"{'PowerOn':<9}{'Registered':<11}{'Normal':<9}NA")
        session.write(f"{'9':<6}{'--':<5}{'MPUA':<14}{'Present':<9}"
                      f"{'PowerOn':<9}{'Registered':<11}{'Normal':<9}Master")

    # -- routing protocols / BFD -----------------------------------------

    def cmd_ospf_view(self, session: Session, args) -> None:
        try:
            pid = int(args["pid"])
        except ValueError:
            self.error_invalid(session, args["pid"], 0)
            return
        self.device.ospf["process"] = pid
        session.ctx["ospf_pid"] = pid
        session.mode = "ospf"

    def cmd_undo_ospf(self, session: Session, args) -> None:
        session.write("Warning: The OSPF process will be deleted. Continue?[Y/N]:")

        def confirm(line: str) -> None:
            if line.strip().lower() not in ("y", "yes"):
                return
            self.device.ospf = {"process": None, "router_id": None, "areas": {}}
        session.pending_confirm = confirm

    def cmd_ospf_area(self, session: Session, args) -> None:
        from ..state import parse_area
        try:
            session.ctx["ospf_area"] = parse_area(args["area"])
        except ValueError:
            self.error_invalid(session, args["area"], 0)
            return
        session.mode = "ospf-area"

    def cmd_ospf_network(self, session: Session, args) -> None:
        from ..state import wildcard_to_prefixlen
        try:
            prefixlen = wildcard_to_prefixlen(args["wildcard"])
            net = ipaddress.ip_network(f"{args['addr']}/{prefixlen}",
                                       strict=False)
        except ValueError:
            self.error_invalid(session, args["addr"], 0)
            return
        area = session.ctx["ospf_area"]
        for iface in self.device.interfaces.values():
            if iface.ip and ipaddress.ip_address(iface.ip) in net:
                self.device.ospf["areas"][iface.name] = area

    def cmd_bgp_view(self, session: Session, args) -> None:
        try:
            asn = int(args["asn"])
        except ValueError:
            self.error_invalid(session, args["asn"], 0)
            return
        if (self.device.bgp["asn"] is not None
                and self.device.bgp["asn"] != asn):
            session.write("Error: The BGP is already running with another AS number.")
            return
        self.device.bgp["asn"] = asn
        session.mode = "bgp"

    def cmd_undo_bgp(self, session: Session, args) -> None:
        session.write("Warning: All BGP configurations will be deleted. Continue?[Y/N]:")

        def confirm(line: str) -> None:
            if line.strip().lower() not in ("y", "yes"):
                return
            self.device.bgp = {"asn": None, "router_id": None, "neighbors": {}}
        session.pending_confirm = confirm

    def cmd_bgp_peer(self, session: Session, args) -> None:
        try:
            ipaddress.ip_address(args["ip"])
            remote_as = int(args["asn"])
        except ValueError:
            self.error_invalid(session, args["ip"], 0)
            return
        self.device.bgp["neighbors"][args["ip"]] = remote_as

    def cmd_undo_bgp_peer(self, session: Session, args) -> None:
        self.device.bgp["neighbors"].pop(args["ip"], None)

    def cmd_bgp_router_id(self, session: Session, args) -> None:
        self.device.bgp["router_id"] = args["rid"]

    def cmd_bfd_view(self, session: Session, args) -> None:
        self.bfd_enabled = True
        session.mode = "bfd-view"

    def cmd_if_ospf_bfd(self, session: Session, args) -> None:
        if not self.bfd_enabled:
            session.write("Error: Please enable BFD in the system view first.")
            return
        self.device.get_interface(session.ctx["ifname"]).bfd = True

    def cmd_if_undo_bfd(self, session: Session, args) -> None:
        self.device.get_interface(session.ctx["ifname"]).bfd = False

    def cmd_display_ospf_peer(self, session: Session, args) -> None:
        from ..state import area_to_dotted
        d = self.device
        if d.ospf["process"] is None:
            session.write("Info: OSPF process is not enabled.")
            return
        rid = d.effective_router_id(d.ospf)
        session.write(f"\t OSPF Process {d.ospf['process']} with Router ID {rid}")
        session.write("\t\t Neighbors")
        session.write("")
        for nb in d.ospf_neighbors():
            session.write(f" Area {area_to_dotted(nb['area'])} interface "
                          f"{nb['local_ip']}({nb['iface']})'s neighbors")
            session.write(f" Router ID: {nb['router_id']}   Address: {nb['peer_ip']}")
            session.write("   State: Full  Mode:Nbr is  Master  Priority: 1")
            session.write(f"   DR: {nb['peer_ip']}  BDR: {nb['local_ip']}  MTU: 0")
            session.write("   Neighbor is up for 00:05:00")
            session.write("")

    def cmd_display_bgp_peer(self, session: Session, args) -> None:
        d = self.device
        if d.bgp["asn"] is None:
            session.write("Info: BGP is not enabled.")
            return
        rid = d.effective_router_id(d.bgp)
        states = {ip: d.bgp_neighbor_state(ip, ras)
                  for ip, ras in d.bgp["neighbors"].items()}
        established = sum(1 for s, _ in states.values() if s == "Established")
        session.write(f" BGP local router ID : {rid}")
        session.write(f" Local AS number : {d.bgp['asn']}")
        session.write(f" Total number of peers : {len(states)}\t\t "
                      f"Peers in established state : {established}")
        session.write("")
        session.write(f"  {'Peer':<17}{'V':<3}{'AS':>10}{'MsgRcvd':>9}"
                      f"{'MsgSent':>9}{'OutQ':>6}  {'Up/Down':<10}"
                      f"{'State':<13}PrefRcv")
        for peer_ip in sorted(d.bgp["neighbors"]):
            state, prefixes = states[peer_ip]
            state_txt = "Established" if state == "Established" else "Active"
            updown = "00:05:00" if state == "Established" else "00:00:00"
            session.write(f"  {peer_ip:<17}{'4':<3}"
                          f"{d.bgp['neighbors'][peer_ip]:>10}{'10':>9}"
                          f"{'12':>9}{'0':>6}  {updown:<10}{state_txt:<13}"
                          f"{prefixes}")

    def cmd_display_bfd(self, session: Session, args) -> None:
        sessions = self.device.bfd_sessions()
        if not self.bfd_enabled or not sessions:
            session.write("Info: No BFD session exists.")
            return
        session.write("-" * 80)
        session.write(f"{'Local':<7}{'Remote':<8}{'PeerIpAddr':<17}"
                      f"{'State':<10}{'Type':<12}InterfaceName")
        session.write("-" * 80)
        for i, sess in enumerate(sessions, 1):
            session.write(f"{16384 + i:<7}{16384 + i:<8}{sess['peer_ip']:<17}"
                          f"{'Up':<10}{'S_IP_IF':<12}{sess['iface']}")
        session.write("-" * 80)
        session.write(f"     Total UP/DOWN Session Number : {len(sessions)}/0")

    def cmd_reboot(self, session: Session, args) -> None:
        session.write("Info: The system is now comparing the configuration, "
                      "please wait.")
        session.write("Warning: All the configuration will be saved to the "
                      "configuration file for the next startup. Continue? [Y/N]:")

        def confirm(line: str) -> None:
            if line.strip().lower() not in ("y", "yes"):
                return
            import time as _time
            self.device.boot_time = _time.time()
            session.write("Info: system is rebooting, please wait...")
            session.done = True
        session.pending_confirm = confirm

    # -- display handlers -------------------------------------------------

    def cmd_display_version(self, session: Session, args) -> None:
        d = self.device
        session.write_block(f"""\
Huawei Versatile Routing Platform Software
VRP (R) software, Version {self.version}
Copyright (C) 2012-2023 Huawei Technologies Co., Ltd.
HUAWEI {self.model} uptime is {d.uptime_text()}

BKP 0 version information:
  PCB     Version : CX68BKP01B REV B
  MPU Slot Quantity : 2
  LPU Slot Quantity : 8
""")

    def cmd_display_ip_int_brief(self, session: Session, args) -> None:
        ifaces = self.device.sorted_interfaces()
        assigned = len([i for i in ifaces if i.ip])
        session.write("*down: administratively down")
        session.write("^down: standby")
        session.write("(l): loopback")
        session.write(f"The number of interface that is UP in Physical is {len([i for i in ifaces if i.oper_up])}")
        session.write(f"The number of interface that is DOWN in Physical is {len([i for i in ifaces if not i.oper_up])}")
        session.write("")
        session.write(f"{'Interface':<28}{'IP Address/Mask':<20}{'Physical':<10}Protocol")
        for iface in ifaces:
            addr = iface.cidr or "unassigned"
            phys = "up" if iface.admin_up else "*down"
            proto = "up" if iface.oper_up else "down"
            session.write(f"{iface.name:<28}{addr:<20}{phys:<10}{proto}")

    def cmd_display_interface(self, session: Session, args) -> None:
        target = None
        if "ifname" in args:
            target = expand(args["ifname"], IF_PREFIXES)
            if target is None:
                self.error_invalid(session, args["ifname"], 0)
                return
        for iface in self.device.sorted_interfaces():
            if target and iface.name.lower() != target.lower():
                continue
            phys = "UP" if iface.admin_up else "Administratively DOWN"
            session.write(f"{iface.name} current state : {phys}")
            session.write(f"Line protocol current state : {'UP' if iface.oper_up else 'DOWN'}")
            if iface.description:
                session.write(f"Description:{iface.description}")
            session.write(f"The Maximum Transmit Unit is {iface.mtu}")
            if iface.cidr:
                session.write(f"Internet Address is {iface.cidr}")
            session.write(f"Hardware address is {iface.mac.replace(':', '')[:4]}-{iface.mac.replace(':', '')[4:8]}-{iface.mac.replace(':', '')[8:]}")
            session.write("")

    def cmd_display_current(self, session: Session, args) -> None:
        d = self.device
        session.write("#")
        session.write(f"sysname {d.hostname}")
        session.write("#")
        for vid in sorted(d.vlans):
            if vid == 1:
                continue
            session.write(f"vlan {vid}")
            if not d.vlans[vid].startswith("VLAN"):
                session.write(f" name {d.vlans[vid]}")
            session.write("#")
        if self.bfd_enabled:
            session.write("bfd")
            session.write("#")
        for iface in d.sorted_interfaces():
            session.write(f"interface {iface.name}")
            if iface.description:
                session.write(f" description {iface.description}")
            if iface.ip:
                session.write(f" ip address {iface.ip} {iface.netmask}")
            if iface.bfd:
                session.write(" ospf bfd enable")
            if not iface.admin_up:
                session.write(" shutdown")
            session.write("#")
        if d.bgp["asn"] is not None:
            session.write(f"bgp {d.bgp['asn']}")
            if d.bgp["router_id"]:
                session.write(f" router-id {d.bgp['router_id']}")
            for peer_ip in sorted(d.bgp["neighbors"]):
                session.write(f" peer {peer_ip} as-number "
                              f"{d.bgp['neighbors'][peer_ip]}")
            session.write("#")
        if d.ospf["process"] is not None:
            from ..state import area_to_dotted, wildcard_to_prefixlen
            session.write(f"ospf {d.ospf['process']}")
            by_area = {}
            for ifname, area in d.ospf["areas"].items():
                by_area.setdefault(area, []).append(ifname)
            for area in sorted(by_area):
                session.write(f" area {area_to_dotted(area)}")
                emitted = set()
                for ifname in sorted(by_area[area]):
                    iface = d.get_interface(ifname)
                    if iface is None or iface.network() is None:
                        continue
                    net = iface.network()
                    if str(net) in emitted:
                        continue
                    emitted.add(str(net))
                    session.write(f"  network {net.network_address} {net.hostmask}")
            session.write("#")
        for route in d.static_routes:
            net = ipaddress.ip_network(route.network)
            session.write(f"ip route-static {net.network_address} {net.netmask} {route.next_hop}")
        session.write("#")
        session.write("return")

    def cmd_display_routing(self, session: Session, args) -> None:
        session.write("Route Flags: R - relay, D - download to fib")
        session.write("-" * 70)
        session.write("Routing Tables: Public")
        rows = []
        for iface in self.device.sorted_interfaces():
            net = iface.network()
            if net is None or not iface.oper_up:
                continue
            rows.append((str(net), "Direct", "0", iface.ip, iface.name))
            rows.append((f"{iface.ip}/32", "Direct", "0", "127.0.0.1", iface.name))
        for r in self.device.static_routes:
            rows.append((r.network, "Static", "60", r.next_hop, ""))
        for net, via, ifname in self.device.ospf_routes():
            rows.append((net, "OSPF", "10", via, ifname))
        session.write(f"         Destinations : {len(rows)}        Routes : {len(rows)}")
        session.write("")
        session.write(f"{'Destination/Mask':<20}{'Proto':<8}{'Pre':<5}{'NextHop':<17}Interface")
        for dest, proto, pre, nh, ifname in rows:
            session.write(f"{dest:<20}{proto:<8}{pre:<5}{nh:<17}{ifname}")

    def cmd_display_vlan(self, session: Session, args) -> None:
        session.write(f"The total number of vlans is : {len(self.device.vlans)}")
        session.write("-" * 50)
        for vid in sorted(self.device.vlans):
            session.write(f"VLAN ID: {vid:<6} Name: {self.device.vlans[vid]}")

    # -- ping -------------------------------------------------------------

    def cmd_ping(self, session: Session, args) -> None:
        target = args["target"]
        ok = self.ping_reachable(target)
        session.write(f"  PING {target}: 56  data bytes, press CTRL_C to break")
        if ok:
            for seq in range(1, 6):
                session.write(f"    Reply from {target}: bytes=56 Sequence={seq} ttl=255 time=2 ms")
            session.write("")
            session.write(f"  --- {target} ping statistics ---")
            session.write("    5 packet(s) transmitted")
            session.write("    5 packet(s) received")
            session.write("    0.00% packet loss")
            session.write("    round-trip min/avg/max = 1/2/2 ms")
        else:
            for _ in range(5):
                session.write("    Request time out")
            session.write("")
            session.write(f"  --- {target} ping statistics ---")
            session.write("    5 packet(s) transmitted")
            session.write("    0 packet(s) received")
            session.write("    100.00% packet loss")

    # -- config handlers --------------------------------------------------

    def cmd_sysname(self, session: Session, args) -> None:
        self.device.hostname = args["name"]

    def cmd_interface(self, session: Session, args) -> None:
        full = expand(args["ifname"], IF_PREFIXES)
        if full is None:
            self.error_invalid(session, args["ifname"], 0)
            return
        iface = self.device.get_interface(full, create=True)
        session.ctx["ifname"] = iface.name
        session.mode = "interface"

    def cmd_ip_address(self, session: Session, args) -> None:
        iface = self.device.get_interface(session.ctx["ifname"])
        try:
            prefixlen = _mask_to_prefixlen(args["mask"])
            iface.set_address(args["ip"], prefixlen)
        except ValueError:
            session.write("Error: The specified IP address is invalid.")

    def cmd_undo_ip_address(self, session: Session, args) -> None:
        self.device.get_interface(session.ctx["ifname"]).clear_address()

    def cmd_shutdown(self, session: Session, args) -> None:
        self.device.get_interface(session.ctx["ifname"]).admin_up = False

    def cmd_undo_shutdown(self, session: Session, args) -> None:
        self.device.get_interface(session.ctx["ifname"]).admin_up = True

    def cmd_description(self, session: Session, args) -> None:
        self.device.get_interface(session.ctx["ifname"]).description = args["text"]

    def cmd_undo_description(self, session: Session, args) -> None:
        self.device.get_interface(session.ctx["ifname"]).description = ""

    def cmd_vlan(self, session: Session, args) -> None:
        try:
            vid = int(args["vlanid"])
        except ValueError:
            self.error_invalid(session, args["vlanid"], 0)
            return
        if not 1 <= vid <= 4094:
            session.write("Error: The VLAN ID is invalid.")
            return
        self.device.vlans.setdefault(vid, f"VLAN {vid:04d}")
        session.ctx["vlanid"] = vid
        session.mode = "vlan"

    def cmd_undo_vlan(self, session: Session, args) -> None:
        try:
            vid = int(args["vlanid"])
        except ValueError:
            self.error_invalid(session, args["vlanid"], 0)
            return
        if vid == 1:
            session.write("Error: The default VLAN cannot be deleted.")
            return
        self.device.vlans.pop(vid, None)

    def cmd_vlan_name(self, session: Session, args) -> None:
        self.device.vlans[session.ctx["vlanid"]] = args["vlanname"]

    def cmd_ip_route(self, session: Session, args) -> None:
        try:
            net = ipaddress.ip_network(f"{args['network']}/{args['mask']}")
            ipaddress.ip_address(args["nexthop"])
        except ValueError:
            session.write("Error: The destination address is invalid.")
            return
        self.device.static_routes.append(StaticRoute(str(net), args["nexthop"]))

    def cmd_undo_ip_route(self, session: Session, args) -> None:
        try:
            net = str(ipaddress.ip_network(f"{args['network']}/{args['mask']}"))
        except ValueError:
            session.write("Error: The destination address is invalid.")
            return
        self.device.static_routes = [
            r for r in self.device.static_routes
            if not (r.network == net and r.next_hop == args["nexthop"])
        ]
