"""Build the GitHub Release tarballs that `relate extension install --github` downloads.

python3 scripts/package_release.py [out-dir]   (default dist/release)
"""

import json
import sys
import tarfile
from pathlib import Path

from build_extension import EXECUTABLE, ROOT, build

PLATFORMS = (
    "aarch64-apple-darwin",
    "x86_64-apple-darwin",
    "aarch64-unknown-linux-gnu",
    "x86_64-unknown-linux-gnu",
)


def package(out: Path) -> list[Path]:
    package_dir = out / "package"
    build(package_dir)
    version = json.loads((package_dir / "extension.json").read_text())["version"]
    tarballs = []
    for platform in PLATFORMS:
        tarball = out / f"trace-to-graph-{version}-{platform}.tar.gz"
        with tarfile.open(tarball, "w:gz", format=tarfile.USTAR_FORMAT) as archive:
            for name in ("extension.json", EXECUTABLE):
                info = archive.gettarinfo(package_dir / name, arcname=name)
                info.uid = info.gid = 0
                info.uname = info.gname = ""
                with open(package_dir / name, "rb") as member:
                    archive.addfile(info, member)
        tarballs.append(tarball)
    return tarballs


if __name__ == "__main__":
    for tarball in package(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist" / "release"):
        print(tarball)
