"""Deterministic verifier grader for Harbor v0.25.x feature tasks."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def _bare_name(nodeid_or_name: str) -> str:
    return nodeid_or_name.split("::")[-1].split("[")[0].strip()


def main() -> int:
    tests_dir = Path(sys.argv[1])
    junit_path = Path(sys.argv[2])
    out_dir = Path(sys.argv[3])
    out_dir.mkdir(parents=True, exist_ok=True)

    f2p_list: list[str] = json.loads((tests_dir / "fail_to_pass.json").read_text(encoding="utf-8"))
    p2p_list: list[str] = json.loads((tests_dir / "pass_to_pass.json").read_text(encoding="utf-8"))

    f2p_names = {_bare_name(x) for x in f2p_list}
    p2p_names = {_bare_name(x) for x in p2p_list}

    tree = ET.parse(junit_path)
    root = tree.getroot()

    f2p_passed: set[str] = set()
    f2p_failed: set[str] = set()
    p2p_passed = 0
    p2p_failed: list[str] = []

    for tc in root.iter("testcase"):
        name = tc.attrib.get("name", "")
        classname = tc.attrib.get("classname", "")
        bare = _bare_name(name)
        has_failure = tc.find("failure") is not None or tc.find("error") is not None
        is_skipped = tc.find("skipped") is not None

        is_feature_test = "test_feature_" in classname or bare in f2p_names
        if is_feature_test:
            if has_failure or is_skipped:
                f2p_failed.add(bare)
            else:
                f2p_passed.add(bare)
        else:
            if has_failure:
                p2p_failed.append(f"{classname}::{name}")
            elif not is_skipped:
                p2p_passed += 1

    f2p_total = len(f2p_names) if f2p_names else len(f2p_passed | f2p_failed)
    passed_count = len(f2p_passed & f2p_names) if f2p_names else len(f2p_passed)

    if p2p_failed:
        reward = 0.0
    elif f2p_total == 0:
        reward = 0.0
    elif passed_count >= f2p_total and not f2p_failed:
        reward = 1.0
    else:
        reward = round(passed_count / f2p_total, 6)

    (out_dir / "reward.txt").write_text(f"{reward}\n", encoding="utf-8")
    (out_dir / "details.json").write_text(
        json.dumps(
            {
                "reward": reward,
                "f2p_passed": passed_count,
                "f2p_total": f2p_total,
                "f2p_failed": sorted(f2p_failed),
                "p2p_passed": p2p_passed,
                "p2p_expected_count": len(p2p_names),
                "p2p_failed": p2p_failed,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
