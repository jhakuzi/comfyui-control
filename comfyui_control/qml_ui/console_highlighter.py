"""Semantic MDR colour-coding highlighter for plain-text QML Console logs."""
from __future__ import annotations

import re

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat, QTextDocument

from .tokens import ACCENT_BLUE, STATUS_ERROR, STATUS_READY, STATUS_WARNING, TEXT_SECONDARY

# Severity palette using MDR tokens (muted blue for info/commands; neutral default for ordinary/stderr)
SEVERITY_COLORS = {
    "neutral": TEXT_SECONDARY,  # #E5E5EA
    "info": "#6BB6FF",          # muted MDR blue
    "warning": STATUS_WARNING,  # #FF9F0A
    "error": STATUS_ERROR,      # #FF453A
    "success": STATUS_READY,    # #30D158
}

_BLOCK_STATE_NORMAL = 0
_BLOCK_STATE_TRACEBACK = 1

_ERROR_RE = re.compile(
    r"(?:\bTraceback\s*\(most recent call last\)|"
    r"^\s*File\s+\".+\",\s+line\s+\d+|"
    r"\b(?:RuntimeError|ValueError|TypeError|OSError|KeyError|ModuleNotFoundError|ImportError|PermissionError|FileNotFoundError|MemoryError)\b:|"
    r"\b(?:CUDA|HIP)\s+out of memory\b|"
    r"\b(?:FATAL|CRITICAL)\b|"
    r"\[(?:ERROR|FATAL|CRITICAL)\]|"
    r"(?:^|\s)ERROR:|"
    r"\bServer exited\s*\(code\s+(?!0\b)-?\d+\))",
    re.IGNORECASE,
)

_WARNING_RE = re.compile(
    r"(?:\[(?:WARN|WARNING)\]|"
    r"(?:^|\s)(?:WARNING|WARN):|"
    r"\bWarning:|"
    r"\bDeprecated\b|"
    r"\bRetrying\b|"
    r"\bRestart attempt\b|"
    r"\bRecovery\b)",
    re.IGNORECASE,
)

_SUCCESS_RE = re.compile(
    r"(?:\[(?:OK|SUCCESS|READY)\]|"
    r"(?:^|\s)SUCCESS:|"
    r"^Ready\.|"
    r"\bAPI ready\b|"
    r"\bPrompt executed\b|"
    r"\bcompleted cleanly\b|"
    r"\binstalled successfully\b|"
    r"\bServer exited\s*\(code\s+0\))",
    re.IGNORECASE,
)

_INFO_RE = re.compile(
    r"(?:^\s*(?:\$|>)\s+|"
    r"\[(?:ComfyUI Control|Preview|INFO)\]|"
    r"(?:^|\s)INFO:|"
    r"^\s*(?:\[\d{2}:\d{2}:\d{2}\]\s*)?(?:Device:|Starting ComfyUI|Selected ComfyUI folder:|Created and selected launch script:)|"
    r"https?://)",
    re.IGNORECASE,
)


def classify_log_line(
    text: str,
    *,
    in_traceback: bool = False,
    explicit_severity: str = "",
) -> tuple[str, bool]:
    """Return (severity, next_in_traceback) for a single console line.

    Structured severities take precedence; otherwise clear textual markers are
    used without painting arbitrary stderr red.
    """
    sev = explicit_severity.strip().lower()
    if sev in SEVERITY_COLORS:
        next_tb = sev == "error" and "traceback" in text.lower()
        return sev, next_tb

    stripped = text.strip()
    if not stripped:
        return "neutral", False

    if "traceback (most recent call last)" in stripped.lower():
        return "error", True

    if in_traceback:
        # Continue red formatting through indented stack frames and final exception line.
        if stripped.startswith("File ") or text.startswith((" ", "\t")):
            return "error", True
        if _ERROR_RE.search(stripped) or re.match(r"^[A-Za-z_][A-Za-z0-9_.]*(?:Error|Exception)\b:", stripped):
            return "error", False

    if _ERROR_RE.search(stripped):
        return "error", "traceback" in stripped.lower()
    if _WARNING_RE.search(stripped):
        return "warning", False
    if _SUCCESS_RE.search(stripped):
        return "success", False
    if _INFO_RE.search(stripped):
        return "info", False
    return "neutral", False


class ConsoleLogHighlighter(QSyntaxHighlighter):
    """Highlights plain-text console blocks without altering text/selection/Copy."""

    def __init__(self, document: QTextDocument | None = None) -> None:
        super().__init__(document)
        self._explicit_severities: list[str] = []
        self._formats: dict[str, QTextCharFormat] = {}
        for name, hex_color in SEVERITY_COLORS.items():
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(hex_color))
            if name in ("error", "warning", "success"):
                fmt.setFontWeight(QFont.Weight.Medium)
            self._formats[name] = fmt

    def set_explicit_severities(self, severities: list[str]) -> None:
        self._explicit_severities = list(severities)

    def highlightBlock(self, text: str) -> None:
        block_num = self.currentBlock().blockNumber()
        explicit = (
            self._explicit_severities[block_num]
            if 0 <= block_num < len(self._explicit_severities)
            else ""
        )
        prev_tb = self.previousBlockState() == _BLOCK_STATE_TRACEBACK
        severity, next_tb = classify_log_line(
            text,
            in_traceback=prev_tb,
            explicit_severity=explicit,
        )
        self.setCurrentBlockState(_BLOCK_STATE_TRACEBACK if next_tb else _BLOCK_STATE_NORMAL)
        fmt = self._formats.get(severity, self._formats["neutral"])
        if text:
            self.setFormat(0, len(text), fmt)
