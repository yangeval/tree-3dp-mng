from __future__ import annotations

import json
import logging
import ssl
import threading
import time
from datetime import datetime
from typing import Any, Optional

from printer.status import PrinterState, PrinterStatus, apply_bambu_report

logger = logging.getLogger(__name__)

try:
    import paho.mqtt.client as mqtt

    HAS_PAHO = True
except ImportError:
    mqtt = None  # type: ignore[assignment]
    HAS_PAHO = False


class BambuMqttClient:
    """One-shot or short-lived local MQTT over TLS status reader for a Bambu Lab A1."""

    DEFAULT_PORT = 8883
    DEFAULT_USERNAME = "bblp"

    def __init__(self, printer_config: dict[str, Any], timeout: float = 5.0) -> None:
        self.printer_id = str(printer_config.get("id", ""))
        self.name = str(printer_config.get("name", self.printer_id))
        self.ip = str(printer_config.get("ip", "")).strip()
        self.serial = str(printer_config.get("serial", "")).strip()
        self.access_code = str(printer_config.get("access_code", "")).strip()
        self.port = int(printer_config.get("port", self.DEFAULT_PORT))
        self.timeout = timeout

    def _create_client(self) -> Any:
        if not HAS_PAHO:
            raise RuntimeError("paho-mqtt 패키지가 설치되어 있지 않습니다.")
        if hasattr(mqtt, "CallbackAPIVersion"):
            client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
        else:
            client = mqtt.Client()

        client.username_pw_set(self.DEFAULT_USERNAME, self.access_code)

        # Bambu Lab LAN broker uses a self-signed certificate.
        context = ssl.create_default_context()
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        client.tls_set_context(context)
        client.tls_insecure_set(True)
        return client

    def fetch_status(self, previous: Optional[PrinterState] = None) -> PrinterState:
        """Connect to the printer, request/wait for a status report, and return PrinterState."""
        state = previous or PrinterState(
            printer_id=self.printer_id,
            name=self.name,
            ip=self.ip,
        )
        state.name = self.name
        state.ip = self.ip

        if not self.ip:
            state.connected = False
            state.status = PrinterStatus.OFFLINE
            state.error_message = "IP 주소가 설정되지 않았습니다."
            return state

        if not self.access_code:
            state.connected = False
            state.status = PrinterStatus.OFFLINE
            state.error_message = "Access Code가 설정되지 않았습니다."
            return state

        if not HAS_PAHO:
            state.connected = False
            state.status = PrinterStatus.OFFLINE
            state.error_message = "paho-mqtt 미설치"
            return state

        done_event = threading.Event()
        connect_error: list[str] = []
        connected_flag: list[bool] = [False]
        received_report: list[bool] = [False]

        sub_topic = f"device/{self.serial}/report" if self.serial else "device/+/report"

        def on_connect(client: Any, userdata: Any, flags: Any, reason_code: Any, properties: Any = None) -> None:
            rc = getattr(reason_code, "value", reason_code)
            if rc == 0:
                connected_flag[0] = True
                logger.debug("[%s] MQTT connected (%s)", self.printer_id, self.ip)
                client.subscribe(sub_topic)
                if self.serial:
                    req_topic = f"device/{self.serial}/request"
                    push_msg = json.dumps({"pushing": {"sequence_id": "0", "command": "pushall"}})
                    client.publish(req_topic, push_msg)
            else:
                connect_error.append(f"MQTT 연결 거부 (코드: {rc})")
                done_event.set()

        def on_message(client: Any, userdata: Any, msg: Any) -> None:
            try:
                topic_parts = msg.topic.split("/")
                if len(topic_parts) >= 3 and topic_parts[0] == "device":
                    state.detected_serial = topic_parts[1]
                payload = json.loads(msg.payload.decode("utf-8", errors="replace"))
            except Exception as exc:
                logger.warning("[%s] MQTT JSON 파싱 실패: %s", self.printer_id, exc)
                return

            if isinstance(payload, dict) and "print" in payload:
                apply_bambu_report(state, payload)
                received_report[0] = True
                if state.status != PrinterStatus.UNKNOWN:
                    done_event.set()

        client = self._create_client()
        client.on_connect = on_connect
        client.on_message = on_message

        try:
            client.connect(self.ip, self.port, keepalive=15)
            client.loop_start()
            done_event.wait(timeout=self.timeout)
        except Exception as exc:
            logger.warning("[%s] 연결 실패 (%s:%s): %s", self.printer_id, self.ip, self.port, exc)
            state.connected = False
            state.status = PrinterStatus.OFFLINE
            state.error_message = f"연결 실패: {exc}"
            return state
        finally:
            try:
                client.loop_stop()
                client.disconnect()
            except Exception:
                pass

        if connect_error:
            state.connected = False
            state.status = PrinterStatus.OFFLINE
            state.error_message = connect_error[0]
            return state

        if not connected_flag[0]:
            state.connected = False
            state.status = PrinterStatus.OFFLINE
            state.error_message = "연결 시간 초과"
            return state

        if not received_report[0]:
            state.connected = True
            state.last_updated = datetime.now()
            if state.status in (PrinterStatus.OFFLINE, PrinterStatus.UNKNOWN):
                state.status = PrinterStatus.UNKNOWN
            state.error_message = "MQTT 연결은 성공했으나 상태 메시지를 수신하지 못했습니다."
            return state

        return state


def fetch_mock_status(printer_config: dict[str, Any], tick: int) -> PrinterState:
    """Generate deterministic mock status data for UI testing without printers."""
    pid = str(printer_config.get("id", ""))
    name = str(printer_config.get("name", pid))
    ip = str(printer_config.get("ip", ""))
    now = datetime.now()

    presets = [
        (True, PrinterStatus.IDLE, None, "", ""),
        (True, PrinterStatus.PRINTING, (35 + tick * 3) % 100, "bracket_v2.gcode.3mf", ""),
        (True, PrinterStatus.IDLE, None, "", ""),
        (False, PrinterStatus.OFFLINE, None, "", "연결 시간 초과 (모의)"),
        (True, PrinterStatus.PAUSED, 68, "housing_top.gcode.3mf", ""),
    ]
    idx = sum(ord(ch) for ch in pid) % len(presets)
    connected, status, progress, job, err = presets[idx]
    return PrinterState(
        printer_id=pid,
        name=name,
        ip=ip,
        connected=connected,
        status=status,
        progress=progress,
        job_name=job,
        error_message=err,
        raw_state=status.value,
        last_updated=now,
    )


def test_printer_connection(printer_config: dict[str, Any], timeout: float = 6.0) -> tuple[bool, str]:
    """Run a single connection test and return (success, message)."""
    start = time.time()
    client = BambuMqttClient(printer_config, timeout=timeout)
    state = client.fetch_status()
    elapsed = time.time() - start

    if state.connected and state.status != PrinterStatus.UNKNOWN:
        serial_info = f", 시리얼: {state.detected_serial}" if state.detected_serial else ""
        return (
            True,
            f"연결 성공 ({elapsed:.1f}초)\n"
            f"상태: {state.status_label} ({state.raw_state})\n"
            f"진행률: {state.progress_text}, 작업: {state.job_text}{serial_info}",
        )
    if state.connected:
        return (
            True,
            f"브로커 연결 성공 ({elapsed:.1f}초)\n"
            f"단, 상태 메시지 미수신: {state.error_message}\n"
            "Serial Number를 입력하면 pushall 요청으로 즉시 수신할 수 있습니다.",
        )
    return (
        False,
        f"연결 실패 ({elapsed:.1f}초)\n사유: {state.error_message}",
    )
