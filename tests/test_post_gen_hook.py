from __future__ import annotations

from typing import Any

import helpers

BASE_SWITCH_TO_PATH = {
    "install_as_package": "eaphone",
    "include_sphinx": "docs",
    "include_pytest": "tests",
    "enable_pre_commit": ".pre-commit-config.yaml",
    "include_git_cliff": "cliff.toml",
}

HOOK_DEPENDENCIES = {
    *BASE_SWITCH_TO_PATH,
    "package_manager",
    "use_inproject_venv",
    "ci_provider",
}

COMBOS = helpers.combinations_for(helpers.hook_switch_dependencies())


def _enabled(combo: dict[str, Any]) -> str:
    return ",".join(f"{key}={value}" for key, value in combo.items()) or "<none>"


def _expected_deletions(combo: dict[str, Any]) -> set[str]:
    deleted = {
        path for switch, path in BASE_SWITCH_TO_PATH.items() if not combo[switch]
    }
    if combo["package_manager"] != "poetry" or not combo["use_inproject_venv"]:
        deleted.add("poetry.toml")
    if combo["ci_provider"] != "cnb":
        deleted.add(".cnb.yml")
    if combo["ci_provider"] != "github":
        deleted.add(".github")
    if combo["package_manager"] == "poetry":
        deleted.add("pyproject.uv.toml")
    else:
        deleted.add("pyproject.poetry.toml")
    return deleted


def test_hook_only_depends_on_deletion_switches() -> None:
    assert set(helpers.hook_switch_dependencies()) == HOOK_DEPENDENCIES


def test_hook_renames_selected_pyproject() -> None:
    for package_manager in ("poetry", "uv"):
        context = helpers.build_context({"package_manager": package_manager})
        assert helpers.hook_renames(context) == {
            f"pyproject.{package_manager}.toml": "pyproject.toml"
        }


def test_hook_deletes_exactly_the_paths_of_disabled_switches_for_all_combinations() -> None:
    failures = []
    for combo in COMBOS:
        context = helpers.build_context(combo)
        expected = _expected_deletions(combo)
        actual = helpers.hook_deletions(context)
        if actual != expected:
            failures.append(
                f"[{_enabled(combo)}] expected {sorted(expected)}, got {sorted(actual)}"
            )
    assert not failures, "\n".join(failures[:20])


def test_final_file_tree_reflects_switches_for_all_combinations() -> None:
    failures = []
    for combo in COMBOS:
        context = helpers.build_context(combo)
        expected = {
            "pyproject.toml",
            ".gitignore",
            "README.md",
            ".vscode/tasks.json",
            "scripts/.gitkeep",
        }
        if combo["install_as_package"]:
            expected.add(f"eaphone/{context['project_package']}/__init__.py")
        if combo["include_sphinx"]:
            expected.update(
                {
                    "docs/source/conf.py",
                    "docs/source/index.rst",
                    "docs/source/_static/css/style.css",
                }
            )
        if combo["include_pytest"]:
            expected.add("tests/.gitkeep")
        if combo["package_manager"] == "poetry" and combo["use_inproject_venv"]:
            expected.add("poetry.toml")
        if combo["enable_pre_commit"]:
            expected.add(".pre-commit-config.yaml")
        if combo["include_git_cliff"]:
            expected.add("cliff.toml")
        if combo["ci_provider"] == "cnb":
            expected.add(".cnb.yml")
        if combo["ci_provider"] == "github":
            expected.add(".github/workflows/ci.yml")

        actual = helpers.final_tree_paths(context)
        if actual != expected:
            failures.append(
                f"[{_enabled(combo)}]\n"
                f"  missing: {sorted(expected - actual)}\n"
                f"  unexpected: {sorted(actual - expected)}"
            )
    assert not failures, "\n".join(failures[:20])
