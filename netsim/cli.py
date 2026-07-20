"""Command-line entry points for netsim."""

from __future__ import annotations

import argparse
import sys

from . import __version__
from .engine import Session
from .server import run_server
from .topology import Topology
from .vendors import VENDORS, resolve_vendor


def console(vendor: str, hostname: str, model=None, os_version=None) -> None:
    """Run one device interactively on stdin/stdout."""
    topo = Topology()
    dev = topo.add_device(hostname, vendor, model=model, os_version=os_version)
    session = Session(dev.state, dev.personality, sys.stdout.write)
    banner = dev.personality.banner()
    if banner:
        print(banner)
    print(f"[netsim] {dev.personality.display_name} console "
          f"({dev.personality.model}, {dev.personality.version}). "
          "Type commands, '?' for help, Ctrl-D to quit.")
    while not session.done:
        try:
            line = input(session.prompt())
        except EOFError:
            print()
            break
        except KeyboardInterrupt:
            print()
            continue
        session.handle_line(line)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="netsim",
        description="Multi-vendor network device CLI simulator")
    parser.add_argument("--version", action="version", version=f"netsim {__version__}")
    sub = parser.add_subparsers(dest="command")

    p_console = sub.add_parser("console", help="interactive single-device console on stdin")
    p_console.add_argument("--vendor", default="cisco_ios",
                           help="vendor personality (default: cisco_ios)")
    p_console.add_argument("--hostname", default=None,
                           help="device hostname (default: vendor-typical name)")
    p_console.add_argument("--model", default=None,
                           help="hardware model profile (see list-models)")
    p_console.add_argument("--os-version", default=None,
                           help="OS version to emulate (see list-models)")

    p_serve = sub.add_parser("serve", help="serve one or more devices over TCP (telnet)")
    p_serve.add_argument("--topology", help="topology JSON file")
    p_serve.add_argument("--vendor", help="serve a single ad-hoc device of this vendor")
    p_serve.add_argument("--hostname", default=None, help="hostname for --vendor mode")
    p_serve.add_argument("--model", default=None,
                         help="hardware model profile for --vendor mode")
    p_serve.add_argument("--os-version", default=None,
                         help="OS version for --vendor mode")
    p_serve.add_argument("--port", type=int, default=2001,
                         help="TCP port for --vendor mode (default: 2001)")
    p_serve.add_argument("--host", default="127.0.0.1",
                         help="bind address (default: 127.0.0.1)")

    sub.add_parser("list-vendors", help="list available vendor personalities")
    p_models = sub.add_parser("list-models",
                              help="list hardware models and OS versions per vendor")
    p_models.add_argument("vendor", nargs="?", default=None,
                          help="restrict output to one vendor")

    args = parser.parse_args(argv)

    if args.command == "list-vendors":
        for name, cls in sorted(VENDORS.items()):
            print(f"{name:<16} {cls.display_name}")
        return 0

    if args.command == "list-models":
        vendors = ([resolve_vendor(args.vendor)] if args.vendor
                   else [VENDORS[k] for k in sorted(VENDORS)])
        for cls in vendors:
            print(f"{cls.name} ({cls.display_name})")
            for key in sorted(cls.profiles):
                prof = cls.profiles[key]
                default = " (default)" if key == cls.default_profile else ""
                print(f"  {key:<16} {prof.model:<18}{default}")
                print(f"    OS versions: {', '.join(prof.versions)}"
                      f"  [default: {prof.versions[0]}]")
                if prof.aliases:
                    print(f"    aliases: {', '.join(prof.aliases)}")
        return 0

    try:
        if args.command == "console":
            cls = resolve_vendor(args.vendor)
            hostname = args.hostname or _default_hostname(cls.name)
            console(cls.name, hostname, model=args.model,
                    os_version=args.os_version)
            return 0

        if args.command == "serve":
            if args.topology:
                topo = Topology.from_file(args.topology)
            elif args.vendor:
                cls = resolve_vendor(args.vendor)
                topo = Topology()
                topo.add_device(args.hostname or _default_hostname(cls.name),
                                cls.name, port=args.port, model=args.model,
                                os_version=args.os_version)
            else:
                parser.error("serve requires --topology FILE or --vendor NAME")
            print("Starting netsim device servers:")
            run_server(topo, host=args.host)
            return 0
    except (ValueError, KeyError) as exc:
        print(f"netsim: error: {exc}", file=sys.stderr)
        return 2

    parser.print_help()
    return 1


def _default_hostname(vendor: str) -> str:
    return {
        "cisco_ios": "Router",
        "cisco_nxos": "switch",
        "juniper_junos": "juniper",
        "arista_eos": "switch",
        "huawei_vrp": "Huawei",
        "fortios": "FortiGate-VM64",
    }.get(vendor, "device")


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
