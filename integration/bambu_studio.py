from __future__ import annotations

import logging
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)

COMMON_BAMBU_PATHS = [
    r"C:\Program Files\Bambu Studio\bambu-studio.exe",
    r"C:\Program Files (x86)\Bambu Studio\bambu-studio.exe",
]


def find_bambu_studio(configured_path: str = "") -> str | None:
    if configured_path:
        p = Path(configured_path)
        if p.exists():
            return str(p)
    for candidate in COMMON_BAMBU_PATHS:
        if Path(candidate).exists():
            return candidate
    return None


def launch_bambu_studio(configured_path: str = "") -> tuple[bool, str]:
    exe_path = find_bambu_studio(configured_path)
    if not exe_path:
        return (
            False,
            "Bambu Studio 실행 파일을 찾지 못했습니다.\n"
            "설정 화면에서 Bambu Studio 경로를 직접 지정해 주세요.",
        )

    try:
        subprocess.Popen([exe_path])
        logger.info("Bambu Studio 실행: %s", exe_path)
        return True, exe_path
    except Exception as exc:
        logger.exception("Bambu Studio 실행 실패: %s", exc)
        return False, f"Bambu Studio 실행 중 오류가 발생했습니다: {exc}"
