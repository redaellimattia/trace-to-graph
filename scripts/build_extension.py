import io
import shutil
import sys
import zipapp
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXECUTABLE = "trace-to-graph.pyz"
PYTHONS = " ".join(f"python3.{minor}" for minor in range(20, 11, -1))
# `python3` is often the macOS system 3.9, so the shell lines before the zip pick a newer one.
LAUNCHER = f"""#!/bin/sh
for py in {PYTHONS} python3; do
  if "$py" -c 'import sys; sys.exit(sys.version_info < (3, 12))' 2>/dev/null; then
    exec "$py" "$0" "$@"
  fi
done
echo "trace-to-graph: needs Python 3.12 or newer on PATH" >&2
exit 1
"""


def build(target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "extension" / "extension.json", target / "extension.json")
    archive = io.BytesIO()
    zipapp.create_archive(
        ROOT / "src",
        archive,
        main="trace_to_graph.extension:main",
        filter=lambda path: "__pycache__" not in path.parts,
    )
    executable = target / EXECUTABLE
    executable.write_bytes(LAUNCHER.encode() + archive.getvalue())
    executable.chmod(0o755)
    print(
        f"built {target}; install it with: relate extension install trace-to-graph --from {target}"
    )


if __name__ == "__main__":
    build(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist" / "trace-to-graph")
