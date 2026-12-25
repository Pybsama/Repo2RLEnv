"""Run one verifier control inside a fresh urfave/cli task container."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

PATCH = Path("/solution/patch.diff")
REPORT = Path("/logs/verifier/reward-details.json")
TASKS = {
    "2237": (
        "f0b939963f443f91bbbed3d9ff14513a0ceeb86d",
        "73e9eef363767cb3cbc196e498948fcc3ce4e0ef74315c25bcba54b99aa9ce90",
        2,
        989,
    ),
    "2256": (
        "42779d5de5399f012b326e6a010f7e86c223823d",
        "747658f68909b6c87d7ee245857f38e59624633581c06d3fcd8a920546d511b7",
        1,
        1000,
    ),
}


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], text=True).strip()


def once(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise ValueError(f"Expected one occurrence of {old!r}")
    return text.replace(old, new)


def bounds(case: str) -> None:
    if case == "unrelated":
        git("apply", "--exclude=args.go", str(PATCH))
        return
    path = Path("args.go")
    before = path.read_text()
    git("apply", "--include=args.go", str(PATCH))
    after = path.read_text()
    split = "if a.Max != -1 && a.Min > a.Max {"
    if case == "max-zero":
        after = after[: after.index(split)] + before[before.index(split) :]
    elif case == "min-above-max":
        after = before[: before.index(split)] + after[after.index(split) :]
    elif case == "reworded":
        after = once(after, "has max 0", "has zero maximum")
        after = once(after, "min[%d] > max[%d]", "minimum %d above maximum %d")
    elif case == "prefixed":
        for field in ("max", "min"):
            original = f'fmt.Errorf("args %s has {field}'
            after = once(after, original, original.replace('"args', '"invalid: args'))
    elif case != "both":
        raise ValueError(case)
    path.write_text(after)


def fish(case: str) -> None:
    path = Path("fish.go")
    before = path.read_text()
    git("apply", str(PATCH))
    after = path.read_text()
    split = "func prepareFishCommands("
    if case == "root":
        after = after[: after.index(split)] + before[before.index(split) :]
    elif case == "subcommands":
        after = before[: before.index(split)] + after[after.index(split) :]
    elif case == "one-level":
        after = once(
            after,
            "if command.ShellComplete != nil {",
            "if command.ShellComplete != nil && parent.parent == nil {",
        )
    elif case == "invoke-alias":
        after = once(
            after,
            "append(path, lineage[i].Name)",
            "append(path, lineage[i].Names()[len(lineage[i].Names())-1])",
        )
    else:
        # Change only the callback rule. Keep existing flag completions intact.
        omit = {
            "no-aliases": "true",
            "no-parent-alias": "i > 0",
            "no-child-alias": "i == 0 && len(ancestors) > 2",
        }[case]
        helper = after[
            after.index("func commandAncestry(") : after.index("func escapeSingleQuotes(")
        ]
        helper = once(helper, "commandAncestry(", "callbackAncestry(")
        helper = once(
            helper,
            "ancestry = append(",
            f"names := ancestors[i].Names()\nif {omit} {{ names = names[:1] }}\nancestry = append(",
        )
        helper = once(helper, 'strings.Join(ancestors[i].Names(), " ")', 'strings.Join(names, " ")')
        after = once(after, "fishFlagHelper(binary, command),", "callbackAncestry(command),")
        after += "\n" + helper
    path.write_text(after)


def run(task: str, case: str, expected: float) -> None:
    ref, digest, failing, passing = TASKS[task]
    if git("rev-parse", "HEAD") != ref or git("status", "--porcelain") or REPORT.exists():
        raise SystemExit("Expected a clean task image at the published base")
    if hashlib.sha256(PATCH.read_bytes()).hexdigest() != digest:
        raise SystemExit("The reference patch has changed. Review the controls first.")
    if case == "full":
        git("apply", str(PATCH))
    elif case != "base":
        (bounds if task == "2237" else fish)(case)

    # The harness can exit successfully even if a test or the verifier failed.
    check = subprocess.run(
        ["bash", "/tests/test.sh"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT
    )
    if check.returncode or not REPORT.is_file():
        raise SystemExit(check.stdout[-1000:].decode(errors="replace"))
    result = json.loads(REPORT.read_text())
    # Both one-sided fixes score 0.5. Check which test earned that credit.
    if expected == 0.5:
        expected_pass = {"max-zero": "TestArgsMaxNotSet", "min-above-max": "TestArgsMinGtMax"}
        log = REPORT.with_name("test_output.log").read_text()
        passed = set(re.findall(r"(?m)^\s*--- PASS: (\S+)", log))
        targets = set(json.loads(Path("/tests/f2p.json").read_text()))
        if passed & targets != {expected_pass[case]}:
            raise SystemExit(f"Unexpected passing tests for {case}: {passed & targets}")

    required = {
        "parse_status": "ok",
        "reward": expected,
        "resolved": expected == 1,
        "f2p_total": failing,
        "f2p_passed": int(expected * failing),
        "p2p_total": passing,
        "p2p_passed": passing,
        "untracked_failed_count": 0,
        "exit_code": int(expected != 1),
    }
    if any(result.get(k) != v for k, v in required.items()):
        raise SystemExit(f"{task} {case} expected {required}, got {result}")
    print(task, case, result["reward"], result["f2p_passed"], result["p2p_passed"])


if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2], float(sys.argv[3]))
