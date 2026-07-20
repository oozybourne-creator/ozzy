"""Cisco IOS personality."""

from __future__ import annotations

import ipaddress
from typing import Dict

from ..engine import Session
from .base import Personality
from .ifnames import expand

MODES = ("exec", "priv", "config", "config-if", "config-vlan")
CONFIG_MODES = ("config", "config-if", "config-vlan")

IF_PREFIXES = ("GigabitEthernet", "FastEthernet", "TenGigabitEthernet",
               "Ethernet", "Loopback", "Vlan", "Serial")


def _mask_to_prefixlen(mask: str) -> int:
    return ipaddress.ip_network(f"0.0.0.0/{mask}").prefixlen


class CiscoIOS(Personality):
    name = "cisco_ios"
    display_name = "Cisco IOS"
    default_interfaces = ("GigabitEthernet0/0", "GigabitEthernet0/1",
                          "GigabitEthernet0/2", "Loopback0")
    version = "15.9(3)M6"
    model = "CSR1000V"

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

    # -- mode handlers ----------------------------------------------------

    def cmd_enable(self, session: Session, args) -> None:
        session.mode = "priv"

    def cmd_disable(self, session: Session, args) -> None:
        session.mode = "exec"

    def cmd_conf_t(self, session: Session, args) -> None:
        session.write("Enter configuration commands, one per line.  End with CNTL/Z.")
        session.mode = "config"

    def cmd_exit(self, session: Session, args) -> None:
        if session.mode in ("config-if", "config-vlan"):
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

    # -- show handlers ----------------------------------------------------

    def cmd_show_version(self, session: Session, args) -> None:
        d = self.device
        session.write_block(f"""\
Cisco IOS Software, {self.model} Software (X86_64_LINUX_IOSD-UNIVERSALK9-M), Version {self.version}, RELEASE SOFTWARE (fc2)
Technical Support: http://www.cisco.com/techsupport
Copyright (c) 1986-2023 by Cisco Systems, Inc.

{d.hostname} uptime is {d.uptime_text()}
System image file is "bootflash:packages.conf"

cisco {self.model} (VXE) processor with 2190795K/3075K bytes of memory.
{len([i for i in d.interfaces if i.startswith('Gig')])} Gigabit Ethernet interfaces
32768K bytes of non-volatile configuration memory.

Configuration register is 0x2102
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
            if iface.ip:
                session.write(f" ip address {iface.ip} {iface.netmask}")
            else:
                session.write(" no ip address")
            if not iface.admin_up:
                session.write(" shutdown")
            session.write("!")
        for route in d.static_routes:
            net = ipaddress.ip_network(route.network)
            session.write(f"ip route {net.network_address} {net.netmask} {route.next_hop}")
        session.write("!")
        session.write("end")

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
