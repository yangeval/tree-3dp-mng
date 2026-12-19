from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional


class PrinterStatus(Enum):
    UNKNOWN = "UNKNOWN"
    OFFLINE = "OFFLINE"
    IDLE = "IDLE"
    PRINTING = "PRINTING"
    PAUSED = "PAUSED"
    FINISHED = "FINISHED"
    FAILED = "FAILED"
    BUSY = "BUSY"


STATUS_LABELS: dict[PrinterStatus, str] = {
    PrinterStatus.UNKNOWN: "확인 중",
    PrinterStatus.OFFLINE: "연결 끊김",
    PrinterStatus.IDLE: "대기",
    PrinterStatus.PRINTING: "출력 중",
    PrinterStatus.PAUSED: "일시정지",
    PrinterStatus.FINISHED: "출력 완료",
    PrinterStatus.FAILED: "오류/실패",
    PrinterStatus.BUSY: "작업 중",
}


def map_gcode_state(raw_state: Optional[str]) -> PrinterStatus:
    """Map Bambu Lab gcode_state string to normalized PrinterStatus."""
    if not raw_state:
        return PrinterStatus.UNKNOWN
    state = raw_state.strip().upper()
    if state == "IDLE":
        return PrinterStatus.IDLE
    if state == "RUNNING":
        return PrinterStatus.PRINTING
    if state == "PREPARE":
        return PrinterStatus.BUSY
    if state == "PAUSE":
        return PrinterStatus.PAUSED
    if state == "FINISH":
        return PrinterStatus.FINISHED
    if state == "FAILED":
        return PrinterStatus.FAILED
    return PrinterStatus.BUSY


@dataclass
class PrinterState:
    printer_id: str
    name: str
    ip: str
    connected: bool = False
    status: PrinterStatus = PrinterStatus.UNKNOWN
    progress: Optional[int] = None
    job_name: str = ""
    remaining_minutes: Optional[int] = None
    error_message: str = ""
    raw_state: str = ""
    detected_serial: str = ""
    last_updated: Optional[datetime] = None
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def status_label(self) -> str:
        return STATUS_LABELS.get(self.status, self.status.value)

    @property
    def progress_text(self) -> str:
        if self.progress is None:
            return "-"
        return f"{self.progress}%"

    @property
    def job_text(self) -> str:
        return self.job_name if self.job_name else "-"

    @property
    def last_updated_text(self) -> str:
        if self.last_updated is None:
            return "-"
        return self.last_updated.strftime("%H:%M:%S")

    def is_stale(self, max_age_seconds: int = 30) -> bool:
        if self.last_updated is None:
            return True
        age = (datetime.now() - self.last_updated).total_seconds()
        return age > max_age_seconds


def apply_bambu_report(state: PrinterState, payload: dict[str, Any]) -> PrinterState:
    """Update PrinterState in place from a decoded Bambu MQTT report JSON dict."""
    print_info = payload.get("print")
    if not isinstance(print_info, dict):
        return state

    if "gcode_state" in print_info and print_info["gcode_state"] is not None:
        raw = str(print_info["gcode_state"])
        state.raw_state = raw
        state.status = map_gcode_state(raw)

    if "mc_percent" in print_info and print_info["mc_percent"] is not None:
        try:
            state.progress = max(0, min(100, int(print_info["mc_percent"])))
        except (TypeError, ValueError):
            pass

    if "mc_remaining_time" in print_info and print_info["mc_remaining_time"] is not None:
        try:
            state.remaining_minutes = max(0, int(print_info["mc_remaining_time"]))
        except (TypeError, ValueError):
            pass

    job_name = print_info.get("subtask_name") or print_info.get("gcode_file")
    if job_name:
        state.job_name = str(job_name)

    if state.status == PrinterStatus.IDLE and state.progress is None:
        state.job_name = ""

    print_error = print_info.get("print_error")
    if print_error not in (None, 0, "0", ""):
        state.error_message = f"프린터 오류 코드: {print_error}"
    elif state.status != PrinterStatus.FAILED:
        state.error_message = ""

    state.connected = True
    state.last_updated = datetime.now()
    return state
