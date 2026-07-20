"""Fortinet FortiOS personality.

FortiOS uses a section-based configuration CLI: ``config system interface``
opens a table, ``edit port1`` opens an entry, ``set ...`` stages values,
and ``next`` / ``end`` commit them (``abort`` discards).  This personality
reproduces that staging behaviour on top of the shared device state.
"""

from __future__ import annotations

import ipaddress
from typing import Dict

from ..engine import Session
from ..state import StaticRoute
from .base import HardwareProfile, Personality

MODES = ("top", "if_config", "if_edit", "global_config",
         "static_config", "static_edit")

_FORTIOS_VERSIONS = ("v7.4.4,build2662,240514",
                     "v7.2.8,build1639,240502",
                     "v7.0.14,build0601,240320")


def _mask_to_prefixlen(mask: str) -> int:
    return ipaddress.ip_network(f"0.0.0.0/{mask}").prefixlen


class FortiOS(Personality):
    name = "fortios"
    display_name = "Fortinet FortiOS"

    profiles = {
        "fortigate-vm64": HardwareProfile(
            key="fortigate-vm64", model="FortiGate-VM64",
            interfaces=("port1", "port2", "port3", "port4"),
            versions=_FORTIOS_VERSIONS,
            aliases=("vm64", "fgvm64")),
        "fortigate-100f": HardwareProfile(
            key="fortigate-100f", model="FortiGate-100F",
            interfaces=("wan1", "wan2", "dmz", "mgmt")
                       + tuple(f"port{i}" for i in range(1, 17)),
            versions=_FORTIOS_VERSIONS,
            aliases=("100f", "fg100f")),
    }
    default_profile = "fortigate-vm64"

    def __init__(self, device, model=None, os_version=None):
        # seq -> StaticRoute, mirrors device.static_routes for edit/delete
        self._route_seqs: Dict[int, StaticRoute] = {}
        # firewall objects: name -> {"subnet": "a.b.c.d mask"}
        self.addresses: Dict[str, dict] = {"all": {"subnet": "0.0.0.0 0.0.0.0"}}
        # policy id -> attribute dict
        self.policies: Dict[int, dict] = {}
        super().__init__(device, model=model, os_version=os_version)

    # -- session ----------------------------------------------------------

    def initial_mode(self) -> str:
        return "top"

    def prompt(self, session: Session) -> str:
        h = self.device.hostname
        mode = session.mode
        if mode == "top":
            return f"{h} # "
        if mode == "if_config":
            return f"{h} (interface) # "
        if mode == "if_edit":
            return f"{h} ({session.ctx['edit_name']}) # "
        if mode == "global_config":
            return f"{h} (global) # "
        if mode == "static_config":
            return f"{h} (static) # "
        if mode == "static_edit":
            return f"{h} ({session.ctx['edit_seq']}) # "
        if mode == "fwaddr_config":
            return f"{h} (address) # "
        if mode == "fwaddr_edit":
            return f"{h} ({session.ctx['addr_name']}) # "
        if mode == "fwpol_config":
            return f"{h} (policy) # "
        return f"{h} ({session.ctx['pol_id']}) # "

    def banner(self) -> str:
        return ""

    # -- errors -----------------------------------------------------------

    def error_invalid(self, session: Session, line: str, caret: int) -> None:
        rest = line[caret:].split()
        token = rest[0] if rest else line
        session.write(f"command parse error before '{token}'")
        session.write("Command fail. Return code -160")

    def error_incomplete(self, session: Session, line: str) -> None:
        session.write("command parse error before '\\n'")
        session.write("Command fail. Return code -160")

    def error_ambiguous(self, session: Session, line: str, token: str) -> None:
        session.write(f"Ambiguous command before '{token}'")
        session.write("Command fail. Return code -160")

    def render_help(self, session: Session, options: Dict[str, str],
                    completing_word: bool) -> None:
        for word in sorted(options):
            label = "<value>" if word in ("WORD", "LINE") else word
            session.write(f"{label:<20}{options[word]}".rstrip())
        session.write("")

    # -- command registration --------------------------------------------

    def register_commands(self) -> None:
        add = self.engine.add
        top = ["top"]
        add("config system interface", self.cmd_config_interface, "Configure interfaces.", top)
        add("config system global", self.cmd_config_global, "Configure global attributes.", top)
        add("config router static", self.cmd_config_static, "Configure static routes.", top)
        add("get system status", self.cmd_get_status, "System status.", top)
        add("get system interface", self.cmd_get_interface, "Interface settings.", top)
        add("show system interface", self.cmd_show_interface_section, "Interface configuration.", top)
        add("show full-configuration", self.cmd_show_full, "Full configuration.", top)
        add("get router info routing-table all", self.cmd_get_routing_table, "All entries in the routing table.", top)
        add("execute ping <target>", self.cmd_ping, "Ping host.", top)
        add("execute traceroute <target>", self.cmd_traceroute, "Trace route to host.", top)
        add("execute reboot", self.cmd_reboot, "Reboot the system.", top)
        add("get system performance status", self.cmd_perf_status, "Performance status.", top)
        add("config firewall address", self.cmd_config_fwaddr, "Configure IPv4 addresses.", top)
        add("config firewall policy", self.cmd_config_fwpol, "Configure IPv4 policies.", top)
        add("show firewall address", self.cmd_show_fwaddr, "Address configuration.", top)
        add("show firewall policy", self.cmd_show_fwpol, "Policy configuration.", top)
        add("exit", self.cmd_exit_top, "Exit the CLI.", top)

        add("edit <name>", self.cmd_fwaddr_edit, "Edit address object.", ["fwaddr_config"])
        add("delete <name>", self.cmd_fwaddr_delete, "Delete address object.", ["fwaddr_config"])
        add("end", self.cmd_section_end, "End and save last config.", ["fwaddr_config", "fwpol_config"])
        add("abort", self.cmd_section_end, "End and discard last config.", ["fwaddr_config", "fwpol_config"])
        add("show", self.cmd_show_fwaddr, "Show configuration.", ["fwaddr_config"])

        add("set subnet <ip> <mask>", self.cmd_addr_set_subnet, "IP address and subnet mask.", ["fwaddr_edit"])
        add("next", self.cmd_fwaddr_next, "Save and edit next entry.", ["fwaddr_edit"])
        add("end", self.cmd_fwaddr_end, "Save and end editing.", ["fwaddr_edit"])
        add("abort", self.cmd_if_abort, "Discard and end editing.", ["fwaddr_edit"])

        add("edit <seq>", self.cmd_fwpol_edit, "Edit policy.", ["fwpol_config"])
        add("delete <seq>", self.cmd_fwpol_delete, "Delete policy.", ["fwpol_config"])
        add("show", self.cmd_show_fwpol, "Show configuration.", ["fwpol_config"])

        pol_edit = ["fwpol_edit"]
        add("set name <text...>", self.cmd_pol_set_name, "Policy name.", pol_edit)
        add("set srcintf <name...>", self.cmd_pol_set_srcintf, "Incoming interface.", pol_edit)
        add("set dstintf <name...>", self.cmd_pol_set_dstintf, "Outgoing interface.", pol_edit)
        add("set srcaddr <name...>", self.cmd_pol_set_srcaddr, "Source address objects.", pol_edit)
        add("set dstaddr <name...>", self.cmd_pol_set_dstaddr, "Destination address objects.", pol_edit)
        add("set action <action>", self.cmd_pol_set_action, "Policy action.", pol_edit)
        add("set schedule <name>", self.cmd_pol_set_schedule, "Schedule name.", pol_edit)
        add("set service <name...>", self.cmd_pol_set_service, "Service objects.", pol_edit)
        add("set nat <onoff>", self.cmd_pol_set_nat, "Enable/disable source NAT.", pol_edit)
        add("next", self.cmd_fwpol_next, "Save and edit next entry.", pol_edit)
        add("end", self.cmd_fwpol_end, "Save and end editing.", pol_edit)
        add("abort", self.cmd_if_abort, "Discard and end editing.", pol_edit)

        add("edit <name>", self.cmd_if_edit, "Edit interface.", ["if_config"])
        add("delete <name>", self.cmd_if_delete, "Delete interface.", ["if_config"])
        add("end", self.cmd_section_end, "End and save last config.", ["if_config", "static_config"])
        add("abort", self.cmd_section_end, "End and discard last config.", ["if_config", "static_config"])
        add("show", self.cmd_show_interface_section, "Show configuration.", ["if_config"])

        add("set ip <ip> <mask>", self.cmd_set_ip, "IP address and netmask.", ["if_edit"])
        add("unset ip", self.cmd_unset_ip, "Reset IP to default.", ["if_edit"])
        add("set description <text...>", self.cmd_set_description, "Description.", ["if_edit"])
        add("set status <status>", self.cmd_set_status, "Bring the interface up or down.", ["if_edit"])
        add("next", self.cmd_if_next, "Save and edit next entry.", ["if_edit"])
        add("end", self.cmd_if_end, "Save and end editing.", ["if_edit"])
        add("abort", self.cmd_if_abort, "Discard and end editing.", ["if_edit"])

        add("set hostname <name>", self.cmd_set_hostname, "Device hostname.", ["global_config"])
        add("end", self.cmd_global_end, "End and save config.", ["global_config"])
        add("abort", self.cmd_global_abort, "End and discard config.", ["global_config"])

        add("edit <seq>", self.cmd_static_edit, "Edit route entry.", ["static_config"])
        add("delete <seq>", self.cmd_static_delete, "Delete route entry.", ["static_config"])

        add("set dst <network> <mask>", self.cmd_set_dst, "Destination network.", ["static_edit"])
        add("set gateway <ip>", self.cmd_set_gateway, "Gateway address.", ["static_edit"])
        add("set device <port>", self.cmd_set_device, "Outgoing interface.", ["static_edit"])
        add("next", self.cmd_static_next, "Save and edit next entry.", ["static_edit"])
        add("end", self.cmd_static_end, "Save and end editing.", ["static_edit"])
        add("abort", self.cmd_static_abort, "Discard and end editing.", ["static_edit"])

    # -- section navigation ----------------------------------------------

    def cmd_config_interface(self, session: Session, args) -> None:
        session.mode = "if_config"

    def cmd_config_global(self, session: Session, args) -> None:
        session.ctx["pending_hostname"] = self.device.hostname
        session.mode = "global_config"

    def cmd_config_static(self, session: Session, args) -> None:
        session.mode = "static_config"

    def cmd_section_end(self, session: Session, args) -> None:
        session.mode = "top"

    def cmd_exit_top(self, session: Session, args) -> None:
        session.done = True

    # -- interface editing -----------------------------------------------

    def cmd_if_edit(self, session: Session, args) -> None:
        name = args["name"]
        iface = self.device.get_interface(name)
        if iface is None:
            session.write(f"new entry '{name}' added")
            pending = {"ip": None, "prefixlen": None, "description": "",
                       "admin_up": True, "new": True}
        else:
            pending = {"ip": iface.ip, "prefixlen": iface.prefixlen,
                       "description": iface.description,
                       "admin_up": iface.admin_up, "new": False}
        session.ctx["edit_name"] = name
        session.ctx["pending_iface"] = pending
        session.mode = "if_edit"

    def cmd_if_delete(self, session: Session, args) -> None:
        name = args["name"]
        iface = self.device.get_interface(name)
        if iface is None:
            session.write(f"entry not found in datasource")
            session.write(f"value parse error before '{name}'")
            session.write("Command fail. Return code -3")
            return
        del self.device.interfaces[iface.name]

    def _commit_iface(self, session: Session) -> None:
        pending = session.ctx["pending_iface"]
        iface = self.device.get_interface(session.ctx["edit_name"], create=True)
        if pending["ip"]:
            iface.set_address(pending["ip"], pending["prefixlen"])
        else:
            iface.clear_address()
        iface.description = pending["description"]
        iface.admin_up = pending["admin_up"]

    def cmd_set_ip(self, session: Session, args) -> None:
        try:
            ipaddress.ip_address(args["ip"])
            prefixlen = _mask_to_prefixlen(args["mask"])
        except ValueError:
            session.write(f"value parse error before '{args['ip']} {args['mask']}'")
            session.write("Command fail. Return code -8")
            return
        session.ctx["pending_iface"]["ip"] = args["ip"]
        session.ctx["pending_iface"]["prefixlen"] = prefixlen

    def cmd_unset_ip(self, session: Session, args) -> None:
        session.ctx["pending_iface"]["ip"] = None
        session.ctx["pending_iface"]["prefixlen"] = None

    def cmd_set_description(self, session: Session, args) -> None:
        session.ctx["pending_iface"]["description"] = args["text"].strip('"')

    def cmd_set_status(self, session: Session, args) -> None:
        status = args["status"].lower()
        if status not in ("up", "down"):
            session.write(f"value parse error before '{args['status']}'")
            session.write("Command fail. Return code -8")
            return
        session.ctx["pending_iface"]["admin_up"] = status == "up"

    def cmd_if_next(self, session: Session, args) -> None:
        self._commit_iface(session)
        session.mode = "if_config"

    def cmd_if_end(self, session: Session, args) -> None:
        self._commit_iface(session)
        session.mode = "top"

    def cmd_if_abort(self, session: Session, args) -> None:
        session.mode = "top"

    # -- system global ----------------------------------------------------

    def cmd_set_hostname(self, session: Session, args) -> None:
        session.ctx["pending_hostname"] = args["name"].strip('"')

    def cmd_global_end(self, session: Session, args) -> None:
        self.device.hostname = session.ctx["pending_hostname"]
        session.mode = "top"

    def cmd_global_abort(self, session: Session, args) -> None:
        session.mode = "top"

    # -- static routes -----------------------------------------------------

    def cmd_static_edit(self, session: Session, args) -> None:
        try:
            seq = int(args["seq"])
        except ValueError:
            session.write(f"value parse error before '{args['seq']}'")
            session.write("Command fail. Return code -8")
            return
        if seq not in self._route_seqs:
            session.write(f"new entry '{seq}' added")
        existing = self._route_seqs.get(seq)
        session.ctx["edit_seq"] = seq
        session.ctx["pending_route"] = {
            "dst": existing.network if existing else "0.0.0.0/0",
            "gateway": existing.next_hop if existing else None,
        }
        session.mode = "static_edit"

    def cmd_static_delete(self, session: Session, args) -> None:
        try:
            seq = int(args["seq"])
        except ValueError:
            return
        route = self._route_seqs.pop(seq, None)
        if route is not None and route in self.device.static_routes:
            self.device.static_routes.remove(route)

    def cmd_set_dst(self, session: Session, args) -> None:
        try:
            net = ipaddress.ip_network(f"{args['network']}/{args['mask']}")
        except ValueError:
            session.write(f"value parse error before '{args['network']}'")
            session.write("Command fail. Return code -8")
            return
        session.ctx["pending_route"]["dst"] = str(net)

    def cmd_set_gateway(self, session: Session, args) -> None:
        try:
            ipaddress.ip_address(args["ip"])
        except ValueError:
            session.write(f"value parse error before '{args['ip']}'")
            session.write("Command fail. Return code -8")
            return
        session.ctx["pending_route"]["gateway"] = args["ip"]

    def cmd_set_device(self, session: Session, args) -> None:
        pass  # accepted for realism; reachability derives from links

    def _commit_route(self, session: Session) -> None:
        pending = session.ctx["pending_route"]
        if pending["gateway"] is None:
            return
        seq = session.ctx["edit_seq"]
        old = self._route_seqs.get(seq)
        if old is not None and old in self.device.static_routes:
            self.device.static_routes.remove(old)
        route = StaticRoute(pending["dst"], pending["gateway"])
        self._route_seqs[seq] = route
        self.device.static_routes.append(route)

    def cmd_static_next(self, session: Session, args) -> None:
        self._commit_route(session)
        session.mode = "static_config"

    def cmd_static_end(self, session: Session, args) -> None:
        self._commit_route(session)
        session.mode = "top"

    def cmd_static_abort(self, session: Session, args) -> None:
        session.mode = "top"

    # -- firewall address objects ----------------------------------------

    def cmd_config_fwaddr(self, session: Session, args) -> None:
        session.mode = "fwaddr_config"

    def cmd_fwaddr_edit(self, session: Session, args) -> None:
        name = args["name"].strip('"')
        if name not in self.addresses:
            session.write(f"new entry '{name}' added")
        session.ctx["addr_name"] = name
        session.ctx["pending_addr"] = dict(
            self.addresses.get(name, {"subnet": "0.0.0.0 0.0.0.0"}))
        session.mode = "fwaddr_edit"

    def cmd_fwaddr_delete(self, session: Session, args) -> None:
        name = args["name"].strip('"')
        if name == "all":
            session.write("Cannot delete default entry 'all'.")
            session.write("Command fail. Return code -23")
            return
        used = [pid for pid, pol in self.policies.items()
                if name in pol["srcaddr"] + pol["dstaddr"]]
        if used:
            session.write(f"This object is currently in use by policy {used[0]}.")
            session.write("Command fail. Return code -23")
            return
        self.addresses.pop(name, None)

    def cmd_addr_set_subnet(self, session: Session, args) -> None:
        try:
            ipaddress.ip_network(f"{args['ip']}/{args['mask']}", strict=False)
        except ValueError:
            session.write(f"value parse error before '{args['ip']}'")
            session.write("Command fail. Return code -8")
            return
        session.ctx["pending_addr"]["subnet"] = f"{args['ip']} {args['mask']}"

    def _commit_addr(self, session: Session) -> None:
        self.addresses[session.ctx["addr_name"]] = session.ctx["pending_addr"]

    def cmd_fwaddr_next(self, session: Session, args) -> None:
        self._commit_addr(session)
        session.mode = "fwaddr_config"

    def cmd_fwaddr_end(self, session: Session, args) -> None:
        self._commit_addr(session)
        session.mode = "top"

    def cmd_show_fwaddr(self, session: Session, args) -> None:
        session.write("config firewall address")
        for name in sorted(self.addresses):
            session.write(f"    edit \"{name}\"")
            session.write(f"        set subnet {self.addresses[name]['subnet']}")
            session.write("    next")
        session.write("end")

    # -- firewall policies -------------------------------------------------

    _POLICY_REQUIRED = ("srcintf", "dstintf", "srcaddr", "dstaddr",
                        "schedule", "service")

    def cmd_config_fwpol(self, session: Session, args) -> None:
        session.mode = "fwpol_config"

    def cmd_fwpol_edit(self, session: Session, args) -> None:
        try:
            pid = int(args["seq"])
        except ValueError:
            session.write(f"value parse error before '{args['seq']}'")
            session.write("Command fail. Return code -8")
            return
        if pid not in self.policies:
            session.write(f"new entry '{pid}' added")
            pending = {"name": "", "srcintf": [], "dstintf": [],
                       "srcaddr": [], "dstaddr": [], "action": "deny",
                       "schedule": "", "service": [], "nat": False}
        else:
            pending = {k: (list(v) if isinstance(v, list) else v)
                       for k, v in self.policies[pid].items()}
        session.ctx["pol_id"] = pid
        session.ctx["pending_pol"] = pending
        session.mode = "fwpol_edit"

    def cmd_fwpol_delete(self, session: Session, args) -> None:
        try:
            self.policies.pop(int(args["seq"]), None)
        except ValueError:
            pass

    def _datasource_error(self, session: Session, value: str) -> None:
        session.write("entry not found in datasource")
        session.write(f"value parse error before '{value}'")
        session.write("Command fail. Return code -3")

    def _set_pol_intf(self, session: Session, field: str, raw: str) -> None:
        names = [n.strip('"') for n in raw.split()]
        for n in names:
            if n != "any" and self.device.get_interface(n) is None:
                self._datasource_error(session, n)
                return
        session.ctx["pending_pol"][field] = names

    def _set_pol_addr(self, session: Session, field: str, raw: str) -> None:
        names = [n.strip('"') for n in raw.split()]
        for n in names:
            if n not in self.addresses:
                self._datasource_error(session, n)
                return
        session.ctx["pending_pol"][field] = names

    def cmd_pol_set_name(self, session: Session, args) -> None:
        session.ctx["pending_pol"]["name"] = args["text"].strip('"')

    def cmd_pol_set_srcintf(self, session: Session, args) -> None:
        self._set_pol_intf(session, "srcintf", args["name"])

    def cmd_pol_set_dstintf(self, session: Session, args) -> None:
        self._set_pol_intf(session, "dstintf", args["name"])

    def cmd_pol_set_srcaddr(self, session: Session, args) -> None:
        self._set_pol_addr(session, "srcaddr", args["name"])

    def cmd_pol_set_dstaddr(self, session: Session, args) -> None:
        self._set_pol_addr(session, "dstaddr", args["name"])

    def cmd_pol_set_action(self, session: Session, args) -> None:
        action = args["action"].lower()
        if action not in ("accept", "deny", "ipsec"):
            session.write(f"value parse error before '{args['action']}'")
            session.write("Command fail. Return code -8")
            return
        session.ctx["pending_pol"]["action"] = action

    def cmd_pol_set_schedule(self, session: Session, args) -> None:
        session.ctx["pending_pol"]["schedule"] = args["name"].strip('"')

    def cmd_pol_set_service(self, session: Session, args) -> None:
        session.ctx["pending_pol"]["service"] = \
            [n.strip('"') for n in args["name"].split()]

    def cmd_pol_set_nat(self, session: Session, args) -> None:
        onoff = args["onoff"].lower()
        if onoff not in ("enable", "disable"):
            session.write(f"value parse error before '{args['onoff']}'")
            session.write("Command fail. Return code -8")
            return
        session.ctx["pending_pol"]["nat"] = onoff == "enable"

    def _commit_policy(self, session: Session) -> bool:
        pending = session.ctx["pending_pol"]
        for attr in self._POLICY_REQUIRED:
            if not pending[attr]:
                session.write(f"Attribute '{attr}' MUST be set.")
                session.write("Command fail. Return code -56")
                return False
        self.policies[session.ctx["pol_id"]] = pending
        return True

    def cmd_fwpol_next(self, session: Session, args) -> None:
        if self._commit_policy(session):
            session.mode = "fwpol_config"

    def cmd_fwpol_end(self, session: Session, args) -> None:
        if self._commit_policy(session):
            session.mode = "top"

    def cmd_show_fwpol(self, session: Session, args) -> None:
        session.write("config firewall policy")
        for pid in sorted(self.policies):
            pol = self.policies[pid]
            session.write(f"    edit {pid}")
            if pol["name"]:
                session.write(f"        set name \"{pol['name']}\"")
            for attr in ("srcintf", "dstintf", "srcaddr", "dstaddr"):
                quoted = " ".join(f'"{n}"' for n in pol[attr])
                session.write(f"        set {attr} {quoted}")
            session.write(f"        set action {pol['action']}")
            session.write(f"        set schedule \"{pol['schedule']}\"")
            services = " ".join(f'"{n}"' for n in pol["service"])
            session.write(f"        set service {services}")
            if pol["nat"]:
                session.write("        set nat enable")
            session.write("    next")
        session.write("end")

    # -- execute / performance -------------------------------------------

    def cmd_reboot(self, session: Session, args) -> None:
        session.write("This operation will reboot the system !")
        session.write("Do you want to continue? (y/n)")

        def confirm(line: str) -> None:
            if line.strip().lower() not in ("y", "yes"):
                return
            import time as _time
            self.device.boot_time = _time.time()
            session.write("")
            session.write("System is rebooting...")
            session.done = True
        session.pending_confirm = confirm

    def cmd_perf_status(self, session: Session, args) -> None:
        d = self.device
        mins = d.uptime_seconds() // 60
        session.write("CPU states: 0% user 0% system 0% nice 100% idle "
                      "0% iowait 0% irq 0% softirq")
        session.write("CPU0 states: 0% user 0% system 0% nice 100% idle "
                      "0% iowait 0% irq 0% softirq")
        session.write("Memory: 2061108k total, 1023784k used (49.7%), "
                      "1037324k free (50.3%)")
        session.write("Average network usage: 0 / 0 kbps in 1 minute, "
                      "0 / 0 kbps in 10 minutes, 0 / 0 kbps in 30 minutes")
        session.write("Average sessions: 1 sessions in 1 minute, "
                      "1 sessions in 10 minutes, 1 sessions in 30 minutes")
        session.write(f"Uptime: {mins // 1440} days,  "
                      f"{(mins % 1440) // 60} hours,  {mins % 60} minutes")

    # -- get/show ----------------------------------------------------------

    def cmd_get_status(self, session: Session, args) -> None:
        d = self.device
        build = self.version.split("build")[1].split(",")[0] \
            if "build" in self.version else "0000"
        is_vm = "VM" in self.model
        serial = "FGVMEVSIM0000001" if is_vm else "FG100FSIM0000001"
        resources = ("VM Resources: 1 CPU/1 allowed, 1994 MB RAM\n"
                     if is_vm else "")
        session.write_block(f"""\
Version: {self.model} {self.version} (GA.F)
First GA patch build date: 240514
Security Level: 1
Firmware Signature: certified
Virus-DB: 92.04594(2022-12-01 01:01)
IPS-DB: 6.00741(2015-12-01 02:30)
Serial-Number: {serial}
License Status: Valid
{resources}Log hard disk: Not available
Hostname: {d.hostname}
Operation Mode: NAT
Current virtual domain: root
Max number of virtual domains: 10
Virtual domains status: 1 in NAT mode, 0 in TP mode
Virtual domain configuration: disable
FIPS-CC mode: disable
Current HA mode: standalone
Branch point: {build.lstrip("0") or "0"}
Release Version Information: GA
System time: Sun Jul 20 12:00:00 2026
Last reboot reason: warm reboot""")

    def cmd_get_interface(self, session: Session, args) -> None:
        for iface in self.device.sorted_interfaces():
            addr = f"{iface.ip} {iface.netmask}" if iface.ip else "0.0.0.0 0.0.0.0"
            status = "up" if iface.admin_up else "down"
            session.write(f"== [ {iface.name} ]")
            session.write(f"name: {iface.name}   mode: static   "
                          f"ip: {addr}   status: {status}   type: physical")

    def cmd_show_interface_section(self, session: Session, args) -> None:
        session.write("config system interface")
        for iface in self.device.sorted_interfaces():
            session.write(f"    edit \"{iface.name}\"")
            if iface.ip:
                session.write(f"        set ip {iface.ip} {iface.netmask}")
            if iface.description:
                session.write(f"        set description \"{iface.description}\"")
            if not iface.admin_up:
                session.write("        set status down")
            session.write("        set type physical")
            session.write("        set snmp-index "
                          f"{list(sorted(self.device.interfaces)).index(iface.name) + 1}")
            session.write("    next")
        session.write("end")

    def cmd_show_full(self, session: Session, args) -> None:
        session.write("config system global")
        session.write(f"    set hostname \"{self.device.hostname}\"")
        session.write("end")
        self.cmd_show_interface_section(session, args)
        self.cmd_show_fwaddr(session, args)
        if self.policies:
            self.cmd_show_fwpol(session, args)
        if self._route_seqs:
            session.write("config router static")
            for seq in sorted(self._route_seqs):
                route = self._route_seqs[seq]
                net = ipaddress.ip_network(route.network)
                session.write(f"    edit {seq}")
                session.write(f"        set dst {net.network_address} {net.netmask}")
                session.write(f"        set gateway {route.next_hop}")
                session.write("    next")
            session.write("end")

    def cmd_get_routing_table(self, session: Session, args) -> None:
        session.write("Codes: K - kernel, C - connected, S - static, R - RIP, B - BGP")
        session.write("       O - OSPF, IA - OSPF inter area")
        session.write("       * - candidate default")
        session.write("")
        for iface in self.device.sorted_interfaces():
            net = iface.network()
            if net is None or not iface.oper_up:
                continue
            session.write(f"C       {net} is directly connected, {iface.name}")
        for route in self.device.static_routes:
            session.write(f"S       {route.network} [10/0] via {route.next_hop}")

    # -- execute -----------------------------------------------------------

    def cmd_ping(self, session: Session, args) -> None:
        target = args["target"]
        ok = self.ping_reachable(target)
        session.write(f"PING {target} ({target}): 56 data bytes")
        if ok:
            for seq in range(5):
                session.write(f"64 bytes from {target}: icmp_seq={seq} ttl=255 time=0.{3 + seq} ms")
            session.write("")
            session.write(f"--- {target} ping statistics ---")
            session.write("5 packets transmitted, 5 packets received, 0% packet loss")
            session.write("round-trip min/avg/max = 0.3/0.5/0.7 ms")
        else:
            for _ in range(5):
                session.write("Timeout ...")
            session.write("")
            session.write(f"--- {target} ping statistics ---")
            session.write("5 packets transmitted, 0 packets received, 100% packet loss")

    def cmd_traceroute(self, session: Session, args) -> None:
        target = args["target"]
        session.write(f"traceroute to {target} ({target}), 32 hops max, 3 probe packets per hop, 84 byte packets")
        if self.ping_reachable(target):
            session.write(f" 1  {target}  0.3 ms  0.2 ms  0.2 ms")
        else:
            session.write(" 1  * * *")
            session.write(" 2  * * *")
