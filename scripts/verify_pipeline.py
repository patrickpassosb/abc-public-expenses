"""End-to-end verification gate + headless Chromium screenshot renderer (v0.2.0)."""
from __future__ import annotations

import http.server
import json
import shutil
import socketserver
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
FIGURES = ROOT / "docs" / "figures"


def find_chromium() -> str | None:
    for cand in ("chromium", "chromium-browser", "google-chrome", "brave"):
        p = shutil.which(cand)
        if p:
            return p
    return None


def capture_screenshots() -> None:
    FIGURES.mkdir(parents=True, exist_ok=True)
    browser = find_chromium()
    if not browser:
        raise RuntimeError("No Chromium/Brave binary found for screenshot verification")

    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(ROOT), **kwargs)

        def log_message(self, format, *args):
            pass

    httpd = socketserver.TCPServer(("127.0.0.1", 0), QuietHandler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()

    try:
        shots = [
            ("desktop_pt.png", f"http://127.0.0.1:{port}/web/?lang=pt", "1440,2400"),
            ("desktop_pt_full.png", f"http://127.0.0.1:{port}/web/?lang=pt&collapse=1", "1440,5600"),
            ("mobile_pt.png", f"http://127.0.0.1:{port}/web/?lang=pt&collapse=1", "390,2400"),
            ("desktop_en.png", f"http://127.0.0.1:{port}/web/?lang=en", "1440,2400"),
        ]
        for fname, url, win in shots:
            out = FIGURES / fname
            cmd = [
                browser,
                "--headless=new",
                "--no-sandbox",
                "--disable-gpu",
                f"--window-size={win}",
                "--virtual-time-budget=3000",
                f"--screenshot={out}",
                url,
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            if res.returncode != 0 or not out.exists() or out.stat().st_size < 15_000:
                raise RuntimeError(f"Screenshot failed for {fname}: rc={res.returncode} stderr={res.stderr[:300]}")
            print(f"[SCREENSHOT OK] {out.relative_to(ROOT)} ({out.stat().st_size // 1024} KB)")
    finally:
        httpd.shutdown()
        httpd.server_close()


def main() -> int:
    # 1. Non-destructive determinism check: rebuild into temp dir and compare to committed results/
    db_path = ROOT / "data" / "abc_procurement.sqlite"
    committed = json.loads((ROOT / "results" / "summary.json").read_text(encoding="utf-8"))
    if db_path.exists():
        from src.benchmark import run_benchmark
        with tempfile.TemporaryDirectory() as tmp:
            rebuilt = run_benchmark(db_path=db_path, results_dir=Path(tmp), web_dir=None)
        assert committed == rebuilt, "Non-deterministic rebuild! Run `uv run python -m src.benchmark` to refresh results/."
        print("[DETERMINISM OK] Temp-dir rebuild matches committed summary.json bit-identically")

    # 2. Run pytest suite
    r = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT)
    if r.returncode != 0:
        return r.returncode

    # 3. Render & verify desktop/mobile screenshots (including lower city/TCESP/traps tables)
    capture_screenshots()
    print("[VERIFY PIPELINE] ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
