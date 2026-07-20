"""Base class shared by all vendor personalities."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple

from ..engine import Engine, Session
from ..state import DeviceState


@dataclass(frozen=True)
class HardwareProfile:
    """One hardware model a personality can emulate."""

    key: str                        # canonical selector, e.g. "c9300"
    model: str                      # marketing model string for show output
    interfaces: Tuple[str, ...]     # factory-default interface set
    versions: Tuple[str, ...]       # selectable OS versions; first is default
    aliases: Tuple[str, ...] = ()   # alternative selectors
    extra: Dict[str, str] = field(default_factory=dict)  # rendering hints


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


class Personality:
    """Renders one vendor's CLI on top of a vendor-neutral DeviceState.

    Subclasses define the command set, the prompt, the error wording and
    the output formats.  One personality instance is shared by all
    sessions to a device; per-session data (mode, candidate config, ...)
    lives on the Session object.

    Hardware models are described by :class:`HardwareProfile` entries in
    ``profiles``; the ``model`` / ``os_version`` constructor arguments
    select among them.
    """

    name = "base"
    display_name = "Base"
    profiles: Dict[str, HardwareProfile] = {}
    default_profile = ""

    def __init__(self, device: DeviceState, model: Optional[str] = None,
                 os_version: Optional[str] = None):
        self.profile = self._resolve_profile(model)
        self.model = self.profile.model
        self.version = self._resolve_version(os_version)
        self.default_interfaces = self.profile.interfaces
        self.device = device
        self.engine = Engine(self)
        if not device.interfaces:
            for ifname in self.default_interfaces:
                device.get_interface(ifname, create=True)
        self.register_commands()

    @classmethod
    def _resolve_profile(cls, model: Optional[str]) -> HardwareProfile:
        if not model:
            return cls.profiles[cls.default_profile]
        wanted = _norm(model)
        for prof in cls.profiles.values():
            if wanted in {_norm(k) for k in (prof.key,) + prof.aliases}:
                return prof
        available = ", ".join(sorted(cls.profiles))
        raise ValueError(
            f"unknown model {model!r} for {cls.display_name} "
            f"(available: {available})")

    def _resolve_version(self, os_version: Optional[str]) -> str:
        versions = self.profile.versions
        if not os_version:
            return versions[0]
        if os_version in versions:
            return os_version
        partial = [v for v in versions if os_version in v]
        if len(partial) == 1:
            return partial[0]
        available = ", ".join(versions)
        raise ValueError(
            f"unknown OS version {os_version!r} for {self.model} "
            f"(available: {available})")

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
