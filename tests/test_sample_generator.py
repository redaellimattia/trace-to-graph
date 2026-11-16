from pathlib import Path

from generator.generate import DEFAULT_SEED, generate


def _generate(seed: int, root: Path) -> dict[str, bytes]:
    root.mkdir(parents=True)
    generate(seed, sample_dir=root / "sample", oracle_path=root / "oracle.json")
    return {str(path.relative_to(root)): path.read_bytes() for path in sorted(root.rglob("*.*"))}


def test_the_same_seed_gives_byte_identical_files(tmp_path: Path) -> None:
    first = _generate(7, tmp_path / "first")
    second = _generate(7, tmp_path / "second")

    assert first.keys() == {"sample/traces.jsonl", "sample/scores.json", "oracle.json"}
    assert first == second


def test_a_different_seed_gives_a_different_sample(tmp_path: Path) -> None:
    first = _generate(7, tmp_path / "first")
    other = _generate(8, tmp_path / "other")

    assert first["sample/traces.jsonl"] != other["sample/traces.jsonl"]


def test_the_committed_sample_is_what_the_default_seed_generates(tmp_path: Path) -> None:
    generated = _generate(DEFAULT_SEED, tmp_path / "default")
    repository = Path(__file__).parent.parent

    assert generated["sample/traces.jsonl"] == (repository / "sample/traces.jsonl").read_bytes()
    assert generated["sample/scores.json"] == (repository / "sample/scores.json").read_bytes()
    assert generated["oracle.json"] == (repository / "generator/oracle.json").read_bytes()
