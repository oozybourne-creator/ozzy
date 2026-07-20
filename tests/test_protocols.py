"""Tests for routing protocols (OSPF/BGP), BFD, stacking, VDOMs and
SRX security policies."""

import unittest

from helpers import Term, make_device, run
from netsim.engine import Session
from netsim.topology import Topology


def attach(topo, name):
    """Open a session against a topology device."""
    dev = topo.devices[name]
    term = Term()
    session = Session(dev.state, dev.personality, term.write)
    return dev, session, term


def two_router_topo(vendor_a="cisco_ios", vendor_b="juniper_junos"):
    ifname_a = {"cisco_ios": "GigabitEthernet0/0", "huawei_vrp":
                "GigabitEthernet0/0/0", "fortios": "port1",
                "cisco_nxos": "Ethernet1/1", "arista_eos": "Ethernet1"}[vendor_a]
    ifname_b = {"juniper_junos": "ge-0/0/0", "cisco_ios": "GigabitEthernet0/0",
                "huawei_vrp": "GigabitEthernet0/0/0",
                "fortios": "port1"}[vendor_b]
    return Topology.from_dict({
        "devices": [
            {"name": "A", "vendor": vendor_a,
             "interfaces": {ifname_a: {"ip": "10.0.0.1/30"}}},
            {"name": "B", "vendor": vendor_b,
             "interfaces": {ifname_b: {"ip": "10.0.0.2/30"}}},
        ],
        "links": [[f"A:{ifname_a}", f"B:{ifname_b}"]],
    }), ifname_a, ifname_b


class OSPFNeighborTest(unittest.TestCase):
    def test_ios_junos_adjacency(self):
        topo, if_a, if_b = two_router_topo()
        _, sa, ta = attach(topo, "A")
        _, sb, tb = attach(topo, "B")
        # A side (IOS): no neighbor until both ends run OSPF
        run(sa, ta, "enable", "conf t", "router ospf 1",
            "network 10.0.0.0 0.0.0.3 area 0", "end")
        out = run(sa, ta, "show ip ospf neighbor")
        self.assertNotIn("FULL", out)
        # B side (Junos)
        run(sb, tb, "configure",
            "set protocols ospf area 0 interface ge-0/0/0", "commit", "exit")
        out = run(sa, ta, "show ip ospf neighbor")
        self.assertIn("FULL/DR", out)
        self.assertIn("10.0.0.2", out)
        out = run(sb, tb, "show ospf neighbor")
        self.assertIn("Full", out)
        self.assertIn("10.0.0.1", out)

    def test_area_mismatch_blocks_adjacency(self):
        topo, if_a, if_b = two_router_topo()
        _, sa, ta = attach(topo, "A")
        _, sb, tb = attach(topo, "B")
        run(sa, ta, "enable", "conf t", "router ospf 1",
            "network 10.0.0.0 0.0.0.3 area 0", "end")
        run(sb, tb, "configure",
            "set protocols ospf area 1 interface ge-0/0/0", "commit", "exit")
        out = run(sa, ta, "show ip ospf neighbor")
        self.assertNotIn("FULL", out)

    def test_ospf_routes_learned(self):
        topo, if_a, if_b = two_router_topo()
        _, sa, ta = attach(topo, "A")
        _, sb, tb = attach(topo, "B")
        run(sa, ta, "enable", "conf t", "router ospf 1",
            "network 10.0.0.0 0.0.0.3 area 0", "end")
        run(sb, tb, "configure",
            "set interfaces ge-0/0/1 unit 0 family inet address 172.16.9.1/24",
            "set protocols ospf area 0 interface ge-0/0/0", "commit", "exit")
        out = run(sa, ta, "show ip route")
        self.assertIn("O        172.16.9.0/24 [110/2] via 10.0.0.2", out)

    def test_interface_down_kills_adjacency(self):
        topo, if_a, if_b = two_router_topo()
        _, sa, ta = attach(topo, "A")
        _, sb, tb = attach(topo, "B")
        run(sa, ta, "enable", "conf t", "router ospf 1",
            "network 10.0.0.0 0.0.0.3 area 0", "end")
        run(sb, tb, "configure",
            "set protocols ospf area 0 interface ge-0/0/0", "commit", "exit")
        run(sa, ta, "conf t", "interface GigabitEthernet0/0", "shutdown", "end")
        out = run(sa, ta, "show ip ospf neighbor")
        self.assertNotIn("FULL", out)

    def test_vrp_ospf_peer(self):
        topo = Topology.from_dict({
            "devices": [
                {"name": "A", "vendor": "huawei_vrp",
                 "interfaces": {"GigabitEthernet0/0/0": {"ip": "10.0.0.1/30"}}},
                {"name": "B", "vendor": "cisco_ios",
                 "interfaces": {"GigabitEthernet0/0": {"ip": "10.0.0.2/30"}}},
            ],
            "links": [["A:GigabitEthernet0/0/0", "B:GigabitEthernet0/0"]],
        })
        _, sa, ta = attach(topo, "A")
        _, sb, tb = attach(topo, "B")
        run(sa, ta, "system-view", "ospf 1", "area 0",
            "network 10.0.0.0 0.0.0.3", "return")
        run(sb, tb, "enable", "conf t", "router ospf 1",
            "network 10.0.0.0 0.0.0.3 area 0", "end")
        out = run(sa, ta, "display ospf peer")
        self.assertIn("State: Full", out)

    def test_ios_per_interface_ospf(self):
        topo, if_a, if_b = two_router_topo()
        _, sa, ta = attach(topo, "A")
        _, sb, tb = attach(topo, "B")
        run(sa, ta, "enable", "conf t", "interface GigabitEthernet0/0",
            "ip ospf 1 area 0", "end")
        run(sb, tb, "configure",
            "set protocols ospf area 0 interface ge-0/0/0", "commit", "exit")
        out = run(sa, ta, "show ip ospf neighbor")
        self.assertIn("FULL/DR", out)

    def test_nxos_ospf_requires_feature(self):
        dev, s, term = make_device("cisco_nxos", "N1")
        out = run(s, term, "conf t", "router ospf 1")
        self.assertIn("% Invalid command", out)
        run(s, term, "feature ospf")
        out = run(s, term, "router ospf 1")
        self.assertNotIn("% Invalid command", out)
        self.assertEqual(s.mode, "config-router-ospf")


class BGPTest(unittest.TestCase):
    def _pair(self):
        topo = Topology.from_dict({
            "devices": [
                {"name": "A", "vendor": "cisco_ios",
                 "interfaces": {"GigabitEthernet0/0": {"ip": "10.0.0.1/30"}}},
                {"name": "B", "vendor": "juniper_junos",
                 "interfaces": {"ge-0/0/0": {"ip": "10.0.0.2/30"}}},
            ],
            "links": [["A:GigabitEthernet0/0", "B:ge-0/0/0"]],
        })
        return topo

    def test_session_establishment(self):
        topo = self._pair()
        _, sa, ta = attach(topo, "A")
        _, sb, tb = attach(topo, "B")
        run(sa, ta, "enable", "conf t", "router bgp 65001",
            "neighbor 10.0.0.2 remote-as 65002", "end")
        out = run(sa, ta, "show ip bgp summary")
        self.assertIn("Active", out)   # peer not configured yet
        run(sb, tb, "configure",
            "set routing-options autonomous-system 65002",
            "set protocols bgp group ebgp neighbor 10.0.0.1 peer-as 65001",
            "commit", "exit")
        out = run(sa, ta, "show ip bgp summary")
        self.assertIn("local AS number 65001", out)
        self.assertNotIn("Active", out)
        out = run(sb, tb, "show bgp summary")
        self.assertIn("Establ", out)

    def test_wrong_as_stays_active(self):
        topo = self._pair()
        _, sa, ta = attach(topo, "A")
        _, sb, tb = attach(topo, "B")
        run(sa, ta, "enable", "conf t", "router bgp 65001",
            "neighbor 10.0.0.2 remote-as 65099", "end")   # wrong AS
        run(sb, tb, "configure",
            "set routing-options autonomous-system 65002",
            "set protocols bgp group ebgp neighbor 10.0.0.1 peer-as 65001",
            "commit", "exit")
        out = run(sa, ta, "show ip bgp summary")
        self.assertIn("Active", out)

    def test_bgp_not_active_message(self):
        dev, s, term = make_device("cisco_ios", "R1")
        run(s, term, "enable")
        out = run(s, term, "show ip bgp summary")
        self.assertIn("% BGP not active", out)

    def test_huawei_fortinet_bgp(self):
        topo = Topology.from_dict({
            "devices": [
                {"name": "A", "vendor": "huawei_vrp",
                 "interfaces": {"GigabitEthernet0/0/0": {"ip": "10.0.0.1/30"}}},
                {"name": "B", "vendor": "fortios",
                 "interfaces": {"port1": {"ip": "10.0.0.2/30"}}},
            ],
            "links": [["A:GigabitEthernet0/0/0", "B:port1"]],
        })
        _, sa, ta = attach(topo, "A")
        _, sb, tb = attach(topo, "B")
        run(sa, ta, "system-view", "bgp 65001",
            "peer 10.0.0.2 as-number 65002", "return")
        run(sb, tb, "config router bgp", "set as 65002", "config neighbor",
            "edit 10.0.0.1", "set remote-as 65001", "next", "end", "end")
        out = run(sa, ta, "display bgp peer")
        self.assertIn("Established", out)
        out = run(sb, tb, "get router info bgp summary")
        self.assertIn("local AS number 65002", out)
        self.assertNotIn("Active", out)


class BFDTest(unittest.TestCase):
    def test_ios_junos_bfd_session(self):
        topo = Topology.from_dict({
            "devices": [
                {"name": "A", "vendor": "cisco_ios",
                 "interfaces": {"GigabitEthernet0/0": {"ip": "10.0.0.1/30"}}},
                {"name": "B", "vendor": "juniper_junos",
                 "interfaces": {"ge-0/0/0": {"ip": "10.0.0.2/30"}}},
            ],
            "links": [["A:GigabitEthernet0/0", "B:ge-0/0/0"]],
        })
        _, sa, ta = attach(topo, "A")
        _, sb, tb = attach(topo, "B")
        run(sa, ta, "enable", "conf t", "interface GigabitEthernet0/0",
            "bfd interval 300 min_rx 300 multiplier 3", "end")
        out = run(sa, ta, "show bfd neighbors")
        self.assertNotIn("10.0.0.2", out)   # one-sided: no session
        run(sb, tb, "configure",
            "set protocols ospf area 0 interface ge-0/0/0 "
            "bfd-liveness-detection minimum-interval 300",
            "commit", "exit")
        out = run(sa, ta, "show bfd neighbors")
        self.assertIn("10.0.0.2", out)
        self.assertIn("Up", out)
        out = run(sb, tb, "show bfd session")
        self.assertIn("10.0.0.1", out)
        self.assertIn("1 sessions, 1 clients", out)

    def test_nxos_bfd_requires_feature(self):
        dev, s, term = make_device("cisco_nxos", "N1")
        run(s, term, "conf t", "interface Ethernet1/1")
        out = run(s, term, "bfd interval 250 min_rx 250 multiplier 3")
        self.assertIn("% Invalid command", out)
        run(s, term, "exit", "feature bfd", "interface Ethernet1/1")
        out = run(s, term, "bfd interval 250 min_rx 250 multiplier 3")
        self.assertNotIn("% Invalid command", out)
        self.assertTrue(dev.state.get_interface("Ethernet1/1").bfd)

    def test_huawei_bfd_needs_global_enable(self):
        dev, s, term = make_device("huawei_vrp", "HW1")
        run(s, term, "system-view", "interface GigabitEthernet0/0/0")
        out = run(s, term, "ospf bfd enable")
        self.assertIn("Error: Please enable BFD in the system view first.", out)
        run(s, term, "quit", "bfd", "quit", "interface GigabitEthernet0/0/0")
        out = run(s, term, "ospf bfd enable")
        self.assertNotIn("Error", out)
        self.assertTrue(dev.state.get_interface("GigabitEthernet0/0/0").bfd)

    def test_fortios_bfd_flag(self):
        dev, s, term = make_device("fortios", "FGT1")
        run(s, term, "config system interface", "edit port1",
            "set bfd enable", "end")
        self.assertTrue(dev.state.get_interface("port1").bfd)
        out = run(s, term, "show system interface")
        self.assertIn("set bfd enable", out)


class StackTest(unittest.TestCase):
    def setUp(self):
        self.dev, self.s, self.term = make_device("cisco_ios", "SW1",
                                                  model="c9300")
        run(self.s, self.term, "enable")

    def test_provision_adds_member_and_ports(self):
        run(self.s, self.term, "conf t", "switch 2 provision c9300-24t", "end")
        out = run(self.s, self.term, "show switch")
        self.assertIn("*1       Active", out)
        self.assertIn("2       Standby", out)
        self.assertIsNotNone(self.dev.state.get_interface("GigabitEthernet2/0/24"))

    def test_priority_change_with_confirm(self):
        run(self.s, self.term, "conf t", "switch 2 provision c9300-24t", "end")
        run(self.s, self.term, "switch 2 priority 15", "y")
        out = run(self.s, self.term, "show switch")
        # member 2 now has the highest priority -> Active
        lines = [l for l in out.splitlines() if l.strip().startswith("*")]
        self.assertIn("*2", lines[0])

    def test_remove_provisioned_member(self):
        run(self.s, self.term, "conf t", "switch 2 provision c9300-24t")
        run(self.s, self.term, "no switch 2 provision", "end")
        self.assertIsNone(self.dev.state.get_interface("GigabitEthernet2/0/1"))
        out = run(self.s, self.term, "show switch")
        self.assertNotIn("2       ", out.split("Switch#")[1])

    def test_cannot_remove_active(self):
        out = run(self.s, self.term, "conf t", "no switch 1 provision")
        self.assertIn("%Cannot remove the active switch", out)

    def test_inventory_lists_members(self):
        run(self.s, self.term, "conf t", "switch 2 provision c9300-24t", "end")
        out = run(self.s, self.term, "show inventory")
        self.assertIn('NAME: "Switch 1"', out)
        self.assertIn('NAME: "Switch 2"', out)


class SRXPolicyTest(unittest.TestCase):
    def setUp(self):
        self.dev, self.s, self.term = make_device("juniper_junos", "fw1",
                                                  model="srx345")

    def _base_zones(self):
        run(self.s, self.term, "configure",
            "set security zones security-zone trust interfaces ge-0/0/1",
            "set security zones security-zone untrust interfaces ge-0/0/0")

    def test_policy_lifecycle(self):
        self._base_zones()
        run(self.s, self.term,
            "set security policies from-zone trust to-zone untrust "
            "policy allow-web match source-address any",
            "set security policies from-zone trust to-zone untrust "
            "policy allow-web match destination-address any",
            "set security policies from-zone trust to-zone untrust "
            "policy allow-web match application junos-http",
            "set security policies from-zone trust to-zone untrust "
            "policy allow-web then permit",
            "commit", "exit")
        out = run(self.s, self.term, "show security policies")
        self.assertIn("From zone: trust, To zone: untrust", out)
        self.assertIn("Policy: allow-web", out)
        self.assertIn("Action: permit", out)
        out = run(self.s, self.term, "show configuration")
        self.assertIn("from-zone trust to-zone untrust", out)
        self.assertIn("application junos-http;", out)

    def test_commit_rejects_incomplete_policy(self):
        self._base_zones()
        out = run(self.s, self.term,
                  "set security policies from-zone trust to-zone untrust "
                  "policy broken match source-address any",
                  "commit")
        self.assertIn("Missing mandatory statement", out)
        self.assertIn("configuration check-out failed", out)
        self.assertEqual(self.s.mode, "conf")   # still in config mode
        self.assertEqual(self.dev.state.extras.get("policies"), None)

    def test_commit_rejects_undefined_zone(self):
        out = run(self.s, self.term, "configure",
                  "set security policies from-zone trust to-zone untrust "
                  "policy p1 match source-address any",
                  "set security policies from-zone trust to-zone untrust "
                  "policy p1 match destination-address any",
                  "set security policies from-zone trust to-zone untrust "
                  "policy p1 match application any",
                  "set security policies from-zone trust to-zone untrust "
                  "policy p1 then permit",
                  "commit")
        self.assertIn("Security zone trust referred by policies does not exist", out)

    def test_default_policy_message(self):
        out = run(self.s, self.term, "show security policies")
        self.assertIn("Default policy: deny-all", out)


class FortiOSPFSectionTest(unittest.TestCase):
    def setUp(self):
        self.dev, self.s, self.term = make_device("fortios", "FGT1")
        run(self.s, self.term, "config system interface", "edit port1",
            "set ip 10.0.0.2 255.255.255.252", "end")

    def test_area_datasource_validation(self):
        out = run(self.s, self.term, "config router ospf", "config network",
                  "edit 1", "set prefix 10.0.0.0 255.255.255.252",
                  "set area 0.0.0.0")
        self.assertIn("entry not found in datasource", out)

    def test_full_ospf_config(self):
        run(self.s, self.term, "config router ospf",
            "set router-id 10.0.0.2",
            "config area", "edit 0.0.0.0", "next", "end",
            "config network", "edit 1",
            "set prefix 10.0.0.0 255.255.255.252",
            "set area 0.0.0.0", "next", "end", "end")
        self.assertEqual(self.dev.state.ospf["areas"].get("port1"), 0)
        out = run(self.s, self.term, "show full-configuration")
        self.assertIn("config router ospf", out)
        self.assertIn("set prefix 10.0.0.0 255.255.255.252", out)


class VDOMTest(unittest.TestCase):
    def setUp(self):
        self.dev, self.s, self.term = make_device("fortios", "FGT1")

    def _enable_vdoms(self):
        run(self.s, self.term, "config system global",
            "set vdom-mode multi-vdom", "end")

    def test_enable_multi_vdom(self):
        out = run(self.s, self.term, "config system global",
                  "set vdom-mode multi-vdom", "end")
        self.assertIn("logged out", out)
        self.assertEqual(self.s.mode, "mvdom_top")
        out = run(self.s, self.term, "get system status")
        self.assertIn("Virtual domain configuration: multiple", out)

    def test_vdom_context_and_prompt(self):
        self._enable_vdoms()
        run(self.s, self.term, "config vdom", "edit dmz")
        self.assertEqual(self.s.prompt(), "FGT1 (dmz) # ")
        # firewall config works inside the vdom
        out = run(self.s, self.term, "config firewall policy", "edit 1",
                  "set srcintf port1", "set dstintf port2",
                  "set srcaddr all", "set dstaddr all", "set action accept",
                  "set schedule always", "set service ALL", "end")
        self.assertNotIn("fail", out)
        run(self.s, self.term, "end")
        self.assertEqual(self.s.mode, "mvdom_top")

    def test_interface_vdom_assignment(self):
        self._enable_vdoms()
        run(self.s, self.term, "config vdom", "edit dmz", "end")
        run(self.s, self.term, "config global",
            "config system interface", "edit port3", "set vdom dmz", "end")
        run(self.s, self.term, "end")
        self.assertEqual(self.dev.personality.iface_vdom["port3"], "dmz")

    def test_unknown_vdom_rejected(self):
        self._enable_vdoms()
        run(self.s, self.term, "config global", "config system interface",
            "edit port3")
        out = run(self.s, self.term, "set vdom nosuch")
        self.assertIn("entry not found in datasource", out)

    def test_cannot_delete_root(self):
        self._enable_vdoms()
        out = run(self.s, self.term, "config vdom", "delete root")
        self.assertIn("Cannot delete the management VDOM.", out)

    def test_new_sessions_start_at_vdom_top(self):
        self._enable_vdoms()
        term2 = Term()
        s2 = Session(self.dev.state, self.dev.personality, term2.write)
        self.assertEqual(s2.mode, "mvdom_top")


if __name__ == "__main__":
    unittest.main()
