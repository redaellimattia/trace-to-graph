import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "sample"


def main() -> None:
    subprocess.run([sys.executable, "-m", "generator"], cwd=ROOT, check=True)
    subprocess.run([sys.executable, "-m", "bench"], cwd=ROOT, check=True)
    with tempfile.TemporaryDirectory() as scratch:
        package = Path(scratch) / "trace-to-graph"
        env = {**os.environ, "XDG_CONFIG_HOME": str(Path(scratch) / "config")}
        subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "build_extension.py"), str(package)],
            check=True,
        )
        relate = ["relate"]
        subprocess.run(
            [*relate, "extension", "install", "trace-to-graph", "--from", str(package), "--force"],
            env=env,
            check=True,
        )
        (SAMPLE / "agent.rl").unlink(missing_ok=True)
        subprocess.run(
            [
                *relate,
                "run",
                "trace-to-graph",
                "--file",
                str(SAMPLE / "traces.jsonl"),
                "--scores",
                str(SAMPLE / "scores.json"),
                "-d",
                str(SAMPLE / "agent.rl"),
            ],
            env=env,
            check=True,
        )
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "build_site.py")],
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        check=True,
    )


main()
