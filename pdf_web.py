from pathlib import Path
import os
import subprocess

if __name__ == "__main__":
    web = Path(__file__).resolve().parent / "web"
    npm = "npm.cmd" if os.name == "nt" else "npm"
    raise SystemExit(subprocess.call([npm, "run", "dev", "--", "--host", "127.0.0.1", "--port", "8765"], cwd=web))
