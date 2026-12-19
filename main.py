from __future__ import annotations

import logging
import sys

from app import BambuManagerApp
from config.config_manager import get_logs_dir


def setup_logging() -> None:
    logs_dir = get_logs_dir()
    log_file = logs_dir / "app.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(log_file, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )


def main() -> None:
    setup_logging()
    app = BambuManagerApp()
    app.mainloop()


if __name__ == "__main__":
    main()
