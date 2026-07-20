"""Generic CLI engine: command matching with vendor-style semantics.

Every vendor personality registers a flat list of :class:`CommandSpec`
patterns.  The engine implements the behaviours that real network CLIs
share: unique-prefix abbreviation (``sh ip int br``), incomplete-command
detection, ambiguity detection and ``?`` context help.  Error rendering
is delegated to the personality so each vendor keeps its native wording.
"""

from __future__ import annotations

from typing import Callable, Dict, List, Optional, Sequence, Tuple


class CommandSpec:
    """One command pattern.

    Pattern tokens:
      * literal words       -- matched case-insensitively by unique prefix
      * ``<name>``          -- matches exactly one user token, captured
      * ``<name...>``       -- captures the remaining tokens as one string
    """

    def __init__(self, pattern: str, handler: Callable, help_text: str = "",
                 modes: Optional[Sequence[str]] = None):
        self.pattern = pattern
        self.tokens = pattern.split()
        self.handler = handler
        self.help_text = help_text
        self.modes = set(modes) if modes else None
        self.placeholders = sum(1 for t in self.tokens if t.startswith("<"))

    def allowed_in(self, mode: str) -> bool:
        return self.modes is None or mode in self.modes

    def __repr__(self) -> str:  # pragma: no cover
        return f"<CommandSpec {self.pattern!r}>"


def _is_placeholder(tok: str) -> bool:
    return tok.startswith("<") and tok.endswith(">")


def _is_rest(tok: str) -> bool:
    return tok.startswith("<") and tok.endswith("...>")


class MatchOutcome:
    FULL = "full"
    PARTIAL = "partial"   # user line is a prefix of the pattern
    NONE = "none"

    def __init__(self, kind: str, args: Optional[Dict[str, str]] = None,
                 exact: int = 0, progress: int = 0):
        self.kind = kind
        self.args = args or {}
        self.exact = exact          # count of exact (non-abbreviated) literals
        self.progress = progress    # user tokens consumed before failure


def try_match(tokens: Sequence[str], spec: CommandSpec) -> MatchOutcome:
    args: Dict[str, str] = {}
    exact = 0
    ti = 0
    for pi, pt in enumerate(spec.tokens):
        if _is_rest(pt):
            if ti >= len(tokens):
                return MatchOutcome(MatchOutcome.PARTIAL, progress=ti)
            args[pt[1:-4]] = " ".join(tokens[ti:])
            return MatchOutcome(MatchOutcome.FULL, args, exact, len(tokens))
        if ti >= len(tokens):
            return MatchOutcome(MatchOutcome.PARTIAL, progress=ti)
        ut = tokens[ti]
        if _is_placeholder(pt):
            args[pt[1:-1]] = ut
        else:
            if not pt.lower().startswith(ut.lower()):
                return MatchOutcome(MatchOutcome.NONE, progress=ti)
            if ut.lower() == pt.lower():
                exact += 1
        ti += 1
    if ti < len(tokens):
        # Extra tokens beyond the pattern.
        return MatchOutcome(MatchOutcome.NONE, progress=ti)
    return MatchOutcome(MatchOutcome.FULL, args, exact, ti)


class Session:
    """One interactive session against a device."""

    def __init__(self, device, personality, write: Callable[[str], None]):
        self.device = device
        self.personality = personality
        self._write = write
        self.mode = personality.initial_mode()
        self.ctx: Dict[str, object] = {}
        self.done = False
        # When set, the next input line answers an interactive prompt
        # (e.g. "Proceed with reload? [confirm]") instead of being parsed
        # as a command.  The callable receives the raw line.
        self.pending_confirm: Optional[Callable[[str], None]] = None
        personality.on_session_start(self)

    def write(self, text: str = "") -> None:
        self._write(text + "\n")

    def write_block(self, text: str) -> None:
        for line in text.rstrip("\n").split("\n"):
            self.write(line)

    def prompt(self) -> str:
        if self.pending_confirm is not None:
            return ""
        return self.personality.prompt(self)

    def handle_line(self, line: str) -> None:
        if self.pending_confirm is not None:
            callback = self.pending_confirm
            self.pending_confirm = None
            callback(line)
            return
        self.personality.engine.execute(self, line)


class Engine:
    def __init__(self, personality):
        self.personality = personality
        self.specs: List[CommandSpec] = []

    def add(self, pattern: str, handler: Callable, help_text: str = "",
            modes: Optional[Sequence[str]] = None) -> None:
        self.specs.append(CommandSpec(pattern, handler, help_text, modes))

    # -- execution --------------------------------------------------------

    def execute(self, session: Session, line: str,
                mode_override: Optional[str] = None) -> None:
        line = line.strip()
        if not line:
            return
        if line.endswith("?"):
            self._help(session, line, mode_override)
            return
        mode = mode_override or session.mode
        tokens = line.split()
        candidates = [s for s in self.specs if s.allowed_in(mode)]

        fulls: List[Tuple[CommandSpec, MatchOutcome]] = []
        partials: List[CommandSpec] = []
        best_progress = 0
        for spec in candidates:
            m = try_match(tokens, spec)
            if m.kind == MatchOutcome.FULL:
                fulls.append((spec, m))
            elif m.kind == MatchOutcome.PARTIAL:
                partials.append(spec)
                best_progress = max(best_progress, m.progress)
            else:
                best_progress = max(best_progress, m.progress)

        if fulls:
            max_exact = max(m.exact for _, m in fulls)
            winners = [(s, m) for s, m in fulls if m.exact == max_exact]
            if len(winners) > 1:
                # Keyword matches beat placeholder captures (real CLIs
                # resolve "show int status" to the keyword form, not WORD).
                min_ph = min(s.placeholders for s, _ in winners)
                winners = [(s, m) for s, m in winners
                           if s.placeholders == min_ph]
            if len(winners) > 1:
                self.personality.error_ambiguous(session, line, tokens[0])
                return
            spec, m = winners[0]
            spec.handler(session, m.args)
            return
        if partials:
            self.personality.error_incomplete(session, line)
            return
        self.personality.error_invalid(session, line, self._caret_offset(line, best_progress))

    @staticmethod
    def _caret_offset(line: str, token_index: int) -> int:
        """Character offset of the token_index-th token within *line*."""
        tokens = line.split()
        if token_index >= len(tokens):
            return len(line)
        pos = 0
        for i, tok in enumerate(tokens):
            pos = line.index(tok, pos)
            if i == token_index:
                return pos
            pos += len(tok)
        return len(line)

    # -- context help -----------------------------------------------------

    def _help(self, session: Session, line: str, mode_override: Optional[str]) -> None:
        mode = mode_override or session.mode
        body = line[:-1]
        completing_word = bool(body) and not body.endswith(" ")
        tokens = body.split()
        candidates = [s for s in self.specs if s.allowed_in(mode)]

        options: Dict[str, str] = {}
        for spec in candidates:
            nxt = self._next_token(tokens, spec, completing_word)
            if nxt is not None:
                word, help_text = nxt
                options.setdefault(word, help_text)
        self.personality.render_help(session, options, completing_word)

    @staticmethod
    def _next_token(tokens: Sequence[str], spec: CommandSpec,
                    completing_word: bool) -> Optional[Tuple[str, str]]:
        """The continuation this spec offers for the tokens typed so far."""
        prefix_tokens = tokens[:-1] if completing_word else tokens
        ti = 0
        for pi, pt in enumerate(spec.tokens):
            if ti >= len(prefix_tokens):
                # Everything typed so far matched; the next pattern token
                # is the suggestion.
                if completing_word:
                    last = tokens[-1]
                    if _is_placeholder(pt):
                        return None
                    if pt.lower().startswith(last.lower()):
                        return (pt, spec.help_text if pi == len(spec.tokens) - 1 else "")
                    return None
                if _is_rest(pt):
                    return ("LINE", spec.help_text)
                if _is_placeholder(pt):
                    return ("WORD", spec.help_text)
                return (pt, spec.help_text if pi == len(spec.tokens) - 1 else "")
            if _is_rest(pt):
                return None
            ut = prefix_tokens[ti]
            if not _is_placeholder(pt) and not pt.lower().startswith(ut.lower()):
                return None
            ti += 1
        return None
