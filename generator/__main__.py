import argparse
from pathlib import Path

from generator.generate import DEFAULT_SEED, generate

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m generator")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--sample-dir", type=Path, default=ROOT / "sample")
    parser.add_argument("--oracle", type=Path, default=ROOT / "generator" / "oracle.json")
    args = parser.parse_args()
    generate(args.seed, args.sample_dir, args.oracle)


main()
