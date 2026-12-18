"""Thin QObject ViewModel wrapping existing ComfyUI launch-flag discovery and validation."""
from __future__ import annotations

from pathlib import Path
import shlex

from PySide6.QtCore import Property, QObject, Signal, Slot

from ..flags import available_flags, validate_groups


class LaunchFlagsViewModel(QObject):
    """Shared ViewModel backing LaunchFlagsPane.qml in Settings and LaunchScriptDialog."""

    changed = Signal()

    def __init__(self, directory: str | Path = "", arguments: str = "", parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._directory = directory
        self._flags = []
        self._local = False
        self._reserve_available = False
        self._checked: dict[str, bool] = {}
        self._script_flags: set[str] = set()
        self._script_reserve = False
        self._script_arguments: list[str] = []
        self._reserve_checked = False
        self._reserve_gb = 1.0
        self._reserve_tooltip = ""
        self._script_extra_text = ""
        self._extra_arguments = ""
        self._search_query = ""
        self._script_mode = False
        self._note_text = ""
        self.load(directory, arguments)

    def load(self, directory: str | Path, arguments: str = "", *, script_mode: bool = False) -> None:
        dir_path = directory if isinstance(directory, Path) else (Path(directory) if str(directory).strip() else Path("/nonexistent-comfyui-dir"))
        self._directory = dir_path
        self._script_mode = bool(script_mode)
        self._flags, self._local, self._reserve_available = available_flags(dir_path)
        self._checked = {flag.name: False for flag in self._flags}
        self._script_flags = set()
        self._script_reserve = False
        self._script_arguments = []
        self._reserve_checked = False
        self._reserve_gb = 1.0
        self._reserve_tooltip = ""
        self._script_extra_text = ""

        try:
            tokens = shlex.split(arguments or "")
        except ValueError:
            self._extra_arguments = arguments or ""
            self.changed.emit()
            return

        extras: list[str] = []
        index = 0
        recognized = False
        while index < len(tokens):
            token = tokens[index]
            if token in self._checked:
                self._checked[token] = True
                recognized = True
            elif self._reserve_available and (token == "--reserve-vram" or token.startswith("--reserve-vram=")):
                value = token.partition("=")[2] if "=" in token else tokens[index + 1] if index + 1 < len(tokens) else ""
                try:
                    number = float(value)
                    if not 0 <= number <= 1024:
                        raise ValueError()
                except ValueError:
                    extras.append(token)
                else:
                    self._reserve_checked = True
                    self._reserve_gb = number
                    recognized = True
                    if "=" not in token:
                        index += 1
            else:
                extras.append(token)
            index += 1

        self._extra_arguments = shlex.join(extras) if recognized else (arguments or "")
        self.changed.emit()

    def show_script_arguments(self, arguments: list[str]) -> None:
        self._script_arguments = list(arguments)
        self._script_mode = True
        extras: list[str] = []
        index = 0
        while index < len(arguments):
            token = arguments[index]
            if token in self._checked:
                self._script_flags.add(token)
                self._checked[token] = True
            elif self._reserve_available and (token == "--reserve-vram" or token.startswith("--reserve-vram=")):
                value = token.partition("=")[2] if "=" in token else arguments[index + 1] if index + 1 < len(arguments) else ""
                try:
                    number = float(value)
                    if not 0 <= number <= 1024:
                        raise ValueError()
                except ValueError:
                    extras.append(token)
                else:
                    if not self._reserve_checked:
                        self._script_reserve = True
                        self._reserve_checked = True
                        self._reserve_gb = number
                    self._reserve_tooltip = f"The selected script sets --reserve-vram {value}."
                    if "=" not in token:
                        index += 1
            else:
                extras.append(token)
            index += 1
        self._script_extra_text = shlex.join(extras)
        self.changed.emit()

    def set_note_text(self, note: str) -> None:
        if note != self._note_text:
            self._note_text = note
            self.changed.emit()

    def argument_string(self, validate: bool = True) -> str:
        selected = [
            flag.name
            for flag in self._flags
            if self._checked.get(flag.name, False) and flag.name not in self._script_flags
        ]
        if self._reserve_checked and not self._script_reserve:
            selected.extend(["--reserve-vram", format(self._reserve_gb, "g")])
        extra = self._extra_arguments.strip()
        if validate:
            validate_groups(self._script_arguments + selected + shlex.split(extra), self._flags)
        return " ".join(part for part in (shlex.join(selected), extra) if part)

    # Properties & Slots for QML
    @Property(str, notify=changed)
    def flagsSourceLabel(self) -> str:
        return "Flags from your ComfyUI installation" if self._local else "Common flags (local CLI definitions unavailable)"

    @Property(str, notify=changed)
    def flagSearchQuery(self) -> str:
        return self._search_query

    @Slot(str)
    def setFlagSearchQuery(self, query: str) -> None:
        if query != self._search_query:
            self._search_query = query
            self.changed.emit()

    @Property("QVariantList", notify=changed)
    def visibleFlags(self) -> list[dict]:
        q = self._search_query.casefold()
        result = []
        for flag in self._flags:
            if q and q not in (flag.name + " " + flag.help).casefold():
                continue
            locked = flag.name in self._script_flags
            help_text = "Set in the selected script. Use Edit script file to change it." if locked else flag.help
            result.append(
                {
                    "name": flag.name,
                    "help": help_text,
                    "group": flag.group or "",
                    "checked": bool(self._checked.get(flag.name, False)),
                    "locked": locked,
                }
            )
        return result

    @Slot(str, bool)
    def toggleFlag(self, name: str, checked: bool) -> None:
        if name not in self._checked or name in self._script_flags:
            return
        flag = next((f for f in self._flags if f.name == name), None)
        if flag is None:
            return
        checked = bool(checked)
        if checked and flag.group:
            for other in self._flags:
                if other.group == flag.group and other.name != flag.name:
                    if other.name in self._script_flags:
                        self._checked[name] = False
                        self.changed.emit()
                        return
                    self._checked[other.name] = False
        self._checked[name] = checked
        self.changed.emit()

    @Property(bool, notify=changed)
    def reserveAvailable(self) -> bool:
        return self._reserve_available

    @Property(bool, notify=changed)
    def reserveLocked(self) -> bool:
        return self._script_reserve

    @Property(bool, notify=changed)
    def reserveChecked(self) -> bool:
        return self._reserve_checked

    @Slot(bool)
    def setReserveChecked(self, checked: bool) -> None:
        checked = bool(checked)
        if not self._script_reserve and checked != self._reserve_checked:
            self._reserve_checked = checked
            self.changed.emit()

    @Property(float, notify=changed)
    def reserveGb(self) -> float:
        return float(self._reserve_gb)

    @Slot(float)
    def setReserveGb(self, value: float) -> None:
        clamped = max(0.0, min(1024.0, float(value)))
        if not self._script_reserve and clamped != self._reserve_gb:
            self._reserve_gb = clamped
            self.changed.emit()

    @Property(str, notify=changed)
    def reserveTooltip(self) -> str:
        return self._reserve_tooltip

    @Property(str, notify=changed)
    def scriptExtraText(self) -> str:
        return self._script_extra_text

    @Property(str, notify=changed)
    def extraArguments(self) -> str:
        return self._extra_arguments

    @Slot(str)
    def setExtraArguments(self, text: str) -> None:
        if text != self._extra_arguments:
            self._extra_arguments = text
            self.changed.emit()

    @Property(bool, notify=changed)
    def scriptMode(self) -> bool:
        return self._script_mode

    @Property(str, notify=changed)
    def flagsNoteText(self) -> str:
        return self._note_text
