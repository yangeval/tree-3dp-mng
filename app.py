from __future__ import annotations

import logging
import os
import threading
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox, ttk
from typing import Any

from config.config_manager import get_logs_dir, load_settings, save_settings
from integration.bambu_studio import launch_bambu_studio
from printer.client import test_printer_connection
from printer.monitor import PrinterMonitor
from printer.status import PrinterState, PrinterStatus

logger = logging.getLogger(__name__)


class SettingsDialog(tk.Toplevel):
    """Settings dialog for editing up to 5 printers and app options."""

    def __init__(self, parent: tk.Tk, settings: dict[str, Any], on_save: Any) -> None:
        super().__init__(parent)
        self.title("프린터 및 프로그램 설정")
        self.geometry("760x480")
        self.transient(parent)
        self.grab_set()

        self._on_save = on_save
        self._printer_vars: list[dict[str, tk.StringVar]] = []

        self._refresh_var = tk.StringVar(value=str(settings.get("refresh_interval", 10)))
        self._bambu_path_var = tk.StringVar(value=str(settings.get("bambu_studio_path", "")))
        self._mock_mode_var = tk.BooleanVar(value=bool(settings.get("mock_mode", False)))

        self._build_ui(settings.get("printers", []))

    def _build_ui(self, printers: list[dict[str, Any]]) -> None:
        container = ttk.Frame(self, padding=12)
        container.pack(fill=tk.BOTH, expand=True)

        ttk.Label(
            container,
            text="프린터 목록 (IP, Access Code는 필수 / Serial Number는 선택)",
            font=("맑은 고딕", 10, "bold"),
        ).pack(anchor=tk.W, pady=(0, 6))

        table_frame = ttk.Frame(container)
        table_frame.pack(fill=tk.BOTH, expand=True)

        headers = [("ID", 70), ("이름", 120), ("IP 주소", 120), ("Serial (선택)", 150), ("Access Code", 120)]
        for col, (text, width) in enumerate(headers):
            lbl = ttk.Label(table_frame, text=text, font=("맑은 고딕", 9, "bold"))
            lbl.grid(row=0, column=col, padx=4, pady=4, sticky=tk.W)
            table_frame.columnconfigure(col, minsize=width)

        padded = list(printers)
        while len(padded) < 5:
            idx = len(padded) + 1
            padded.append(
                {
                    "id": f"A1-0{idx}",
                    "name": f"Bambu A1 #{idx}",
                    "ip": "",
                    "serial": "",
                    "access_code": "",
                }
            )

        for row_idx, cfg in enumerate(padded[:5], start=1):
            id_var = tk.StringVar(value=str(cfg.get("id", f"A1-0{row_idx}")))
            name_var = tk.StringVar(value=str(cfg.get("name", f"Bambu A1 #{row_idx}")))
            ip_var = tk.StringVar(value=str(cfg.get("ip", "")))
            serial_var = tk.StringVar(value=str(cfg.get("serial", "")))
            code_var = tk.StringVar(value=str(cfg.get("access_code", "")))

            ttk.Entry(table_frame, textvariable=id_var, width=10).grid(row=row_idx, column=0, padx=3, pady=3, sticky=tk.EW)
            ttk.Entry(table_frame, textvariable=name_var, width=16).grid(row=row_idx, column=1, padx=3, pady=3, sticky=tk.EW)
            ttk.Entry(table_frame, textvariable=ip_var, width=16).grid(row=row_idx, column=2, padx=3, pady=3, sticky=tk.EW)
            ttk.Entry(table_frame, textvariable=serial_var, width=20).grid(row=row_idx, column=3, padx=3, pady=3, sticky=tk.EW)
            ttk.Entry(table_frame, textvariable=code_var, width=14).grid(row=row_idx, column=4, padx=3, pady=3, sticky=tk.EW)

            test_btn = ttk.Button(
                table_frame,
                text="연결 테스트",
                width=11,
                command=lambda i=row_idx - 1: self._test_connection(i),
            )
            test_btn.grid(row=row_idx, column=5, padx=4, pady=3)

            self._printer_vars.append(
                {
                    "id": id_var,
                    "name": name_var,
                    "ip": ip_var,
                    "serial": serial_var,
                    "access_code": code_var,
                }
            )

        options_frame = ttk.LabelFrame(container, text="일반 설정", padding=10)
        options_frame.pack(fill=tk.X, pady=(12, 8))

        ttk.Label(options_frame, text="자동 갱신 주기(초):").grid(row=0, column=0, sticky=tk.W, padx=4, pady=4)
        ttk.Entry(options_frame, textvariable=self._refresh_var, width=8).grid(row=0, column=1, sticky=tk.W, padx=4, pady=4)

        ttk.Checkbutton(
            options_frame,
            text="모의 모드 사용 (프린터 없이 UI 테스트)",
            variable=self._mock_mode_var,
        ).grid(row=0, column=2, sticky=tk.W, padx=16, pady=4)

        ttk.Label(options_frame, text="Bambu Studio 경로:").grid(row=1, column=0, sticky=tk.W, padx=4, pady=4)
        ttk.Entry(options_frame, textvariable=self._bambu_path_var, width=56).grid(
            row=1, column=1, columnspan=2, sticky=tk.EW, padx=4, pady=4
        )
        ttk.Button(options_frame, text="찾아보기", command=self._browse_bambu).grid(row=1, column=3, padx=4, pady=4)
        options_frame.columnconfigure(2, weight=1)

        btn_frame = ttk.Frame(container)
        btn_frame.pack(fill=tk.X, pady=(8, 0))
        ttk.Button(btn_frame, text="취소", command=self.destroy).pack(side=tk.RIGHT, padx=(6, 0))
        ttk.Button(btn_frame, text="저장", command=self._save).pack(side=tk.RIGHT)

    def _browse_bambu(self) -> None:
        path = filedialog.askopenfilename(
            title="Bambu Studio 실행 파일 선택",
            filetypes=[("실행 파일", "*.exe"), ("모든 파일", "*.*")],
        )
        if path:
            self._bambu_path_var.set(path)

    def _collect_printer(self, index: int) -> dict[str, str]:
        pvars = self._printer_vars[index]
        return {
            "id": pvars["id"].get().strip() or f"A1-0{index + 1}",
            "name": pvars["name"].get().strip() or f"Bambu A1 #{index + 1}",
            "ip": pvars["ip"].get().strip(),
            "serial": pvars["serial"].get().strip(),
            "access_code": pvars["access_code"].get().strip(),
        }

    def _test_connection(self, index: int) -> None:
        cfg = self._collect_printer(index)
        if not cfg["ip"] or not cfg["access_code"]:
            messagebox.showwarning("입력 확인", "IP 주소와 Access Code를 먼저 입력해 주세요.", parent=self)
            return

        def worker() -> None:
            ok, msg = test_printer_connection(cfg, timeout=6.0)
            self.after(0, lambda: self._show_test_result(cfg["id"], ok, msg))

        threading.Thread(target=worker, daemon=True).start()

    def _show_test_result(self, printer_id: str, ok: bool, msg: str) -> None:
        if not self.winfo_exists():
            return
        title = f"[{printer_id}] 연결 테스트 결과"
        if ok:
            messagebox.showinfo(title, msg, parent=self)
        else:
            messagebox.showerror(title, msg, parent=self)

    def _save(self) -> None:
        try:
            interval = int(self._refresh_var.get().strip())
            if interval < 3:
                interval = 3
        except ValueError:
            messagebox.showwarning("입력 확인", "자동 갱신 주기는 3 이상의 정수로 입력해 주세요.", parent=self)
            return

        new_settings = {
            "printers": [self._collect_printer(i) for i in range(len(self._printer_vars))],
            "refresh_interval": interval,
            "bambu_studio_path": self._bambu_path_var.get().strip(),
            "mock_mode": bool(self._mock_mode_var.get()),
        }
        save_settings(new_settings)
        self._on_save(new_settings)
        self.destroy()


class BambuManagerApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Bambu Printer Manager (Prototype)")
        self.geometry("820x420")
        self.minsize(720, 360)

        self.settings: dict[str, Any] = load_settings()
        self.monitor = PrinterMonitor(max_workers=5)
        self.monitor.sync_config(self.settings.get("printers", []))

        self._after_id: str | None = None
        self._selected_id: str | None = None

        self._status_bar_var = tk.StringVar(value="준비")
        self._selected_var = tk.StringVar(value="선택 프린터: 없음")
        self._mode_var = tk.StringVar(value="")

        self._build_ui()
        self._update_mode_label()
        self._render_states(self.monitor.get_states())
        self.refresh_now()
        self._schedule_auto_refresh()

    def _build_ui(self) -> None:
        top = ttk.Frame(self, padding=(12, 10, 12, 6))
        top.pack(fill=tk.X)

        ttk.Label(top, text="Bambu Lab A1 공용 프린터 현황", font=("맑은 고딕", 12, "bold")).pack(side=tk.LEFT)
        ttk.Label(top, textvariable=self._mode_var, foreground="#666666").pack(side=tk.LEFT, padx=(10, 0))

        ttk.Button(top, text="로그 폴더", command=self._open_logs_dir).pack(side=tk.RIGHT, padx=(6, 0))
        ttk.Button(top, text="설정", command=self._open_settings).pack(side=tk.RIGHT, padx=(6, 0))
        self.refresh_btn = ttk.Button(top, text="새로고침", command=self.refresh_now)
        self.refresh_btn.pack(side=tk.RIGHT)

        table_frame = ttk.Frame(self, padding=(12, 4, 12, 4))
        table_frame.pack(fill=tk.BOTH, expand=True)

        columns = ("id", "name", "ip", "connected", "status", "progress", "job", "updated")
        self.tree = ttk.Treeview(table_frame, columns=columns, show="headings", selectmode="browse")

        headings = [
            ("id", "ID", 70, tk.CENTER),
            ("name", "프린터", 110, tk.W),
            ("ip", "IP", 115, tk.CENTER),
            ("connected", "연결", 75, tk.CENTER),
            ("status", "상태", 85, tk.CENTER),
            ("progress", "진행률", 65, tk.CENTER),
            ("job", "작업명", 170, tk.W),
            ("updated", "갱신 시각", 85, tk.CENTER),
        ]
        for col, text, width, anchor in headings:
            self.tree.heading(col, text=text)
            self.tree.column(col, width=width, anchor=anchor)

        self.tree.tag_configure("IDLE", foreground="#1b7e3c")
        self.tree.tag_configure("PRINTING", foreground="#1a5fb4")
        self.tree.tag_configure("BUSY", foreground="#1a5fb4")
        self.tree.tag_configure("PAUSED", foreground="#b56500")
        self.tree.tag_configure("FAILED", foreground="#c01c28")
        self.tree.tag_configure("OFFLINE", foreground="#777777")
        self.tree.tag_configure("UNKNOWN", foreground="#555555")
        self.tree.tag_configure("FINISHED", foreground="#1b7e3c")

        scrollbar = ttk.Scrollbar(table_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        detail = ttk.Frame(self, padding=(12, 4, 12, 4))
        detail.pack(fill=tk.X)
        ttk.Label(detail, textvariable=self._selected_var, font=("맑은 고딕", 10, "bold")).pack(side=tk.LEFT)
        ttk.Button(detail, text="Bambu Studio 실행", command=self._on_launch_bambu).pack(side=tk.RIGHT, padx=(6, 0))
        ttk.Button(detail, text="선택 상태 재확인", command=self._recheck_selected).pack(side=tk.RIGHT)

        status_bar = ttk.Frame(self, padding=(12, 4, 12, 8))
        status_bar.pack(fill=tk.X)
        ttk.Label(status_bar, textvariable=self._status_bar_var, foreground="#444444").pack(side=tk.LEFT)

    def _update_mode_label(self) -> None:
        if self.settings.get("mock_mode"):
            self._mode_var.set("[모의 모드]")
        else:
            self._mode_var.set("[실장비 MQTT 모드]")

    def _on_select(self, _event: Any = None) -> None:
        sel = self.tree.selection()
        if not sel:
            self._selected_id = None
            self._selected_var.set("선택 프린터: 없음")
            return
        pid = sel[0]
        self._selected_id = pid
        state = self.monitor.get_state(pid)
        if state:
            err = f" | {state.error_message}" if state.error_message else ""
            self._selected_var.set(f"선택 프린터: {state.printer_id} ({state.status_label}){err}")
        else:
            self._selected_var.set(f"선택 프린터: {pid}")

    def _render_states(self, states: list[PrinterState]) -> None:
        prev_selected = self._selected_id
        for item in self.tree.get_children():
            self.tree.delete(item)

        for st in states:
            conn_text = "연결" if st.connected else "끊김"
            self.tree.insert(
                "",
                tk.END,
                iid=st.printer_id,
                values=(
                    st.printer_id,
                    st.name,
                    st.ip or "-",
                    conn_text,
                    st.status_label,
                    st.progress_text,
                    st.job_text,
                    st.last_updated_text,
                ),
                tags=(st.status.value,),
            )

        if prev_selected and self.tree.exists(prev_selected):
            self.tree.selection_set(prev_selected)
            self._on_select()

    def refresh_now(self) -> None:
        printers = self.settings.get("printers", [])
        mock_mode = bool(self.settings.get("mock_mode", False))
        started = self.monitor.refresh_all_async(
            printers=printers,
            mock_mode=mock_mode,
            on_complete=lambda results: self.after(0, lambda: self._on_refresh_done(results)),
        )
        if started:
            self.refresh_btn.config(state=tk.DISABLED)
            self._status_bar_var.set("프린터 상태 조회 중...")

    def _on_refresh_done(self, results: list[PrinterState]) -> None:
        self.refresh_btn.config(state=tk.NORMAL)
        self._render_states(results)
        now = datetime.now().strftime("%H:%M:%S")
        self._status_bar_var.set(f"마지막 전체 갱신: {now} (자동 갱신 주기: {self.settings.get('refresh_interval', 10)}초)")

    def _schedule_auto_refresh(self) -> None:
        if self._after_id is not None:
            self.after_cancel(self._after_id)
        interval_sec = max(3, int(self.settings.get("refresh_interval", 10)))
        self._after_id = self.after(interval_sec * 1000, self._auto_refresh_tick)

    def _auto_refresh_tick(self) -> None:
        self.refresh_now()
        self._schedule_auto_refresh()

    def _find_printer_cfg(self, printer_id: str) -> dict[str, Any] | None:
        for cfg in self.settings.get("printers", []):
            if str(cfg.get("id", "")) == printer_id:
                return cfg
        return None

    def _recheck_selected(self) -> None:
        if not self._selected_id:
            messagebox.showinfo("안내", "먼저 목록에서 프린터를 선택해 주세요.", parent=self)
            return
        cfg = self._find_printer_cfg(self._selected_id)
        if not cfg:
            return
        self._status_bar_var.set(f"[{self._selected_id}] 상태 재확인 중...")
        mock_mode = bool(self.settings.get("mock_mode", False))

        def worker() -> None:
            state = self.monitor.refresh_one(cfg, mock_mode=mock_mode)
            self.after(0, lambda: self._on_recheck_done(state))

        threading.Thread(target=worker, daemon=True).start()

    def _on_recheck_done(self, state: PrinterState) -> None:
        self._render_states(self.monitor.get_states())
        self._status_bar_var.set(f"[{state.printer_id}] 재확인 완료: {state.status_label} ({state.last_updated_text})")

    def _on_launch_bambu(self) -> None:
        if not self._selected_id:
            messagebox.showinfo("안내", "출력할 프린터를 먼저 선택해 주세요.", parent=self)
            return

        cfg = self._find_printer_cfg(self._selected_id)
        if not cfg:
            return

        mock_mode = bool(self.settings.get("mock_mode", False))
        self._status_bar_var.set(f"[{self._selected_id}] 출력 전 상태 확인 중...")

        def worker() -> None:
            state = self.monitor.refresh_one(cfg, mock_mode=mock_mode)
            self.after(0, lambda: self._confirm_and_launch(state))

        threading.Thread(target=worker, daemon=True).start()

    def _confirm_and_launch(self, state: PrinterState) -> None:
        self._render_states(self.monitor.get_states())

        if state.status != PrinterStatus.IDLE:
            proceed = messagebox.askyesno(
                "상태 확인 경고",
                f"선택한 프린터 [{state.printer_id}]의 현재 상태가 '대기'가 아닙니다.\n"
                f"현재 상태: {state.status_label}\n"
                f"진행률: {state.progress_text}\n"
                f"사유: {state.error_message or '-'}\n\n"
                "그래도 Bambu Studio를 실행할까요?",
                parent=self,
            )
            if not proceed:
                self._status_bar_var.set(f"[{state.printer_id}] Bambu Studio 실행 취소됨")
                return

        ok, info = launch_bambu_studio(str(self.settings.get("bambu_studio_path", "")))
        if ok:
            self._status_bar_var.set(f"Bambu Studio 실행됨 ({state.printer_id} 선택)")
            messagebox.showinfo(
                "Bambu Studio 실행",
                f"Bambu Studio를 실행했습니다.\n"
                f"선택 프린터: {state.name} ({state.ip})\n"
                "Bambu Studio에서 해당 프린터를 선택하여 출력을 진행하세요.",
                parent=self,
            )
        else:
            self._status_bar_var.set("Bambu Studio 실행 실패")
            messagebox.showerror("실행 실패", info, parent=self)

    def _open_settings(self) -> None:
        SettingsDialog(self, self.settings, on_save=self._on_settings_saved)

    def _on_settings_saved(self, new_settings: dict[str, Any]) -> None:
        self.settings = new_settings
        self.monitor.sync_config(self.settings.get("printers", []))
        self._update_mode_label()
        self.refresh_now()
        self._schedule_auto_refresh()

    def _open_logs_dir(self) -> None:
        logs_dir = get_logs_dir()
        try:
            os.startfile(str(logs_dir))
        except Exception as exc:
            messagebox.showerror("오류", f"로그 폴더를 열지 못했습니다: {exc}", parent=self)
