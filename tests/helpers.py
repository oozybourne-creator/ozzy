"""Shared test helpers: drive a session and capture its output."""

from netsim.engine import Session
from netsim.topology import Topology


class Term:
    """Captures everything a session writes."""

    def __init__(self):
        self.buffer = []

    def write(self, text):
        self.buffer.append(text)

    @property
    def text(self):
        return "".join(self.buffer)

    def clear(self):
        self.buffer = []


def make_device(vendor, hostname="dev1", topo=None, model=None, os_version=None):
    topo = topo or Topology()
    dev = topo.add_device(hostname, vendor, model=model, os_version=os_version)
    term = Term()
    session = Session(dev.state, dev.personality, term.write)
    return dev, session, term


def run(session, term, *lines):
    """Feed lines to the session, returning output produced."""
    term.clear()
    for line in lines:
        session.handle_line(line)
    return term.text
