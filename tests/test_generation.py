from __future__ import annotations

import shutil
import subprocess

import pytest

import helpers
from conftest import GeneratedProject

COPY_ONLY = helpers.copy_only_relpaths()


@pytest.mark.parametrize("profile", list(helpers.PROFILES))
def test_generated_file_tree_matches_expected(
    generated_projects: dict[str, GeneratedProject], profile: str
) -> None:
    project = generated_projects[profile]
    expected = helpers.final_tree_paths(project.context)
    actual = {
        path.relative_to(project.path).as_posix()
        for path in project.path.rglob("*")
        if path.is_file()
    }
    assert actual == expected


@pytest.mark.parametrize("profile", list(helpers.PROFILES))
def test_generated_files_are_clean_and_parseable(
    generated_projects: dict[str, GeneratedProject], profile: str
) -> None:
    project = generated_projects[profile]
    errors = []
    for path in sorted(project.path.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(project.path).as_posix()
        raw = path.read_bytes()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            errors.append(f"{rel}: not UTF-8 text")
            continue

        if rel in COPY_ONLY:
            if "\r\n" in text and (
                text.count("\r") != text.count("\r\n")
                or text.count("\n") != text.count("\r\n")
            ):
                errors.append(f"{rel}: mixed line endings")
            normalized = text.replace("\r\n", "\n")
        else:
            if "\r" in text:
                errors.append(f"{rel}: rendered file contains CR (expected LF)")
            normalized = text

        for problem in helpers.hygiene_violations(
            normalized, check_jinja_markers=rel not in COPY_ONLY
        ):
            errors.append(f"{rel}: {problem}")

        try:
            if rel.endswith(".toml"):
                helpers.parse_toml(normalized)
            elif rel.endswith((".yml", ".yaml")):
                helpers.parse_yaml(normalized)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{rel}: {type(exc).__name__}: {exc}")

    assert not errors, "\n".join(errors)


@pytest.mark.skipif(shutil.which("poetry") is None, reason="poetry is not installed")
@pytest.mark.parametrize(
    "profile",
    [
        name
        for name, overrides in helpers.PROFILES.items()
        if helpers.build_context(overrides)["package_manager"] == "poetry"
    ],
)
def test_poetry_check_passes(
    generated_projects: dict[str, GeneratedProject], profile: str
) -> None:
    project = generated_projects[profile]
    result = subprocess.run(
        ["poetry", "check", "--no-interaction"],
        cwd=project.path,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
