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
            "no switchport", "ip address 10.1.1.1 255.255.255.0", "end")
        out = run(self.s, self.term, "ping 10.1.1.1")
        self.assertIn("5 packets transmitted, 5 received", out)

    def test_switched_interface_rejects_ip(self):
        run(self.s, self.term, "enable", "conf t", "int et2")
        out = run(self.s, self.term, "ip address 10.1.1.2 255.255.255.0")
        self.assertIn("% IP address cannot be assigned to a switched interface", out)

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


class FortiOSTest(unittest.TestCase):
    def setUp(self):
        self.dev, self.s, self.term = make_device("fortios", "FGT1")

    def test_prompts_and_sections(self):
        self.assertEqual(self.s.prompt(), "FGT1 # ")
        run(self.s, self.term, "config system interface")
        self.assertEqual(self.s.prompt(), "FGT1 (interface) # ")
        run(self.s, self.term, "edit port1")
        self.assertEqual(self.s.prompt(), "FGT1 (port1) # ")
        run(self.s, self.term, "next")
        self.assertEqual(self.s.prompt(), "FGT1 (interface) # ")
        run(self.s, self.term, "end")
        self.assertEqual(self.s.prompt(), "FGT1 # ")

    def test_set_ip_applied_on_next(self):
        run(self.s, self.term, "config system interface", "edit port1",
            "set ip 10.0.25.5 255.255.255.0")
        # not applied until next/end
        self.assertIsNone(self.dev.state.get_interface("port1").ip)
        run(self.s, self.term, "next", "end")
        self.assertEqual(self.dev.state.get_interface("port1").ip, "10.0.25.5")

    def test_abort_discards(self):
        run(self.s, self.term, "config system interface", "edit port1",
            "set ip 10.9.9.9 255.255.255.0", "abort")
        self.assertIsNone(self.dev.state.get_interface("port1").ip)
        self.assertEqual(self.s.mode, "top")

    def test_hostname_via_system_global(self):
        run(self.s, self.term, "config system global",
            "set hostname FW-TOKYO", "end")
        self.assertEqual(self.s.prompt(), "FW-TOKYO # ")

    def test_set_status_down(self):
        run(self.s, self.term, "config system interface", "edit port2",
            "set status down", "end")
        self.assertFalse(self.dev.state.get_interface("port2").admin_up)

    def test_new_interface_entry(self):
        out = run(self.s, self.term, "config system interface", "edit port9")
        self.assertIn("new entry 'port9' added", out)

    def test_static_route(self):
        run(self.s, self.term, "config router static", "edit 1",
            "set dst 172.16.0.0 255.255.0.0", "set gateway 10.0.25.2",
            "next", "end")
        out = run(self.s, self.term, "get router info routing-table all")
        self.assertIn("S       172.16.0.0/16 [10/0] via 10.0.25.2", out)

    def test_show_full_configuration(self):
        run(self.s, self.term, "config system interface", "edit port1",
            "set ip 10.0.25.5 255.255.255.0", "set description \"to R2\"", "end")
        out = run(self.s, self.term, "show full-configuration")
        self.assertIn('set hostname "FGT1"', out)
        self.assertIn("set ip 10.0.25.5 255.255.255.0", out)
        self.assertIn('set description "to R2"', out)

    def test_get_system_status(self):
        out = run(self.s, self.term, "get system status")
        self.assertIn("Version: FortiGate-VM64", out)
        self.assertIn("Hostname: FGT1", out)

    def test_execute_ping(self):
        run(self.s, self.term, "config system interface", "edit port1",
            "set ip 10.0.0.1 255.255.255.0", "end")
        out = run(self.s, self.term, "execute ping 10.0.0.1")
        self.assertIn("5 packets transmitted, 5 packets received", out)
        out = run(self.s, self.term, "execute ping 10.9.9.9")
        self.assertIn("Timeout ...", out)

    def test_parse_error_wording(self):
        out = run(self.s, self.term, "gte system status")
        self.assertIn("command parse error before 'gte'", out)
        self.assertIn("Command fail. Return code -160", out)

    def test_abbreviation(self):
        out = run(self.s, self.term, "get sys stat")
        self.assertIn("Hostname: FGT1", out)


class CiscoNXOSTest(unittest.TestCase):
    def setUp(self):
        self.dev, self.s, self.term = make_device("cisco_nxos", "N9K1")

    def test_lands_in_privileged_exec(self):
        self.assertEqual(self.s.prompt(), "N9K1#")

    def test_show_version_is_nxos(self):
        out = run(self.s, self.term, "show version")
        self.assertIn("Cisco Nexus Operating System (NX-OS) Software", out)
        self.assertIn("Nexus9000", out)

    def test_ports_default_to_l2(self):
        out = run(self.s, self.term, "conf t", "interface Ethernet1/1",
                  "ip address 10.0.16.6/24")
        self.assertIn("ERROR: IP addresses may not be configured on L2 links", out)
        self.assertIsNone(self.dev.state.get_interface("Ethernet1/1").ip)

    def test_cidr_ip_address(self):
        run(self.s, self.term, "conf t", "interface Ethernet1/1",
            "no switchport", "ip address 10.0.16.6/24", "end")
        iface = self.dev.state.get_interface("Ethernet1/1")
        self.assertEqual(iface.ip, "10.0.16.6")
        self.assertEqual(iface.prefixlen, 24)

    def test_legacy_mask_ip_address_still_works(self):
        run(self.s, self.term, "conf t", "interface Ethernet1/2",
            "no switchport", "ip address 10.0.17.6 255.255.255.0", "end")
        self.assertEqual(self.dev.state.get_interface("Ethernet1/2").ip, "10.0.17.6")

    def test_feature_model(self):
        run(self.s, self.term, "conf t", "feature ospf", "feature bgp", "end")
        out = run(self.s, self.term, "show feature")
        self.assertIn("ospf", out)
        lines = [l for l in out.splitlines() if l.startswith("ospf")]
        self.assertIn("enabled", lines[0])
        out = run(self.s, self.term, "show running-config")
        self.assertIn("feature bgp", out)
        run(self.s, self.term, "conf t", "no feature ospf", "end")
        out = run(self.s, self.term, "show feature")
        lines = [l for l in out.splitlines() if l.startswith("ospf")]
        self.assertIn("disabled", lines[0])

    def test_show_ip_int_brief_nxos_format(self):
        run(self.s, self.term, "conf t", "interface mgmt0",
            "ip address 172.16.0.6/24", "end")
        out = run(self.s, self.term, "show ip interface brief")
        self.assertIn('IP Interface Status for VRF "default"(1)', out)
        self.assertIn("protocol-up/link-up/admin-up", out)

    def test_nxos_error_wording(self):
        out = run(self.s, self.term, "shw version")
        self.assertIn("% Invalid command at '^' marker.", out)

    def test_switchname(self):
        run(self.s, self.term, "conf t", "switchname NX-CORE", "end")
        self.assertEqual(self.s.prompt(), "NX-CORE#")

    def test_interface_abbreviation(self):
        run(self.s, self.term, "conf t", "interface eth1/3")
        self.assertEqual(self.s.ctx["ifname"], "Ethernet1/3")

    def test_linux_style_ping(self):
        out = run(self.s, self.term, "ping 10.99.99.99")
        self.assertIn("100.00% packet loss", out)


class HardwareProfileTest(unittest.TestCase):
    def test_c9300_profile(self):
        dev, s, term = make_device("cisco_ios", "SW1", model="c9300")
        self.assertIsNotNone(dev.state.get_interface("GigabitEthernet1/0/1"))
        self.assertIsNotNone(dev.state.get_interface("GigabitEthernet1/0/24"))
        run(s, term, "enable")
        out = run(s, term, "show version")
        self.assertIn("Cisco IOS XE Software, Version 17.06.05", out)
        self.assertIn("CAT9K_IOSXE", out)
        self.assertIn("C9300-24T", out)
        self.assertIn("[Bengaluru]", out)

    def test_c9200_profile(self):
        dev, s, term = make_device("cisco_ios", "SW2", model="9200")
        out = run(s, term, "show version")
        self.assertIn("CAT9K_LITE_IOSXE", out)
        self.assertIn("C9200-24T", out)

    def test_c8300_profile(self):
        dev, s, term = make_device("cisco_ios", "ER1", model="c8300")
        self.assertIsNotNone(dev.state.get_interface("GigabitEthernet0/0/0"))
        self.assertIsNotNone(dev.state.get_interface("GigabitEthernet0/0/5"))
        out = run(s, term, "show version")
        self.assertIn("C8300-1N1S-6T", out)
        self.assertIn("c8000be", out)
        self.assertIn("[Cupertino]", out)  # default 17.9.4

    def test_os_version_selection(self):
        dev, s, term = make_device("cisco_ios", "SW1",
                                   model="c9300", os_version="17.12.3")
        out = run(s, term, "show version")
        self.assertIn("Version 17.12.3", out)
        self.assertIn("[Dublin]", out)

    def test_os_version_partial_match(self):
        dev, s, term = make_device("cisco_ios", "SW1",
                                   model="c9300", os_version="17.9")
        out = run(s, term, "show version")
        self.assertIn("Version 17.9.4", out)

    def test_unknown_model_rejected(self):
        with self.assertRaises(ValueError) as ctx:
            make_device("cisco_ios", "X", model="c6500")
        self.assertIn("available:", str(ctx.exception))

    def test_unknown_version_rejected(self):
        with self.assertRaises(ValueError):
            make_device("cisco_ios", "X", model="c9300", os_version="12.2")

    def test_classic_ios_profile(self):
        dev, s, term = make_device("cisco_ios", "R1", model="iosv")
        out = run(s, term, "show version")
        self.assertIn("Version 15.9(3)M6", out)
        self.assertNotIn("IOS XE", out)

    def test_srx345_profile(self):
        dev, s, term = make_device("juniper_junos", "srx1", model="srx345")
        self.assertIsNotNone(dev.state.get_interface("ge-0/0/15"))
        self.assertIsNotNone(dev.state.get_interface("fxp0"))
        out = run(s, term, "show version")
        self.assertIn("Model: srx345", out)

    def test_nexus9200_profile(self):
        dev, s, term = make_device("cisco_nxos", "N1", model="n9200")
        self.assertIsNotNone(dev.state.get_interface("Ethernet1/36"))
        out = run(s, term, "show version")
        self.assertIn("C9236C", out)

    def test_nxos_93_image_name(self):
        dev, s, term = make_device("cisco_nxos", "N1", os_version="9.3(13)")
        out = run(s, term, "show version")
        self.assertIn("nxos.9.3.13.bin", out)
        self.assertIn("version 9.3(13)", out)

    def test_fortigate_100f_profile(self):
        dev, s, term = make_device("fortios", "FGT1", model="100f")
        self.assertIsNotNone(dev.state.get_interface("wan1"))
        self.assertIsNotNone(dev.state.get_interface("port16"))
        out = run(s, term, "get system status")
        self.assertIn("Version: FortiGate-100F", out)

    def test_fortios_version_selection(self):
        dev, s, term = make_device("fortios", "FGT1", os_version="v7.2")
        out = run(s, term, "get system status")
        self.assertIn("v7.2.8,build1639", out)
        self.assertIn("Branch point: 1639", out)

    def test_topology_json_model_selection(self):
        from netsim.topology import Topology
        topo = Topology.from_dict({
            "devices": [
                {"name": "SW1", "vendor": "cisco_ios", "model": "c9300",
                 "os_version": "17.6.5"},
                {"name": "FW1", "vendor": "juniper_junos", "model": "srx345"},
            ],
        })
        self.assertEqual(topo.devices["SW1"].personality.model, "C9300-24T")
        self.assertEqual(topo.devices["FW1"].personality.model, "srx345")

    def test_natural_interface_sort(self):
        dev, s, term = make_device("cisco_ios", "SW1", model="c9300")
        names = [i.name for i in dev.state.sorted_interfaces()]
        self.assertLess(names.index("GigabitEthernet1/0/2"),
                        names.index("GigabitEthernet1/0/10"))


class SwitchportModelTest(unittest.TestCase):
    """L2/L3 switchport behaviour on Catalyst 9K profiles."""

    def setUp(self):
        self.dev, self.s, self.term = make_device("cisco_ios", "SW1", model="c9300")
        run(self.s, self.term, "enable")

    def test_l2_port_rejects_ip(self):
        run(self.s, self.term, "conf t", "interface gi1/0/1")
        out = run(self.s, self.term, "ip address 10.0.0.1 255.255.255.0")
        self.assertIn("% IP addresses may not be configured on L2 links.", out)
        self.assertIsNone(self.dev.state.get_interface("GigabitEthernet1/0/1").ip)

    def test_no_switchport_enables_ip(self):
        run(self.s, self.term, "conf t", "interface gi1/0/1",
            "no switchport", "ip address 10.0.0.1 255.255.255.0", "end")
        self.assertEqual(self.dev.state.get_interface("GigabitEthernet1/0/1").ip,
                         "10.0.0.1")

    def test_switchport_wipes_ip(self):
        run(self.s, self.term, "conf t", "interface gi1/0/1",
            "no switchport", "ip address 10.0.0.1 255.255.255.0",
            "switchport", "end")
        self.assertIsNone(self.dev.state.get_interface("GigabitEthernet1/0/1").ip)

    def test_access_vlan_autocreates(self):
        out = run(self.s, self.term, "conf t", "interface gi1/0/2",
                  "switchport mode access", "switchport access vlan 10")
        self.assertIn("% Access VLAN does not exist. Creating vlan 10", out)
        self.assertIn(10, self.dev.state.vlans)

    def test_show_interfaces_status(self):
        run(self.s, self.term, "conf t", "interface gi1/0/1", "no switchport",
            "exit", "interface gi1/0/2", "switchport mode trunk",
            "exit", "interface gi1/0/3", "switchport access vlan 20", "end")
        out = run(self.s, self.term, "show interfaces status")
        lines = {l.split()[0]: l for l in out.splitlines() if l.startswith("Gi")}
        self.assertIn("routed", lines["Gi1/0/1"])
        self.assertIn("trunk", lines["Gi1/0/2"])
        self.assertIn("20", lines["Gi1/0/3"])

    def test_show_interfaces_trunk(self):
        run(self.s, self.term, "conf t", "interface gi1/0/2",
            "switchport mode trunk",
            "switchport trunk allowed vlan 10,20", "end")
        out = run(self.s, self.term, "show interfaces trunk")
        self.assertIn("Gi1/0/2", out)
        self.assertIn("802.1q", out)
        self.assertIn("10,20", out)

    def test_running_config_switchport_lines(self):
        run(self.s, self.term, "conf t", "interface gi1/0/1", "no switchport",
            "ip address 10.0.0.1 255.255.255.0", "exit",
            "interface gi1/0/2", "switchport mode trunk", "end")
        out = run(self.s, self.term, "show running-config")
        self.assertIn(" no switchport", out)
        self.assertIn(" switchport mode trunk", out)

    def test_show_switch_stack(self):
        out = run(self.s, self.term, "show switch")
        self.assertIn("*1       Active", out)

    def test_show_inventory(self):
        out = run(self.s, self.term, "show inventory")
        self.assertIn("PID: C9300-24T", out)

    def test_router_profile_has_no_switchport(self):
        dev, s, term = make_device("cisco_ios", "R1", model="c8300")
        run(s, term, "enable", "conf t", "interface gi0/0/0")
        out = run(s, term, "ip address 10.0.0.1 255.255.255.0")
        self.assertNotIn("L2", out)
        self.assertEqual(dev.state.get_interface("GigabitEthernet0/0/0").ip,
                         "10.0.0.1")
        out = run(s, term, "switchport")
        self.assertIn("% Invalid input", out)


class LicensingTest(unittest.TestCase):
    def setUp(self):
        self.dev, self.s, self.term = make_device("cisco_ios", "SW1", model="c9300")
        run(self.s, self.term, "enable")

    def test_default_license(self):
        out = run(self.s, self.term, "show license summary")
        self.assertIn("network-advantage", out)
        self.assertIn("dna-advantage", out)
        self.assertIn("IN USE", out)

    def test_c9200_defaults_to_essentials(self):
        dev, s, term = make_device("cisco_ios", "SW2", model="c9200")
        out = run(s, term, "show license summary")
        self.assertIn("network-essentials", out)
        self.assertIn("dna-essentials", out)

    def test_license_boot_requires_reload(self):
        out = run(self.s, self.term, "conf t",
                  "license boot level network-essentials addon dna-essentials")
        self.assertIn("take effect on next boot", out)
        run(self.s, self.term, "end")
        # still the old license before reload
        out = run(self.s, self.term, "show license summary")
        self.assertIn("network-advantage", out)
        # show version shows pending level for next reboot
        out = run(self.s, self.term, "show version")
        self.assertIn("network-essentials", out)
        # reload (confirm with empty line) applies it
        run(self.s, self.term, "reload", "")
        self.assertTrue(self.s.done)
        self.assertEqual(self.dev.personality.license_current,
                         ("network-essentials", "dna-essentials"))

    def test_invalid_license_level(self):
        out = run(self.s, self.term, "conf t", "license boot level dna-super")
        self.assertIn("% Invalid input", out)

    def test_reload_cancel(self):
        run(self.s, self.term, "reload", "n")
        self.assertFalse(self.s.done)

    def test_show_license_status(self):
        out = run(self.s, self.term, "show license status")
        self.assertIn("Smart Licensing Using Policy:", out)

    def test_nxos_license_tracks_features(self):
        dev, s, term = make_device("cisco_nxos", "N1")
        out = run(s, term, "show license usage")
        self.assertIn("LAN_ENTERPRISE_SERVICES_PKG", out)
        self.assertIn("Unused", out)
        run(s, term, "conf t", "feature bgp", "end")
        out = run(s, term, "show license usage")
        lan = [l for l in out.splitlines() if "LAN_ENTERPRISE" in l][0]
        self.assertIn("In use", lan)


class NXOSCheckpointTest(unittest.TestCase):
    def setUp(self):
        self.dev, self.s, self.term = make_device("cisco_nxos", "N1")

    def test_checkpoint_and_rollback(self):
        run(self.s, self.term, "checkpoint before-change")
        run(self.s, self.term, "conf t", "switchname CHANGED",
            "feature ospf", "vlan 10", "end")
        self.assertEqual(self.dev.state.hostname, "CHANGED")
        out = run(self.s, self.term,
                  "rollback running-config checkpoint before-change")
        self.assertIn("Rollback completed successfully.", out)
        self.assertEqual(self.dev.state.hostname, "N1")
        self.assertNotIn("ospf", self.dev.personality.features)
        self.assertNotIn(10, self.dev.state.vlans)

    def test_rollback_unknown_checkpoint(self):
        out = run(self.s, self.term,
                  "rollback running-config checkpoint nope")
        self.assertIn("does not exist", out)

    def test_show_module(self):
        dev, s, term = make_device("cisco_nxos", "N2", model="n9200")
        out = run(s, term, "show module")
        self.assertIn("N9K-C9236C", out)
        self.assertIn("36", out)

    def test_nxos_reload_confirm(self):
        run(self.s, self.term, "reload")
        self.assertIsNotNone(self.s.pending_confirm)
        run(self.s, self.term, "n")
        self.assertFalse(self.s.done)
        run(self.s, self.term, "reload", "y")
        self.assertTrue(self.s.done)


class JunosSecurityTest(unittest.TestCase):
    def setUp(self):
        self.dev, self.s, self.term = make_device("juniper_junos", "fw1",
                                                  model="srx345")

    def test_zone_binding_and_show(self):
        run(self.s, self.term, "configure",
            "set security zones security-zone trust interfaces ge-0/0/1",
            "set security zones security-zone untrust interfaces ge-0/0/0",
            "commit", "exit")
        out = run(self.s, self.term, "show security zones")
        self.assertIn("Security zone: trust", out)
        self.assertIn("ge-0/0/1.0", out)
        out = run(self.s, self.term, "show configuration")
        self.assertIn("security-zone trust", out)

    def test_interface_single_zone(self):
        out = run(self.s, self.term, "configure",
                  "set security zones security-zone trust interfaces ge-0/0/1",
                  "set security zones security-zone untrust interfaces ge-0/0/1")
        self.assertIn("already assigned to another zone trust", out)

    def test_show_chassis_hardware_srx345(self):
        out = run(self.s, self.term, "show chassis hardware")
        self.assertIn("SRX345", out)
        self.assertIn("16x GE Base PIC", out)

    def test_show_chassis_hardware_vsrx(self):
        dev, s, term = make_device("juniper_junos", "fw2")
        out = run(s, term, "show chassis hardware")
        self.assertIn("Virtual FPC", out)

    def test_show_system_license(self):
        out = run(self.s, self.term, "show system license")
        self.assertIn("idp-sig", out)
        dev, s, term = make_device("juniper_junos", "fw2")
        out = run(s, term, "show system license")
        self.assertIn("virtual-appliance", out)

    def test_commit_confirmed_rollback_on_exit(self):
        run(self.s, self.term, "configure",
            "set system host-name changed", "commit confirmed")
        self.assertEqual(self.dev.state.hostname, "changed")
        out = run(self.s, self.term, "exit")   # never confirmed
        self.assertIn("automatic rollback", out)
        self.assertEqual(self.dev.state.hostname, "fw1")

    def test_commit_confirmed_then_confirm(self):
        run(self.s, self.term, "configure",
            "set system host-name changed", "commit confirmed", "commit", "exit")
        self.assertEqual(self.dev.state.hostname, "changed")

    def test_request_system_reboot(self):
        run(self.s, self.term, "request system reboot", "yes")
        self.assertTrue(self.s.done)


class FortiFirewallTest(unittest.TestCase):
    def setUp(self):
        self.dev, self.s, self.term = make_device("fortios", "FGT1")

    def test_address_object(self):
        run(self.s, self.term, "config firewall address", "edit lan-net",
            "set subnet 192.168.1.0 255.255.255.0", "next", "end")
        out = run(self.s, self.term, "show firewall address")
        self.assertIn('edit "lan-net"', out)
        self.assertIn("set subnet 192.168.1.0 255.255.255.0", out)

    def test_policy_requires_mandatory_attributes(self):
        out = run(self.s, self.term, "config firewall policy", "edit 1",
                  "set action accept", "next")
        self.assertIn("Attribute 'srcintf' MUST be set.", out)
        self.assertIn("Command fail. Return code -56", out)
        self.assertEqual(self.s.mode, "fwpol_edit")   # stays in edit

    def test_full_policy(self):
        out = run(self.s, self.term, "config firewall policy", "edit 1",
                  "set name lan-to-wan",
                  "set srcintf port2", "set dstintf port1",
                  "set srcaddr all", "set dstaddr all",
                  "set action accept", "set schedule always",
                  "set service ALL", "set nat enable", "next", "end")
        self.assertNotIn("MUST be set", out)
        out = run(self.s, self.term, "show firewall policy")
        self.assertIn('set name "lan-to-wan"', out)
        self.assertIn('set srcintf "port2"', out)
        self.assertIn("set nat enable", out)

    def test_policy_rejects_unknown_interface(self):
        out = run(self.s, self.term, "config firewall policy", "edit 1",
                  "set srcintf port99")
        self.assertIn("entry not found in datasource", out)

    def test_policy_rejects_unknown_address(self):
        out = run(self.s, self.term, "config firewall policy", "edit 1",
                  "set srcaddr badobj")
        self.assertIn("entry not found in datasource", out)

    def test_cannot_delete_address_in_use(self):
        run(self.s, self.term, "config firewall address", "edit web-srv",
            "set subnet 10.0.0.80 255.255.255.255", "end")
        run(self.s, self.term, "config firewall policy", "edit 1",
            "set srcintf port1", "set dstintf port2",
            "set srcaddr all", "set dstaddr web-srv",
            "set action accept", "set schedule always",
            "set service HTTP", "end")
        out = run(self.s, self.term, "config firewall address",
                  "delete web-srv")
        self.assertIn("currently in use by policy 1", out)

    def test_execute_reboot_confirm(self):
        run(self.s, self.term, "execute reboot", "n")
        self.assertFalse(self.s.done)
        run(self.s, self.term, "execute reboot", "y")
        self.assertTrue(self.s.done)

    def test_performance_status(self):
        out = run(self.s, self.term, "get system performance status")
        self.assertIn("CPU states:", out)
        self.assertIn("Uptime:", out)


class RebootConfirmTest(unittest.TestCase):
    def test_huawei_reboot(self):
        dev, s, term = make_device("huawei_vrp", "HW1")
        run(s, term, "reboot", "N")
        self.assertFalse(s.done)
        run(s, term, "reboot", "Y")
        self.assertTrue(s.done)

    def test_huawei_display_device(self):
        dev, s, term = make_device("huawei_vrp", "HW1")
        out = run(s, term, "display device")
        self.assertIn("MPUA", out)
        self.assertIn("Master", out)

    def test_huawei_display_license(self):
        dev, s, term = make_device("huawei_vrp", "HW1")
        out = run(s, term, "display license")
        self.assertIn("License state", out)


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

    def test_example_topology_loads(self):
        import os
        from netsim.topology import Topology
        path = os.path.join(os.path.dirname(__file__), "..",
                            "examples", "topology.json")
        topo = Topology.from_file(path)
        self.assertEqual(len(topo.devices), 6)
        fw1 = topo.devices["FW1"].state
        self.assertTrue(fw1.can_reach("10.0.25.2"))    # FW1 -> R2 link
        n9k1 = topo.devices["N9K1"].state
        self.assertTrue(n9k1.can_reach("10.0.16.1"))   # N9K1 -> R1 link
        self.assertTrue(n9k1.can_reach("10.0.25.5"))   # multi-hop via R1, R2
        self.assertFalse(n9k1.can_reach("10.99.0.1"))  # no such address
        # Shutting N9K1's uplink cuts it off from everything.
        n9k1.get_interface("Ethernet1/1").admin_up = False
        self.assertFalse(n9k1.can_reach("10.0.16.1"))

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
