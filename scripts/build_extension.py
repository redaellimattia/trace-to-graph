import shutil
import sys
import zipapp
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXECUTABLE = "trace-to-graph.pyz"


def build(target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "extension" / "extension.json", target / "extension.json")
    zipapp.create_archive(
        ROOT / "src",
        target / EXECUTABLE,
        interpreter="/usr/bin/env python3",
        main="trace_to_graph.extension:main",
        filter=lambda path: "__pycache__" not in path.parts,
    )


if __name__ == "__main__":
    build(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist" / "trace-to-graph")
