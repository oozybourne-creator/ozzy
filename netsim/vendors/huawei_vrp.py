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

    # -- session ----------------------------------------------------------

    def initial_mode(self) -> str:
        return "user"

    def prompt(self, session: Session) -> str:
        h = self.device.hostname
        if session.mode == "user":
            return f"<{h}>"
        if session.mode == "system":
            return f"[{h}]"
        if session.mode == "interface":
            return f"[{h}-{session.ctx['ifname']}]"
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
        anyview = ["user", "system", "interface", "vlan"]
        showable = ["user", "system", "interface", "vlan"]

        add("system-view", self.cmd_system_view, "Enter system view", user)
        add("quit", self.cmd_quit, "Exit from current mode and enter prior mode", anyview)
        add("return", self.cmd_return, "Exit to user view", ["system", "interface", "vlan"])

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
        add("reboot", self.cmd_reboot, "Reboot the device", user)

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
        if session.mode in ("interface", "vlan"):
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
        for iface in d.sorted_interfaces():
            session.write(f"interface {iface.name}")
            if iface.description:
                session.write(f" description {iface.description}")
            if iface.ip:
                session.write(f" ip address {iface.ip} {iface.netmask}")
            if not iface.admin_up:
                session.write(" shutdown")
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
