#!/usr/bin/env python3
"""便捷入口：python wechat_summary.py <子命令> ...，等价于 python -m wechat_summary。"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from wechat_summary.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
