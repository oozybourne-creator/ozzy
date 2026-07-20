"""Juniper Junos personality.

Implements the Junos two-stage configuration model: ``configure`` opens a
candidate configuration, ``set`` / ``delete`` edit it, and ``commit``
applies it to the running device state.  Exiting without commit discards
the candidate (with the usual warning).
"""

from __future__ import annotations

import ipaddress
from typing import Dict

from ..engine import Session
from .base import HardwareProfile, Personality

USER = "admin"

_JUNOS_VERSIONS = ("21.4R3.15", "22.4R2.8", "20.4R3.8")


class JuniperJunos(Personality):
    name = "juniper_junos"
    display_name = "Juniper Junos"

    profiles = {
        "vsrx": HardwareProfile(
            key="vsrx", model="vSRX",
            interfaces=("ge-0/0/0", "ge-0/0/1", "ge-0/0/2", "lo0"),
            versions=_JUNOS_VERSIONS),
        "srx345": HardwareProfile(
            key="srx345", model="srx345",
            # 8 onboard RJ45 + 8 SFP ports, dedicated fxp0 management port
            interfaces=tuple(f"ge-0/0/{i}" for i in range(16))
                       + ("fxp0", "lo0"),
            versions=_JUNOS_VERSIONS,
            aliases=("srx", "srx-345")),
    }
    default_profile = "vsrx"

    # -- session ----------------------------------------------------------

    def initial_mode(self) -> str:
        return "op"

    def prompt(self, session: Session) -> str:
        h = self.device.hostname
        if session.mode == "conf":
            return f"{USER}@{h}# "
        return f"{USER}@{h}> "

    def banner(self) -> str:
        return (f"--- JUNOS {self.version} Kernel 64-bit  JNPR-12.1-20230405\n")

    # -- errors -----------------------------------------------------------

    def error_invalid(self, session: Session, line: str, caret: int) -> None:
        session.write("unknown command.")
        session.write("")

    def error_incomplete(self, session: Session, line: str) -> None:
        session.write("syntax error, expecting <command>.")
        session.write("")

    def error_ambiguous(self, session: Session, line: str, token: str) -> None:
        session.write(f"ambiguous command: {token}")
        session.write("")

    def render_help(self, session: Session, options: Dict[str, str],
                    completing_word: bool) -> None:
        session.write("Possible completions:")
        for word in sorted(options):
            label = f"<{word.lower()}>" if word in ("WORD", "LINE") else word
            session.write(f"  {label:<22}{options[word]}".rstrip())
        session.write("")

    # -- candidate config helpers ----------------------------------------

    def _candidate(self, session: Session) -> dict:
        return session.ctx["candidate"]

    @staticmethod
    def _empty_protocols() -> dict:
        return {"router_id": None, "asn": None,
                "ospf": {},          # area int -> {ifunit: bfd_ms or None}
                "bgp_groups": {}}    # group -> {peer_ip: peer_as}

    def _snapshot(self) -> dict:
        import copy
        d = self.device
        return {
            "hostname": d.hostname,
            "interfaces": {
                name: {
                    "address": iface.cidr,
                    "description": iface.description,
                    "disable": not iface.admin_up,
                }
                for name, iface in d.interfaces.items()
            },
            "zones": {zone: sorted(ifaces) for zone, ifaces
                      in d.extras.get("zones", {}).items()},
            "policies": copy.deepcopy(d.extras.get("policies", {})),
            "protocols": copy.deepcopy(
                d.extras.get("protocols", self._empty_protocols())),
        }

    def _apply(self, session: Session) -> None:
        self._apply_conf(self._candidate(session))

    def _apply_conf(self, cand: dict) -> None:
        d = self.device
        d.hostname = cand["hostname"]
        seen = set()
        for name, conf in cand["interfaces"].items():
            iface = d.get_interface(name, create=True)
            seen.add(iface.name)
            if conf["address"]:
                ip, plen = conf["address"].split("/")
                iface.set_address(ip, int(plen))
            else:
                iface.clear_address()
            iface.description = conf["description"]
            iface.admin_up = not conf["disable"]
        for name in list(d.interfaces):
            if name not in seen:
                del d.interfaces[name]
        d.extras["zones"] = {zone: sorted(ifaces) for zone, ifaces
                             in cand.get("zones", {}).items()}
        import copy
        d.extras["policies"] = copy.deepcopy(cand.get("policies", {}))
        proto = copy.deepcopy(cand.get("protocols", self._empty_protocols()))
        d.extras["protocols"] = proto
        # Derive the vendor-neutral routing state used for adjacencies.
        d.ospf = {"process": 1 if proto["ospf"] else None,
                  "router_id": proto["router_id"],
                  "areas": {self._strip_unit(ifu): area
                            for area, members in proto["ospf"].items()
                            for ifu in members}}
        d.bgp = {"asn": proto["asn"], "router_id": proto["router_id"],
                 "neighbors": {ip: peer_as
                               for group in proto["bgp_groups"].values()
                               for ip, peer_as in group.items()}}
        for iface in d.interfaces.values():
            iface.bfd = False
        for members in proto["ospf"].values():
            for ifu, bfd_ms in members.items():
                if bfd_ms:
                    iface = d.get_interface(self._strip_unit(ifu))
                    if iface is not None:
                        iface.bfd = True

    @staticmethod
    def _strip_unit(ifunit: str) -> str:
        return ifunit.split(".")[0]

    def _dirty(self, session: Session) -> bool:
        return self._candidate(session) != self._snapshot()

    # -- command registration --------------------------------------------

    def register_commands(self) -> None:
        add = self.engine.add
        op = ["op"]
        conf = ["conf"]
        both = ["op", "conf"]
        add("configure", self.cmd_configure, "Manipulate software configuration information", op)
        add("edit", self.cmd_configure, "Manipulate software configuration information", op)
        add("exit", self.cmd_exit, "Exit the management session", both)
        add("quit", self.cmd_exit, "Exit the management session", both)
        add("exit configuration-mode", self.cmd_exit_conf_force, "Exit from configuration mode", conf)

        add("show version", self.cmd_show_version, "Show software process versions", op)
        add("show interfaces terse", self.cmd_show_int_terse, "Show terse interface information", op)
        add("show interfaces <ifname>", self.cmd_show_interfaces, "Show interface information", op)
        add("show interfaces", self.cmd_show_interfaces, "Show interface information", op)
        add("show configuration", self.cmd_show_configuration, "Show configuration information", op)
        add("show route", self.cmd_show_route, "Show routing table information", op)
        add("show system uptime", self.cmd_show_uptime, "Show system uptime", op)
        add("show system license", self.cmd_show_license, "Show feature licenses information", op)
        add("show chassis hardware", self.cmd_show_chassis, "Show installed hardware components", op)
        add("show security zones", self.cmd_show_zones, "Show security zone information", op)
        add("show security policies", self.cmd_show_policies, "Show security policies", op)
        add("show ospf neighbor", self.cmd_show_ospf_neighbor, "Show OSPF neighbor information", op)
        add("show bgp summary", self.cmd_show_bgp_summary, "Show BGP summary information", op)
        add("show bfd session", self.cmd_show_bfd_session, "Show BFD session information", op)
        add("request system reboot", self.cmd_reboot, "Reboot the system", op)
        add("ping <target>", self.cmd_ping, "Ping remote target", op)

        add("set system host-name <name>", self.cmd_set_hostname, "Hostname for this router", conf)
        add("set interfaces <ifname> unit 0 family inet address <address>", self.cmd_set_address, "Interface address/destination prefix", conf)
        add("set interfaces <ifname> description <text...>", self.cmd_set_description, "Text description of interface", conf)
        add("set interfaces <ifname> disable", self.cmd_set_disable, "Disable this interface", conf)
        add("delete interfaces <ifname> unit 0 family inet address <address>", self.cmd_del_address, "Delete interface address", conf)
        add("delete interfaces <ifname> unit 0 family inet", self.cmd_del_inet, "Delete inet family", conf)
        add("delete interfaces <ifname> description", self.cmd_del_description, "Delete description", conf)
        add("delete interfaces <ifname> disable", self.cmd_del_disable, "Re-enable this interface", conf)
        add("delete interfaces <ifname>", self.cmd_del_interface, "Delete interface configuration", conf)
        add("set security zones security-zone <zone> interfaces <ifname>", self.cmd_set_zone_iface, "Interfaces that are part of this zone", conf)
        add("delete security zones security-zone <zone> interfaces <ifname>", self.cmd_del_zone_iface, "Delete zone interface", conf)
        add("delete security zones security-zone <zone>", self.cmd_del_zone, "Delete security zone", conf)
        add("set security policies from-zone <fz> to-zone <tz> policy <policy> match source-address <addr>", self.cmd_pol_match_src, "Match source address", conf)
        add("set security policies from-zone <fz> to-zone <tz> policy <policy> match destination-address <addr>", self.cmd_pol_match_dst, "Match destination address", conf)
        add("set security policies from-zone <fz> to-zone <tz> policy <policy> match application <app>", self.cmd_pol_match_app, "Match application", conf)
        add("set security policies from-zone <fz> to-zone <tz> policy <policy> then <action>", self.cmd_pol_then, "Action when packet matches", conf)
        add("delete security policies from-zone <fz> to-zone <tz> policy <policy>", self.cmd_del_policy, "Delete a policy", conf)
        add("delete security policies from-zone <fz> to-zone <tz>", self.cmd_del_policy_pair, "Delete zone-pair policies", conf)
        add("set routing-options router-id <rid>", self.cmd_set_router_id, "Router identifier", conf)
        add("set routing-options autonomous-system <asn>", self.cmd_set_asn, "Autonomous system number", conf)
        add("set protocols ospf area <area> interface <ifname>", self.cmd_set_ospf_iface, "Include an interface in this area", conf)
        add("set protocols ospf area <area> interface <ifname> bfd-liveness-detection minimum-interval <ms>", self.cmd_set_ospf_bfd, "BFD minimum transmit/receive interval", conf)
        add("delete protocols ospf area <area> interface <ifname>", self.cmd_del_ospf_iface, "Remove interface from area", conf)
        add("delete protocols ospf", self.cmd_del_ospf, "Delete OSPF configuration", conf)
        add("set protocols bgp group <group> neighbor <ip> peer-as <asn>", self.cmd_set_bgp_neighbor, "Peer autonomous system", conf)
        add("delete protocols bgp group <group> neighbor <ip>", self.cmd_del_bgp_neighbor, "Delete BGP neighbor", conf)
        add("delete protocols bgp", self.cmd_del_bgp, "Delete BGP configuration", conf)
        add("commit", self.cmd_commit, "Commit current set of changes", conf)
        add("commit confirmed", self.cmd_commit_confirmed, "Automatically rollback if not confirmed", conf)
        add("commit check", self.cmd_commit_check, "Check correctness of syntax", conf)
        add("rollback", self.cmd_rollback, "Roll back to previous committed configuration", conf)
        add("rollback 0", self.cmd_rollback, "Roll back to previous committed configuration", conf)
        add("show", self.cmd_show_candidate, "Show configuration", conf)
        add("show | compare", self.cmd_show_compare, "Show configuration changes", conf)
        add("run <command...>", self.cmd_run, "Run an operational-mode command", conf)

    # -- mode handlers ----------------------------------------------------

    def cmd_configure(self, session: Session, args) -> None:
        session.ctx["candidate"] = self._snapshot()
        session.write("Entering configuration mode")
        session.write("")
        session.mode = "conf"

    def cmd_exit(self, session: Session, args) -> None:
        if session.mode == "conf":
            if "confirm_rollback" in session.ctx:
                # A `commit confirmed` was never confirmed; roll back.
                # (The real box does this on a 10-minute timer; the
                # simulator triggers it when leaving configuration mode.)
                self._apply_conf(session.ctx.pop("confirm_rollback"))
                session.ctx["candidate"] = self._snapshot()
                session.write("commit confirmed rollback: automatic rollback "
                              "(commit was not confirmed)")
            if self._dirty(session):
                session.write("The configuration has been changed but not committed")
                session.write("Discarding uncommitted changes")
            session.write("Exiting configuration mode")
            session.write("")
            session.mode = "op"
        else:
            session.done = True

    def cmd_exit_conf_force(self, session: Session, args) -> None:
        session.write("Exiting configuration mode")
        session.write("")
        session.mode = "op"

    def cmd_run(self, session: Session, args) -> None:
        self.engine.execute(session, args["command"], mode_override="op")

    # -- operational show -------------------------------------------------

    def cmd_show_version(self, session: Session, args) -> None:
        d = self.device
        session.write_block(f"""\
Hostname: {d.hostname}
Model: {self.model}
Junos: {self.version}
JUNOS OS Kernel 64-bit  [20230405.1c6dcdb_builder_stable_11-204ab]
JUNOS OS libs [20230405.1c6dcdb_builder_stable_11-204ab]
JUNOS Routing Software Suite [{self.version}]
""")

    def cmd_show_uptime(self, session: Session, args) -> None:
        session.write(f"System booted: {self.device.uptime_text()} ago")

    def cmd_show_int_terse(self, session: Session, args) -> None:
        session.write(f"{'Interface':<22}{'Admin':<6}{'Link':<6}{'Proto':<7}{'Local':<22}Remote")
        for iface in self.device.sorted_interfaces():
            admin = "up" if iface.admin_up else "down"
            link = "up" if iface.oper_up else "down"
            session.write(f"{iface.name:<22}{admin:<6}{link:<6}")
            if iface.cidr:
                session.write(f"{iface.name + '.0':<22}{admin:<6}{link:<6}{'inet':<7}{iface.cidr:<22}")

    def cmd_show_interfaces(self, session: Session, args) -> None:
        target = args.get("ifname")
        found = False
        for iface in self.device.sorted_interfaces():
            if target and iface.name != target:
                continue
            found = True
            admin = "Enabled" if iface.admin_up else "Administratively down"
            link = "Up" if iface.oper_up else "Down"
            session.write(f"Physical interface: {iface.name}, {admin}, Physical link is {link}")
            session.write(f"  Link-level type: Ethernet, MTU: {iface.mtu}, Speed: {iface.speed_mbps}mbps")
            session.write(f"  Current address: {iface.mac}, Hardware address: {iface.mac}")
            if iface.description:
                session.write(f"  Description: {iface.description}")
            if iface.cidr:
                session.write(f"  Logical interface {iface.name}.0")
                session.write(f"    Protocol inet, MTU: {iface.mtu - 22}")
                net = iface.network()
                session.write(f"      Destination: {net}, Local: {iface.ip}")
            session.write("")
        if target and not found:
            session.write(f"error: device {target} not found")

    def cmd_show_route(self, session: Session, args) -> None:
        routes = []
        for iface in self.device.sorted_interfaces():
            net = iface.network()
            if net is None or not iface.oper_up:
                continue
            routes.append((str(net), "Direct", iface.name))
            routes.append((f"{iface.ip}/32", "Local", iface.name))
        for r in self.device.static_routes:
            routes.append((r.network, "Static", r.next_hop))
        for net, via, ifname in self.device.ospf_routes():
            routes.append((net, "OSPF", f"{via} via {ifname}.0"))
        session.write(f"inet.0: {len(routes)} destinations, {len(routes)} routes ({len(routes)} active, 0 holddown, 0 hidden)")
        session.write("+ = Active Route, - = Last Active, * = Both")
        session.write("")
        for dest, proto, via in routes:
            pref = {"Direct": 0, "Local": 0, "Static": 5, "OSPF": 10}[proto]
            session.write(f"{dest:<20}*[{proto}/{pref}] 00:01:00")
            if proto == "Static":
                session.write(f"                    >  to {via}")
            elif proto == "OSPF":
                session.write(f"                    >  to {via}")
            else:
                session.write(f"                    >  via {via}")

    # -- configuration rendering -----------------------------------------

    def _render_config(self, conf: dict, session: Session) -> None:
        session.write("system {")
        session.write(f"    host-name {conf['hostname']};")
        session.write("}")
        zones = conf.get("zones", {})
        policies = conf.get("policies", {})
        if zones or policies:
            session.write("security {")
            if policies:
                session.write("    policies {")
                for key in sorted(policies):
                    fz, tz = key.split("|")
                    session.write(f"        from-zone {fz} to-zone {tz} {{")
                    for pol in policies[key]:
                        session.write(f"            policy {pol['name']} {{")
                        session.write("                match {")
                        for addr in pol["src"]:
                            session.write(f"                    source-address {addr};")
                        for addr in pol["dst"]:
                            session.write(f"                    destination-address {addr};")
                        for app in pol["app"]:
                            session.write(f"                    application {app};")
                        session.write("                }")
                        if pol["then"]:
                            session.write("                then {")
                            session.write(f"                    {pol['then']};")
                            session.write("                }")
                        session.write("            }")
                    session.write("        }")
                session.write("    }")
            if zones:
                session.write("    zones {")
                for zone in sorted(zones):
                    session.write(f"        security-zone {zone} {{")
                    if zones[zone]:
                        session.write("            interfaces {")
                        for unit in zones[zone]:
                            session.write(f"                {unit};")
                        session.write("            }")
                    session.write("        }")
                session.write("    }")
            session.write("}")
        session.write("interfaces {")
        for name in sorted(conf["interfaces"]):
            ic = conf["interfaces"][name]
            session.write(f"    {name} {{")
            if ic["description"]:
                session.write(f"        description \"{ic['description']}\";")
            if ic["disable"]:
                session.write("        disable;")
            if ic["address"]:
                session.write("        unit 0 {")
                session.write("            family inet {")
                session.write(f"                address {ic['address']};")
                session.write("            }")
                session.write("        }")
            session.write("    }")
        session.write("}")
        proto = conf.get("protocols", self._empty_protocols())
        if proto["router_id"] or proto["asn"]:
            session.write("routing-options {")
            if proto["router_id"]:
                session.write(f"    router-id {proto['router_id']};")
            if proto["asn"]:
                session.write(f"    autonomous-system {proto['asn']};")
            session.write("}")
        if proto["ospf"] or proto["bgp_groups"]:
            session.write("protocols {")
            if proto["bgp_groups"]:
                session.write("    bgp {")
                for group in sorted(proto["bgp_groups"]):
                    session.write(f"        group {group} {{")
                    for ip in sorted(proto["bgp_groups"][group]):
                        session.write(f"            neighbor {ip} {{")
                        session.write(f"                peer-as "
                                      f"{proto['bgp_groups'][group][ip]};")
                        session.write("            }")
                    session.write("        }")
                session.write("    }")
            if proto["ospf"]:
                from ..state import area_to_dotted
                session.write("    ospf {")
                for area in sorted(proto["ospf"]):
                    session.write(f"        area {area_to_dotted(area)} {{")
                    for ifu in sorted(proto["ospf"][area]):
                        bfd_ms = proto["ospf"][area][ifu]
                        if bfd_ms:
                            session.write(f"            interface {ifu} {{")
                            session.write("                bfd-liveness-detection {")
                            session.write(f"                    minimum-interval {bfd_ms};")
                            session.write("                }")
                            session.write("            }")
                        else:
                            session.write(f"            interface {ifu};")
                    session.write("        }")
                session.write("    }")
            session.write("}")

    def cmd_show_configuration(self, session: Session, args) -> None:
        self._render_config(self._snapshot(), session)

    def cmd_show_candidate(self, session: Session, args) -> None:
        self._render_config(self._candidate(session), session)

    def cmd_show_compare(self, session: Session, args) -> None:
        cand = self._candidate(session)
        running = self._snapshot()
        if cand == running:
            return
        if cand["hostname"] != running["hostname"]:
            session.write("[edit system]")
            session.write(f"-  host-name {running['hostname']};")
            session.write(f"+  host-name {cand['hostname']};")
        for name in sorted(set(cand["interfaces"]) | set(running["interfaces"])):
            old = running["interfaces"].get(name)
            new = cand["interfaces"].get(name)
            if old == new:
                continue
            session.write(f"[edit interfaces {name}]")
            if old and old.get("address") and (not new or new["address"] != old["address"]):
                session.write(f"-   unit 0 family inet address {old['address']};")
            if new and new.get("address") and (not old or old["address"] != new["address"]):
                session.write(f"+   unit 0 family inet address {new['address']};")
            if new and old and new["description"] != old["description"]:
                session.write(f"+   description \"{new['description']}\";")

    # -- ping -------------------------------------------------------------

    def cmd_ping(self, session: Session, args) -> None:
        target = args["target"]
        ok = self.ping_reachable(target)
        session.write(f"PING {target} ({target}): 56 data bytes")
        if ok:
            for seq in range(5):
                session.write(f"64 bytes from {target}: icmp_seq={seq} ttl=64 time=1.1{seq} ms")
            session.write("")
            session.write(f"--- {target} ping statistics ---")
            session.write("5 packets transmitted, 5 packets received, 0% packet loss")
            session.write("round-trip min/avg/max/stddev = 1.10/1.12/1.14/0.02 ms")
        else:
            session.write("")
            session.write(f"--- {target} ping statistics ---")
            session.write("5 packets transmitted, 0 packets received, 100% packet loss")

    # -- config edit ------------------------------------------------------

    def _cand_iface(self, session: Session, name: str) -> dict:
        cand = self._candidate(session)
        return cand["interfaces"].setdefault(
            name, {"address": None, "description": "", "disable": False})

    def cmd_set_hostname(self, session: Session, args) -> None:
        self._candidate(session)["hostname"] = args["name"]

    def cmd_set_address(self, session: Session, args) -> None:
        addr = args["address"]
        try:
            ipaddress.ip_interface(addr)
            if "/" not in addr:
                raise ValueError
        except ValueError:
            session.write(f"syntax error: invalid ip address or hostname: {addr}.")
            session.write("")
            return
        self._cand_iface(session, args["ifname"])["address"] = addr

    def cmd_set_description(self, session: Session, args) -> None:
        self._cand_iface(session, args["ifname"])["description"] = args["text"].strip('"')

    def cmd_set_disable(self, session: Session, args) -> None:
        self._cand_iface(session, args["ifname"])["disable"] = True

    def cmd_del_address(self, session: Session, args) -> None:
        iface = self._cand_iface(session, args["ifname"])
        if iface["address"] == args["address"]:
            iface["address"] = None

    def cmd_del_inet(self, session: Session, args) -> None:
        self._cand_iface(session, args["ifname"])["address"] = None

    def cmd_del_description(self, session: Session, args) -> None:
        self._cand_iface(session, args["ifname"])["description"] = ""

    def cmd_del_disable(self, session: Session, args) -> None:
        self._cand_iface(session, args["ifname"])["disable"] = False

    def cmd_del_interface(self, session: Session, args) -> None:
        self._candidate(session)["interfaces"].pop(args["ifname"], None)

    # -- security zones ---------------------------------------------------

    @staticmethod
    def _unit_name(ifname: str) -> str:
        return ifname if "." in ifname else f"{ifname}.0"

    def cmd_set_zone_iface(self, session: Session, args) -> None:
        zones = self._candidate(session).setdefault("zones", {})
        unit = self._unit_name(args["ifname"])
        members = zones.setdefault(args["zone"], [])
        # An interface belongs to at most one zone.
        for zone, ifaces in zones.items():
            if zone != args["zone"] and unit in ifaces:
                session.write(f"error: Interface {unit} already assigned "
                              f"to another zone {zone}")
                session.write("")
                return
        if unit not in members:
            members.append(unit)
            members.sort()

    def cmd_del_zone_iface(self, session: Session, args) -> None:
        zones = self._candidate(session).get("zones", {})
        unit = self._unit_name(args["ifname"])
        if args["zone"] in zones and unit in zones[args["zone"]]:
            zones[args["zone"]].remove(unit)

    def cmd_del_zone(self, session: Session, args) -> None:
        self._candidate(session).get("zones", {}).pop(args["zone"], None)

    # -- security policies ------------------------------------------------

    def _cand_policy(self, session: Session, fz: str, tz: str,
                     name: str) -> dict:
        policies = self._candidate(session).setdefault("policies", {})
        pair = policies.setdefault(f"{fz}|{tz}", [])
        for pol in pair:
            if pol["name"] == name:
                return pol
        pol = {"name": name, "src": [], "dst": [], "app": [], "then": None}
        pair.append(pol)
        return pol

    def cmd_pol_match_src(self, session: Session, args) -> None:
        pol = self._cand_policy(session, args["fz"], args["tz"], args["policy"])
        if args["addr"] not in pol["src"]:
            pol["src"].append(args["addr"])

    def cmd_pol_match_dst(self, session: Session, args) -> None:
        pol = self._cand_policy(session, args["fz"], args["tz"], args["policy"])
        if args["addr"] not in pol["dst"]:
            pol["dst"].append(args["addr"])

    def cmd_pol_match_app(self, session: Session, args) -> None:
        pol = self._cand_policy(session, args["fz"], args["tz"], args["policy"])
        if args["app"] not in pol["app"]:
            pol["app"].append(args["app"])

    def cmd_pol_then(self, session: Session, args) -> None:
        action = args["action"].lower()
        if action not in ("permit", "deny", "reject"):
            session.write(f"syntax error, expecting <action>: {args['action']}.")
            session.write("")
            return
        pol = self._cand_policy(session, args["fz"], args["tz"], args["policy"])
        pol["then"] = action

    def cmd_del_policy(self, session: Session, args) -> None:
        policies = self._candidate(session).get("policies", {})
        key = f"{args['fz']}|{args['tz']}"
        if key in policies:
            policies[key] = [p for p in policies[key]
                             if p["name"] != args["policy"]]
            if not policies[key]:
                del policies[key]

    def cmd_del_policy_pair(self, session: Session, args) -> None:
        self._candidate(session).get("policies", {}).pop(
            f"{args['fz']}|{args['tz']}", None)

    def _validate_candidate(self, session: Session) -> bool:
        """Junos commit-time checks; True when the candidate is valid."""
        cand = self._candidate(session)
        zones = set(cand.get("zones", {}))
        errors = []
        for key, pols in cand.get("policies", {}).items():
            fz, tz = key.split("|")
            for zone in (fz, tz):
                if zone not in zones:
                    errors.append(f"error: Security zone {zone} referred "
                                  "by policies does not exist")
            for pol in pols:
                for attr, stmt in (("src", "match source-address"),
                                   ("dst", "match destination-address"),
                                   ("app", "match application"),
                                   ("then", "then")):
                    if not pol[attr]:
                        errors.append(f"error: Missing mandatory statement: "
                                      f"'{stmt}' in policy {pol['name']}")
        if errors:
            for err in errors:
                session.write(err)
            session.write("error: configuration check-out failed")
            session.write("")
            return False
        return True

    # -- routing protocols ------------------------------------------------

    def _cand_protocols(self, session: Session) -> dict:
        return self._candidate(session).setdefault(
            "protocols", self._empty_protocols())

    def cmd_set_router_id(self, session: Session, args) -> None:
        try:
            ipaddress.ip_address(args["rid"])
        except ValueError:
            session.write(f"syntax error: invalid router-id: {args['rid']}.")
            session.write("")
            return
        self._cand_protocols(session)["router_id"] = args["rid"]

    def cmd_set_asn(self, session: Session, args) -> None:
        try:
            asn = int(args["asn"])
        except ValueError:
            session.write(f"syntax error: invalid AS number: {args['asn']}.")
            session.write("")
            return
        self._cand_protocols(session)["asn"] = asn

    def _ospf_area_members(self, session: Session, area_text: str) -> dict:
        from ..state import parse_area
        area = parse_area(area_text)
        return self._cand_protocols(session)["ospf"].setdefault(area, {})

    def cmd_set_ospf_iface(self, session: Session, args) -> None:
        members = self._ospf_area_members(session, args["area"])
        members.setdefault(self._unit_name(args["ifname"]), None)

    def cmd_set_ospf_bfd(self, session: Session, args) -> None:
        try:
            ms = int(args["ms"])
        except ValueError:
            session.write(f"syntax error: {args['ms']}.")
            session.write("")
            return
        members = self._ospf_area_members(session, args["area"])
        members[self._unit_name(args["ifname"])] = ms

    def cmd_del_ospf_iface(self, session: Session, args) -> None:
        from ..state import parse_area
        ospf = self._cand_protocols(session)["ospf"]
        area = parse_area(args["area"])
        if area in ospf:
            ospf[area].pop(self._unit_name(args["ifname"]), None)
            if not ospf[area]:
                del ospf[area]

    def cmd_del_ospf(self, session: Session, args) -> None:
        self._cand_protocols(session)["ospf"] = {}

    def cmd_set_bgp_neighbor(self, session: Session, args) -> None:
        try:
            ipaddress.ip_address(args["ip"])
            peer_as = int(args["asn"])
        except ValueError:
            session.write(f"syntax error: {args['ip']}.")
            session.write("")
            return
        groups = self._cand_protocols(session)["bgp_groups"]
        groups.setdefault(args["group"], {})[args["ip"]] = peer_as

    def cmd_del_bgp_neighbor(self, session: Session, args) -> None:
        groups = self._cand_protocols(session)["bgp_groups"]
        if args["group"] in groups:
            groups[args["group"]].pop(args["ip"], None)
            if not groups[args["group"]]:
                del groups[args["group"]]

    def cmd_del_bgp(self, session: Session, args) -> None:
        self._cand_protocols(session)["bgp_groups"] = {}

    def cmd_show_zones(self, session: Session, args) -> None:
        zones = self.device.extras.get("zones", {})
        if not zones:
            return
        for zone in sorted(zones):
            members = zones[zone]
            session.write(f"Security zone: {zone}")
            session.write("  Send reset for non-SYN session TCP packets: Off")
            session.write("  Policy configurable: Yes")
            session.write(f"  Interfaces bound: {len(members)}")
            session.write("  Interfaces:")
            for unit in members:
                session.write(f"    {unit}")

    def cmd_show_policies(self, session: Session, args) -> None:
        policies = self.device.extras.get("policies", {})
        if not policies:
            session.write("Default policy: deny-all")
            return
        index = 4
        for key in sorted(policies):
            fz, tz = key.split("|")
            session.write(f"From zone: {fz}, To zone: {tz}")
            for seq, pol in enumerate(policies[key], 1):
                session.write(f"  Policy: {pol['name']}, State: enabled, "
                              f"Index: {index}, Scope Policy: 0, "
                              f"Sequence number: {seq}")
                session.write(f"    Source addresses: {', '.join(pol['src'])}")
                session.write(f"    Destination addresses: {', '.join(pol['dst'])}")
                session.write(f"    Applications: {', '.join(pol['app'])}")
                session.write(f"    Action: {pol['then']}")
                index += 1

    def cmd_show_ospf_neighbor(self, session: Session, args) -> None:
        neighbors = self.device.ospf_neighbors()
        if not neighbors:
            return
        session.write(f"{'Address':<17}{'Interface':<23}{'State':<10}"
                      f"{'ID':<17}{'Pri':>3}{'Dead':>6}")
        for nb in neighbors:
            session.write(f"{nb['peer_ip']:<17}{nb['iface'] + '.0':<23}"
                          f"{'Full':<10}{nb['router_id']:<17}{'128':>3}"
                          f"{'35':>6}")

    def cmd_show_bgp_summary(self, session: Session, args) -> None:
        bgp = self.device.bgp
        if bgp["asn"] is None or not bgp["neighbors"]:
            session.write("BGP is not running")
            return
        states = {ip: self.device.bgp_neighbor_state(ip, ras)
                  for ip, ras in bgp["neighbors"].items()}
        down = sum(1 for s, _ in states.values() if s != "Established")
        session.write(f"Groups: 1 Peers: {len(states)} Down peers: {down}")
        session.write(f"{'Peer':<21}{'AS':>7}{'InPkt':>9}{'OutPkt':>9}"
                      f"{'OutQ':>6}{'Flaps':>7} Last Up/Dwn State|#Active/Received/Accepted/Damped...")
        for peer_ip in sorted(bgp["neighbors"]):
            state, prefixes = states[peer_ip]
            if state == "Established":
                session.write(f"{peer_ip:<21}{bgp['neighbors'][peer_ip]:>7}"
                              f"{'10':>9}{'12':>9}{'0':>6}{'0':>7}        "
                              f"5:00 Establ")
                session.write(f"  inet.0: {prefixes}/{prefixes}/{prefixes}/0")
            else:
                session.write(f"{peer_ip:<21}{bgp['neighbors'][peer_ip]:>7}"
                              f"{'0':>9}{'0':>9}{'0':>6}{'0':>7}        "
                              f"never Active")

    def cmd_show_bfd_session(self, session: Session, args) -> None:
        sessions = self.device.bfd_sessions()
        if not sessions:
            session.write("0 sessions, 0 clients")
            return
        session.write("                                                  Detect   Transmit")
        session.write(f"{'Address':<25}{'State':<10}{'Interface':<15}"
                      f"{'Time':<9}{'Interval':<10}Multiplier")
        for sess in sessions:
            session.write(f"{sess['peer_ip']:<25}{'Up':<10}"
                          f"{sess['iface'] + '.0':<15}{'0.900':<9}"
                          f"{'0.300':<10}3")
        session.write(f"{len(sessions)} sessions, {len(sessions)} clients")

    # -- hardware / licensing --------------------------------------------

    def cmd_show_chassis(self, session: Session, args) -> None:
        session.write("Hardware inventory:")
        session.write(f"{'Item':<17}{'Version':<9}{'Part number':<13}"
                      f"{'Serial number':<18}Description")
        if self.profile.key == "srx345":
            session.write(f"{'Chassis':<17}{'':<9}{'':<13}{'CW3617AF0000':<18}SRX345")
            session.write(f"{'Routing Engine':<17}{'REV 0x08':<9}{'750-057177':<13}"
                          f"{'CW3617AF0000':<18}RE-SRX345")
            session.write(f"{'FPC 0':<17}{'':<9}{'':<13}{'':<18}FPC")
            session.write(f"{'  PIC 0':<17}{'':<9}{'':<13}{'':<18}16x GE Base PIC")
            session.write(f"{'Power Supply 0':<17}")
        else:
            session.write(f"{'Chassis':<17}{'':<9}{'':<13}{'VM000SIM0000':<18}VSRX")
            session.write(f"{'Midplane':<17}")
            session.write(f"{'System IO':<17}")
            session.write(f"{'Routing Engine':<17}{'':<9}{'':<13}{'':<18}VSRX-S")
            session.write(f"{'FPC 0':<17}{'':<9}{'':<13}{'':<18}Virtual FPC")
            session.write(f"{'  PIC 0':<17}{'':<9}{'':<13}{'':<18}Virtual GE")

    def cmd_show_license(self, session: Session, args) -> None:
        session.write("License usage:")
        session.write(f"{'':<2}{'Feature name':<28}{'Licenses used':>13}"
                      f"{'Licenses installed':>20}{'Licenses needed':>17}    Expiry")
        if self.profile.key == "srx345":
            feats = ("idp-sig", "appid-sig", "logical-system")
        else:
            feats = ("remote-access-ipsec-vpn-client", "virtual-appliance")
        for feat in feats:
            session.write(f"  {feat:<28}{0:>13}{1:>20}{0:>17}"
                          "    2027-01-01 00:00:00 UTC")
        session.write("")
        session.write("Licenses installed:")
        session.write("  License identifier: JUNOS000001")
        session.write("  License version: 4")
        session.write("  Valid for device: " +
                      ("CW3617AF0000" if self.profile.key == "srx345"
                       else "VM000SIM0000"))

    def cmd_reboot(self, session: Session, args) -> None:
        session.write("Reboot the system ? [yes,no] (no)")

        def confirm(line: str) -> None:
            if line.strip().lower() not in ("y", "yes"):
                return
            import time as _time
            self.device.boot_time = _time.time()
            session.write("")
            session.write("Shutdown NOW!")
            session.write("[pid 1428]")
            session.done = True
        session.pending_confirm = confirm

    def cmd_commit(self, session: Session, args) -> None:
        if not self._validate_candidate(session):
            return
        session.ctx.pop("confirm_rollback", None)   # confirms a commit confirmed
        self._apply(session)
        session.ctx["candidate"] = self._snapshot()
        session.write("commit complete")
        session.write("")

    def cmd_commit_confirmed(self, session: Session, args) -> None:
        if not self._validate_candidate(session):
            return
        session.ctx["confirm_rollback"] = self._snapshot()
        self._apply(session)
        session.ctx["candidate"] = self._snapshot()
        session.write("commit confirmed will be automatically rolled back in "
                      "10 minutes unless confirmed")
        session.write("commit complete")
        session.write("")
        session.write("# commit confirmed will be rolled back in 10 minutes")

    def cmd_commit_check(self, session: Session, args) -> None:
        if not self._validate_candidate(session):
            return
        session.write("configuration check succeeds")
        session.write("")

    def cmd_rollback(self, session: Session, args) -> None:
        session.ctx["candidate"] = self._snapshot()
        session.write("load complete")
        session.write("")
