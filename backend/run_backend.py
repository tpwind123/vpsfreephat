"""Điểm vào cho bản đóng gói PyInstaller."""

import multiprocessing
import sys

from aivc.__main__ import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    for stream in (sys.stdout, sys.stderr):
        if stream is not None:
            stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
