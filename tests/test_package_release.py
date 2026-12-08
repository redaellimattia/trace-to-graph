import functools
import http.server
import os
import shutil
import subprocess
import sys
import tarfile
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
SAMPLE = ROOT / "sample" / "traces.jsonl"

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(shutil.which("relate") is None, reason="relate CLI not on PATH"),
]


def _package(out: Path) -> list[Path]:
    script = ROOT / "scripts" / "package_release.py"
    stdout = subprocess.run(
        [sys.executable, str(script), str(out)], capture_output=True, text=True, check=True
    ).stdout
    return [Path(line) for line in stdout.splitlines() if line.endswith(".tar.gz")]


def test_each_release_tarball_holds_only_the_manifest_and_the_executable(tmp_path: Path) -> None:
    tarballs = _package(tmp_path)

    assert len(tarballs) == 4
    for tarball in tarballs:
        with tarfile.open(tarball) as archive:
            members = {member.name: member for member in archive.getmembers()}
        assert sorted(members) == ["extension.json", "trace-to-graph.pyz"]
        assert members["trace-to-graph.pyz"].mode & 0o111


def test_relate_installs_a_release_tarball_and_runs_it(tmp_path: Path) -> None:
    tarball = _package(tmp_path / "release")[0]
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tarball.parent))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    env = {**os.environ, "XDG_CONFIG_HOME": str(tmp_path / "config")}
    url = f"http://127.0.0.1:{server.server_port}/{tarball.name}"
    try:
        subprocess.run(
            ["relate", "extension", "install", "trace-to-graph", "--url", url],
            env=env,
            check=True,
            capture_output=True,
            timeout=60,
        )
    finally:
        server.shutdown()

    summary = subprocess.run(
        ["relate", "run", "trace-to-graph", "--file", str(SAMPLE), "-d", str(tmp_path / "a.rl")],
        env=env,
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    ).stdout

    assert "wrote 100 traces" in summary
