"""Base class shared by all vendor personalities."""

from __future__ import annotations

from typing import Dict

from ..engine import Engine, Session
from ..state import DeviceState


class Personality:
    """Renders one vendor's CLI on top of a vendor-neutral DeviceState.

    Subclasses define the command set, the prompt, the error wording and
    the output formats.  One personality instance is shared by all
    sessions to a device; per-session data (mode, candidate config, ...)
    lives on the Session object.
    """

    name = "base"
    display_name = "Base"
    default_interfaces = ()

    def __init__(self, device: DeviceState):
        self.device = device
        self.engine = Engine(self)
        if not device.interfaces:
            for ifname in self.default_interfaces:
                device.get_interface(ifname, create=True)
        self.register_commands()

    # -- hooks for subclasses --------------------------------------------

    def register_commands(self) -> None:
        raise NotImplementedError

    def initial_mode(self) -> str:
        raise NotImplementedError

    def prompt(self, session: Session) -> str:
        raise NotImplementedError

    def banner(self) -> str:
        return ""

    def on_session_start(self, session: Session) -> None:
        pass

    # -- error rendering (vendor wording) --------------------------------

    def error_invalid(self, session: Session, line: str, caret: int) -> None:
        session.write("Error: unrecognized command")

    def error_incomplete(self, session: Session, line: str) -> None:
        session.write("Error: incomplete command")

    def error_ambiguous(self, session: Session, line: str, token: str) -> None:
        session.write(f"Error: ambiguous command: \"{token}\"")

    def render_help(self, session: Session, options: Dict[str, str],
                    completing_word: bool) -> None:
        if not options:
            session.write("% No matching commands")
            return
        for word in sorted(options):
            session.write(f"  {word:<24} {options[word]}".rstrip())

    # -- shared helpers ---------------------------------------------------

    def ping_reachable(self, target: str) -> bool:
        return self.device.can_reach(target)
