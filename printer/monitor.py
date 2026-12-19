from __future__ import annotations

import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable

from printer.client import BambuMqttClient, fetch_mock_status
from printer.status import PrinterState, PrinterStatus

logger = logging.getLogger(__name__)


class PrinterMonitor:
    """Fetches status for all configured printers concurrently without blocking the UI thread."""

    def __init__(self, max_workers: int = 5) -> None:
        self.max_workers = max_workers
        self._lock = threading.Lock()
        self._states: dict[str, PrinterState] = {}
        self._is_refreshing = False
        self._mock_tick = 0

    def get_states(self) -> list[PrinterState]:
        with self._lock:
            return list(self._states.values())

    def get_state(self, printer_id: str) -> PrinterState | None:
        with self._lock:
            return self._states.get(printer_id)

    def sync_config(self, printers: list[dict[str, Any]]) -> None:
        with self._lock:
            new_states: dict[str, PrinterState] = {}
            for cfg in printers:
                pid = str(cfg.get("id", ""))
                existing = self._states.get(pid)
                if existing is not None:
                    existing.name = str(cfg.get("name", pid))
                    existing.ip = str(cfg.get("ip", ""))
                    new_states[pid] = existing
                else:
                    new_states[pid] = PrinterState(
                        printer_id=pid,
                        name=str(cfg.get("name", pid)),
                        ip=str(cfg.get("ip", "")),
                        status=PrinterStatus.UNKNOWN,
                    )
            self._states = new_states

    def refresh_all_async(
        self,
        printers: list[dict[str, Any]],
        mock_mode: bool,
        on_complete: Callable[[list[PrinterState]], None],
    ) -> bool:
        """Start a background refresh for all printers. Returns False if already running."""
        with self._lock:
            if self._is_refreshing:
                return False
            self._is_refreshing = True
            self._mock_tick += 1
            tick = self._mock_tick

        def worker() -> None:
            results: list[PrinterState] = []
            try:
                if mock_mode:
                    results = [fetch_mock_status(cfg, tick) for cfg in printers]
                else:
                    with ThreadPoolExecutor(max_workers=max(1, min(self.max_workers, len(printers) or 1))) as pool:
                        futures = []
                        for cfg in printers:
                            pid = str(cfg.get("id", ""))
                            prev = self.get_state(pid)
                            futures.append(pool.submit(self._fetch_one, cfg, prev))
                        results = [fut.result() for fut in futures]

                with self._lock:
                    self._states = {st.printer_id: st for st in results}
            except Exception as exc:
                logger.exception("전체 상태 갱신 중 오류: %s", exc)
            finally:
                with self._lock:
                    self._is_refreshing = False
                on_complete(results)

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        return True

    def refresh_one(self, printer_cfg: dict[str, Any], mock_mode: bool) -> PrinterState:
        """Synchronously refresh a single printer (e.g. pre-print check)."""
        pid = str(printer_cfg.get("id", ""))
        if mock_mode:
            with self._lock:
                self._mock_tick += 1
                tick = self._mock_tick
            state = fetch_mock_status(printer_cfg, tick)
        else:
            prev = self.get_state(pid)
            state = self._fetch_one(printer_cfg, prev)

        with self._lock:
            self._states[pid] = state
        return state

    @staticmethod
    def _fetch_one(cfg: dict[str, Any], prev: PrinterState | None) -> PrinterState:
        client = BambuMqttClient(cfg, timeout=5.0)
        return client.fetch_status(previous=prev)
