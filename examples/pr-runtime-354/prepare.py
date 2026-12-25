"""Stage the #354 prompt edits in a new directory without changing the source dataset."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import tempfile
import tomllib
from pathlib import Path

# These two files differ from the corresponding checksums in the published manifest.
# The Dockerfile is pinned by the task's inline_recipe_sha256. Both tasks share this verifier.
VERIFIER = "sha256:8728bab8b1092bcedf9a8fe61c46d2f3348ee4f4958912713b2d35f248daa291"
SOURCE_TOML = {
    "2237": "3ac0b082a606e5d0dae8d402c3cd95213858e7c88dcaf8589db616d3552b04d6",
    "2256": "50ccdf70d7a41bdb21608801fce0ce3bd52960ef4299a1e885cfdf40a3e6e39d",
}
ARTIFACTS = (
    "environment/Dockerfile",
    "tests/f2p.json",
    "tests/p2p.json",
    "tests/test.sh",
    "tests/verifier.py",
    "solution/patch.diff",
)


def content_hash(instruction: bytes, patch: bytes) -> str:
    # Single-step convention in repo2rlenv.emitter.harbor._content_hash.
    return "sha256:" + hashlib.sha256(instruction + b"\0" + patch).hexdigest()


def replace_field(text: str, key: str, old: str, new: str) -> str:
    field = f"{key} = {json.dumps(old)}"
    if text.count(field) != 1:
        raise ValueError(f"Expected one {key} field")
    return text.replace(field, f"{key} = {json.dumps(new, ensure_ascii=False)}")


def stage(source: Path, output: Path, number: str, checksums: dict[str, str]) -> dict[str, object]:
    name = f"urfave__cli-{number}"
    task = source / "tasks" / name
    config = (task / "task.toml").read_bytes()
    if hashlib.sha256(config).hexdigest() != SOURCE_TOML[number]:
        raise ValueError(f"{name} metadata changed. Review the new revision first.")
    original = tomllib.loads(config.decode())
    if original["task"]["name"] != f"default/{name}":
        raise ValueError(f"Wrong task in {name}")
    prompt = (task / "instruction.md").read_bytes()
    patch = (task / "solution/patch.diff").read_bytes()
    old_hash = original["metadata"]["repo2env"]["content_hash"]
    if content_hash(prompt, patch) != old_hash:
        raise ValueError(f"{name} instruction or reference patch changed")

    draft = Path(__file__).with_name(f"{number}.md").read_text(encoding="utf-8")
    heading, _, body = draft.strip().partition("\n\n")
    if not heading.startswith("# ") or not heading[2:].strip() or not body:
        raise ValueError(f"{name} needs a title and description")
    title = heading.removeprefix("# ")
    _, footer = prompt.split(b"\n## Task\n")
    updated = (
        f"# Issue\n\n**Title:** {title}\n\n## Description\n\n{body}\n\n## Task\n".encode() + footer
    )
    new_hash = content_hash(updated, patch)
    metadata = replace_field(config.decode(), "description", original["task"]["description"], title)
    metadata = replace_field(metadata, "content_hash", old_hash, new_hash)
    original["task"]["description"] = title
    original["metadata"]["repo2env"]["content_hash"] = new_hash
    if tomllib.loads(metadata) != original:
        raise ValueError(f"Unexpected metadata changes for {name}")

    dest = output / name
    dest.mkdir()
    (dest / "instruction.md").write_bytes(updated)
    (dest / "task.toml").write_bytes(metadata.encode())
    expected = dict(checksums)
    recipe = original["metadata"]["repo2env"]["reproducibility"]
    expected["environment/Dockerfile"] = recipe["inline_recipe_sha256"]
    expected["tests/verifier.py"] = VERIFIER
    actual = {}
    for filename in (*ARTIFACTS, "environment/docker-compose.yaml", "solution/solve.sh"):
        target = dest / filename
        target.parent.mkdir(exist_ok=True)
        shutil.copy(task / filename, target)
        if filename in ARTIFACTS:
            actual[filename] = "sha256:" + hashlib.sha256(target.read_bytes()).hexdigest()
            if actual[filename] != expected[filename]:
                raise ValueError(f"Unexpected artifact for {name}/{filename}")
    return {
        "task_id": name,
        "content_hash": new_hash,
        "checksums": actual,
        "differs_from_manifest": [key for key in actual if checksums[key] != actual[key]],
    }


def prepare(source: Path, output: Path) -> None:
    if output.exists() or output.is_symlink() or output.resolve().is_relative_to(source.resolve()):
        raise ValueError("Choose a new output directory outside the source checkout")
    manifest = json.loads((source / "manifest.json").read_bytes())
    hashes = {row["task_id"]: row["checksums"] for row in manifest["tasks"]}
    if len(hashes) != len(manifest["tasks"]):
        raise ValueError("Duplicate task ID in manifest")
    # Finish both tasks before exposing the pair. Leave the published manifest untouched.
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        candidate = Path(tmp) / "candidate"
        staged = candidate / "tasks"
        staged.mkdir(parents=True)
        rows = [
            stage(source, staged, number, hashes[f"urfave__cli-{number}"]) for number in SOURCE_TOML
        ]
        (candidate / "checksums.json").write_text(
            json.dumps(rows, indent=2) + "\n", encoding="utf-8"
        )
        candidate.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "dataset", type=Path, help="Original checkout with manifest.json and tasks/"
    )
    parser.add_argument("destination", type=Path, help="New directory for the two candidate tasks")
    args = parser.parse_args()
    prepare(args.dataset, args.destination)
