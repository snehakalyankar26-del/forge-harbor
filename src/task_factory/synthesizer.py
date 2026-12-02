"""Task synthesizer supporting live multi-provider LLM synthesis with self-repair and deterministic blueprints."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from typing import Any

from task_factory.blueprints.click_tasks import build_click_blueprints
from task_factory.models import RepoCartography, SynthesisMode, TaskSpec, VariationAxis


def _detect_llm_provider(preferred: str | None = None) -> tuple[str, str] | None:
    if preferred:
        key_map = {
            "gemini": "GEMINI_API_KEY",
            "openai": "OPENAI_API_KEY",
            "anthropic": "ANTHROPIC_API_KEY",
        }
        env_var = key_map.get(preferred.lower())
        if env_var and os.environ.get(env_var):
            return preferred.lower(), os.environ[env_var]
        return None

    for provider, env_var in (
        ("gemini", "GEMINI_API_KEY"),
        ("openai", "OPENAI_API_KEY"),
        ("anthropic", "ANTHROPIC_API_KEY"),
    ):
        if os.environ.get(env_var):
            return provider, os.environ[env_var]
    return None


def _call_llm_json(
    provider: str,
    api_key: str,
    prompt: str,
    model: str | None = None,
) -> dict[str, Any]:
    """Call Gemini, OpenAI, or Anthropic REST API over stdlib urllib and return parsed JSON."""
    if provider == "gemini":
        m = model or "gemini-2.5-flash"
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{m}"
            f":generateContent?key={api_key}"
        )
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json"},
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=120) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        text = body["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(text)

    if provider == "openai":
        m = model or "gpt-4.1"
        req = urllib.request.Request(
            "https://api.openai.com/v1/chat/completions",
            data=json.dumps(
                {
                    "model": m,
                    "response_format": {"type": "json_object"},
                    "messages": [{"role": "user", "content": prompt}],
                }
            ).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=120) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        return json.loads(body["choices"][0]["message"]["content"])

    if provider == "anthropic":
        m = model or "claude-sonnet-4-20250514"
        req = urllib.request.Request(
            "https://api.anthropic.com/v1/messages",
            data=json.dumps(
                {
                    "model": m,
                    "max_tokens": 8192,
                    "messages": [{"role": "user", "content": prompt}],
                }
            ).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=120) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        text = body["content"][0]["text"]
        return json.loads(text)

    raise ValueError(f"Unsupported LLM provider: {provider}")


def _verify_patch_and_tests_in_sandbox(
    base_repo_dir: Path,
    patch_text: str,
    test_filename: str,
    test_code: str,
    python_executable: str | None = None,
) -> tuple[bool, str]:
    """Verify patch applies cleanly and feature tests fail before / pass after."""
    py = python_executable or sys.executable
    with tempfile.TemporaryDirectory(prefix="forge_synth_") as tmp:
        work = Path(tmp) / "repo"
        subprocess.run(
            ["git", "clone", "--local", "--no-hardlinks", str(base_repo_dir), str(work)],
            check=True,
            capture_output=True,
            text=True,
        )
        test_path = work / "tests" / test_filename
        test_path.write_text(test_code, encoding="utf-8")

        env = os.environ.copy()
        env["PYTHONPATH"] = str(work / "src")

        nop_proc = subprocess.run(
            [py, "-m", "pytest", str(test_path), "-q", "-o", "addopts="],
            cwd=str(work),
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        if nop_proc.returncode == 0:
            return False, "Feature tests unexpectedly passed before applying patch (nop)."

        patch_file = Path(tmp) / "candidate.patch"
        patch_file.write_text(patch_text, encoding="utf-8")
        apply_proc = subprocess.run(
            ["git", "apply", str(patch_file)],
            cwd=str(work),
            capture_output=True,
            text=True,
        )
        if apply_proc.returncode != 0:
            return False, f"git apply failed: {apply_proc.stderr}"

        oracle_proc = subprocess.run(
            [py, "-m", "pytest", str(test_path), "-q", "-o", "addopts="],
            cwd=str(work),
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        if oracle_proc.returncode != 0:
            return False, f"Feature tests failed after patch:\n{oracle_proc.stdout}\n{oracle_proc.stderr}"
        return True, "ok"


def _synthesize_single_llm_task(
    cartography: RepoCartography,
    base_repo_dir: Path,
    axis: VariationAxis,
    index: int,
    provider: str,
    api_key: str,
    model: str | None,
    max_repairs: int,
    python_executable: str | None,
) -> TaskSpec:
    """Prompt LLM for a new feature task on ``axis`` and run self-repair loop."""
    modules_summary = "\n".join(
        f"- {m.file_path} ({m.loc} LOC): classes={m.classes}, funcs={m.functions[:8]}"
        for m in cartography.modules
        if not m.module_name.startswith("_")
    )
    error_feedback = ""
    for attempt in range(max_repairs + 1):
        prompt = (
            f"You are generating a Harbor v0.25.x feature-development benchmark task "
            f"for {cartography.repo_url} at commit {cartography.base_commit}.\n"
            f"Target variation axis: {axis.value}\n"
            f"Repository modules:\n{modules_summary}\n"
            f"{error_feedback}\n"
            "Return strict JSON with keys: slug, title, target_subsystem, target_files, "
            "new_public_symbols, description, instruction_md, feature_patch (unified git diff), "
            "feature_test_filename, feature_test_code, fail_to_pass_tests (list of pytest nodeids)."
        )
        data = _call_llm_json(provider, api_key, prompt, model=model)
        ok, err = _verify_patch_and_tests_in_sandbox(
            base_repo_dir,
            data["feature_patch"],
            data["feature_test_filename"],
            data["feature_test_code"],
            python_executable=python_executable,
        )
        if ok:
            slug = data["slug"]
            return TaskSpec(
                task_id=f"click-{index:03d}-{slug}",
                slug=slug,
                title=data["title"],
                variation_axis=axis,
                difficulty="medium",
                target_subsystem=data["target_subsystem"],
                target_files=data["target_files"],
                new_public_symbols=data["new_public_symbols"],
                description=data["description"],
                instruction_md=data["instruction_md"],
                feature_patch=data["feature_patch"],
                feature_test_filename=data["feature_test_filename"],
                feature_test_code=data["feature_test_code"],
                fail_to_pass_tests=data["fail_to_pass_tests"],
                pass_to_pass_tests=cartography.baseline_tests,
                synthesis_source=f"llm:{provider}",
                repair_attempts=attempt,
            )
        error_feedback = f"\nPrevious attempt failed verification with:\n{err}\nFix the patch/tests."

    raise RuntimeError(f"LLM synthesis failed after {max_repairs + 1} attempts for {axis.value}")


def synthesize_tasks(
    cartography: RepoCartography,
    base_repo_dir: Path,
    count: int = 5,
    mode: SynthesisMode = SynthesisMode.AUTO,
    llm_provider: str | None = None,
    llm_model: str | None = None,
    max_repairs: int = 3,
    python_executable: str | None = None,
) -> list[TaskSpec]:
    """Generate ``count`` orthogonal feature tasks via LLM (with self-repair) or deterministic blueprints."""
    blueprints = build_click_blueprints(
        base_repo_dir=base_repo_dir,
        pass_to_pass_tests=cartography.baseline_tests,
    )

    if mode == SynthesisMode.BLUEPRINT:
        return blueprints[:count]

    detected = _detect_llm_provider(llm_provider)
    if mode == SynthesisMode.LLM and detected is None:
        raise RuntimeError(
            "LLM mode requested, but no provider API key was found in environment "
            "(set GEMINI_API_KEY, OPENAI_API_KEY, or ANTHROPIC_API_KEY)."
        )

    if detected is None:
        return blueprints[:count]

    provider, api_key = detected
    tasks: list[TaskSpec] = []
    for idx, bp in enumerate(blueprints[:count], start=1):
        try:
            task = _synthesize_single_llm_task(
                cartography=cartography,
                base_repo_dir=base_repo_dir,
                axis=bp.variation_axis,
                index=idx,
                provider=provider,
                api_key=api_key,
                model=llm_model,
                max_repairs=max_repairs,
                python_executable=python_executable,
            )
            tasks.append(task)
        except Exception:
            if mode == SynthesisMode.LLM:
                raise
            tasks.append(bp)
    return tasks
