"""Behavioural tests for each vendor personality."""

import unittest

from helpers import make_device, run


class CiscoIOSTest(unittest.TestCase):
    def setUp(self):
        self.dev, self.s, self.term = make_device("cisco_ios", "R1")

    def test_prompt_and_modes(self):
        self.assertEqual(self.s.prompt(), "R1>")
        run(self.s, self.term, "enable")
        self.assertEqual(self.s.prompt(), "R1#")
        run(self.s, self.term, "configure terminal")
        self.assertEqual(self.s.prompt(), "R1(config)#")
        run(self.s, self.term, "end")
        self.assertEqual(self.s.prompt(), "R1#")

    def test_abbreviations(self):
        run(self.s, self.term, "en")
        out = run(self.s, self.term, "sh ip int br")
        self.assertIn("Interface", out)
        self.assertIn("GigabitEthernet0/0", out)

    def test_hostname_change(self):
        run(self.s, self.term, "enable", "conf t", "hostname CORE1")
        self.assertEqual(self.s.prompt(), "CORE1(config)#")
        self.assertEqual(self.dev.state.hostname, "CORE1")

    def test_interface_config_and_show(self):
        run(self.s, self.term,
            "enable", "conf t", "interface gi0/0",
            "ip address 192.0.2.1 255.255.255.0", "no shutdown", "end")
        out = run(self.s, self.term, "show ip interface brief")
        self.assertIn("192.0.2.1", out)
        out = run(self.s, self.term, "show running-config")
        self.assertIn("ip address 192.0.2.1 255.255.255.0", out)

    def test_interface_abbreviation_expansion(self):
        run(self.s, self.term, "enable", "conf t", "int lo5")
        self.assertEqual(self.s.ctx["ifname"], "Loopback5")
        self.assertEqual(self.s.prompt(), "R1(config-if)#")

    def test_shutdown_reflected_in_status(self):
        run(self.s, self.term, "enable", "conf t", "int gi0/1", "shutdown", "end")
        out = run(self.s, self.term, "show ip interface brief")
        self.assertIn("administratively down", out)

    def test_invalid_command_caret(self):
        run(self.s, self.term, "enable")
        out = run(self.s, self.term, "shw version")
        self.assertIn("% Invalid input detected at '^' marker.", out)
        self.assertIn("^", out.splitlines()[0])

    def test_incomplete_command(self):
        run(self.s, self.term, "enable", "conf t")
        out = run(self.s, self.term, "ip route")
        self.assertIn("% Incomplete command.", out)

    def test_vlan_config(self):
        run(self.s, self.term, "enable", "conf t", "vlan 10", "name USERS", "end")
        out = run(self.s, self.term, "show vlan brief")
        self.assertIn("USERS", out)

    def test_ping_own_ip(self):
        run(self.s, self.term, "enable", "conf t", "int gi0/0",
            "ip address 10.0.0.1 255.255.255.0", "end")
        out = run(self.s, self.term, "ping 10.0.0.1")
        self.assertIn("!!!!!", out)
        out = run(self.s, self.term, "ping 10.9.9.9")
        self.assertIn(".....", out)

    def test_do_command_in_config_mode(self):
        run(self.s, self.term, "enable", "conf t")
        out = run(self.s, self.term, "do show ip interface brief")
        self.assertIn("Interface", out)

    def test_help(self):
        run(self.s, self.term, "enable")
        out = run(self.s, self.term, "show ?")
        self.assertIn("version", out)
        self.assertIn("running-config", out)

    def test_static_route(self):
        run(self.s, self.term, "enable", "conf t",
            "ip route 172.16.0.0 255.255.0.0 10.0.0.254", "end")
        out = run(self.s, self.term, "show ip route")
        self.assertIn("S        172.16.0.0/16 [1/0] via 10.0.0.254", out)


class JunosTest(unittest.TestCase):
    def setUp(self):
        self.dev, self.s, self.term = make_device("juniper_junos", "vsrx1")

    def test_prompts(self):
        self.assertEqual(self.s.prompt(), "admin@vsrx1> ")
        run(self.s, self.term, "configure")
        self.assertEqual(self.s.prompt(), "admin@vsrx1# ")

    def test_set_hostname_requires_commit(self):
        run(self.s, self.term, "configure", "set system host-name fw1")
        self.assertEqual(self.dev.state.hostname, "vsrx1")  # not yet applied
        run(self.s, self.term, "commit")
        self.assertEqual(self.dev.state.hostname, "fw1")
        self.assertEqual(self.s.prompt(), "admin@fw1# ")

    def test_set_address_and_terse(self):
        run(self.s, self.term, "configure",
            "set interfaces ge-0/0/0 unit 0 family inet address 10.0.12.2/24",
            "commit", "exit")
        out = run(self.s, self.term, "show interfaces terse")
        self.assertIn("10.0.12.2/24", out)
        self.assertIn("ge-0/0/0.0", out)

    def test_rollback_discards(self):
        run(self.s, self.term, "configure",
            "set system host-name other", "rollback", "commit")
        self.assertEqual(self.dev.state.hostname, "vsrx1")

    def test_exit_without_commit_warns_and_discards(self):
        out = run(self.s, self.term, "configure",
                  "set system host-name other", "exit")
        self.assertIn("changed but not committed", out)
        self.assertEqual(self.dev.state.hostname, "vsrx1")
        self.assertEqual(self.s.mode, "op")

    def test_show_configuration(self):
        out = run(self.s, self.term, "show configuration")
        self.assertIn("host-name vsrx1;", out)
        self.assertIn("interfaces {", out)

    def test_unknown_command(self):
        out = run(self.s, self.term, "displai version")
        self.assertIn("unknown command.", out)

    def test_run_operational_from_config(self):
        run(self.s, self.term, "configure")
        out = run(self.s, self.term, "run show version")
        self.assertIn("Junos:", out)

    def test_compare(self):
        run(self.s, self.term, "configure", "set system host-name fw9")
        out = run(self.s, self.term, "show | compare")
        self.assertIn("-  host-name vsrx1;", out)
        self.assertIn("+  host-name fw9;", out)


class AristaEOSTest(unittest.TestCase):
    def setUp(self):
        self.dev, self.s, self.term = make_device("arista_eos", "sw1")

    def test_show_version_is_arista(self):
        run(self.s, self.term, "enable")
        out = run(self.s, self.term, "show version")
        self.assertIn("Arista", out)
        self.assertNotIn("Cisco", out)

    def test_ethernet_interface_naming(self):
        run(self.s, self.term, "enable", "conf t", "interface et1")
        self.assertEqual(self.s.ctx["ifname"], "Ethernet1")

    def test_linux_style_ping(self):
        run(self.s, self.term, "enable", "conf t", "int et1",
            "ip address 10.1.1.1 255.255.255.0", "end")
        out = run(self.s, self.term, "ping 10.1.1.1")
        self.assertIn("packets transmitted", out)

    def test_show_hostname(self):
        out = run(self.s, self.term, "show hostname")
        self.assertIn("Hostname: sw1", out)


class HuaweiVRPTest(unittest.TestCase):
    def setUp(self):
        self.dev, self.s, self.term = make_device("huawei_vrp", "HW1")

    def test_prompts_and_views(self):
        self.assertEqual(self.s.prompt(), "<HW1>")
        run(self.s, self.term, "system-view")
        self.assertEqual(self.s.prompt(), "[HW1]")
        run(self.s, self.term, "interface GigabitEthernet0/0/0")
        self.assertEqual(self.s.prompt(), "[HW1-GigabitEthernet0/0/0]")
        run(self.s, self.term, "quit")
        self.assertEqual(self.s.prompt(), "[HW1]")
        run(self.s, self.term, "return")
        self.assertEqual(self.s.prompt(), "<HW1>")

    def test_sysname(self):
        run(self.s, self.term, "system-view", "sysname CE1")
        self.assertEqual(self.s.prompt(), "[CE1]")

    def test_display_ip_int_brief(self):
        run(self.s, self.term, "system-view", "interface GigabitEthernet0/0/1",
            "ip address 10.2.2.2 255.255.255.0", "return")
        out = run(self.s, self.term, "display ip interface brief")
        self.assertIn("10.2.2.2/24", out)

    def test_error_wording(self):
        out = run(self.s, self.term, "displai version")
        self.assertIn("Error: Unrecognized command found at '^' position.", out)

    def test_display_current_configuration(self):
        run(self.s, self.term, "system-view", "interface GigabitEthernet0/0/0",
            "ip address 10.3.3.3 255.255.255.0", "description uplink", "return")
        out = run(self.s, self.term, "display current-configuration")
        self.assertIn("sysname HW1", out)
        self.assertIn("ip address 10.3.3.3 255.255.255.0", out)
        self.assertIn("description uplink", out)

    def test_huawei_ping_format(self):
        out = run(self.s, self.term, "ping 203.0.113.9")
        self.assertIn("Request time out", out)


class TopologyTest(unittest.TestCase):
    def _topo(self):
        from netsim.topology import Topology
        return Topology.from_dict({
            "devices": [
                {"name": "R1", "vendor": "cisco_ios",
                 "interfaces": {"GigabitEthernet0/0": {"ip": "10.0.12.1/24"}}},
                {"name": "R2", "vendor": "juniper_junos",
                 "interfaces": {"ge-0/0/0": {"ip": "10.0.12.2/24"}}},
                {"name": "R3", "vendor": "huawei_vrp",
                 "interfaces": {"GigabitEthernet0/0/0": {"ip": "10.0.34.3/24"}}},
            ],
            "links": [["R1:GigabitEthernet0/0", "R2:ge-0/0/0"]],
        })

    def test_ping_across_link(self):
        topo = self._topo()
        r1 = topo.devices["R1"].state
        self.assertTrue(r1.can_reach("10.0.12.2"))   # linked neighbour
        self.assertFalse(r1.can_reach("10.0.34.3"))  # not linked

    def test_link_down_when_interface_shut(self):
        topo = self._topo()
        r1 = topo.devices["R1"].state
        topo.devices["R2"].state.get_interface("ge-0/0/0").admin_up = False
        self.assertFalse(r1.can_reach("10.0.12.2"))

    def test_cross_vendor_session_ping(self):
        from helpers import make_device, run
        topo = self._topo()
        r1 = topo.devices["R1"]
        from netsim.engine import Session
        from helpers import Term
        term = Term()
        s = Session(r1.state, r1.personality, term.write)
        out = run(s, term, "ping 10.0.12.2")
        self.assertIn("!!!!!", out)


if __name__ == "__main__":
    unittest.main()
