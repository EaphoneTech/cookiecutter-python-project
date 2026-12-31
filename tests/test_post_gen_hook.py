from __future__ import annotations

import helpers

SWITCH_TO_PATH = {
    "install_as_package": "eaphone",
    "include_sphinx": "docs",
    "include_pytest": "tests",
    "use_inproject_venv": "poetry.toml",
    "enable_pre_commit": ".pre-commit-config.yaml",
    "include_git_cliff": "cliff.toml",
    "setup_ci": ".cnb.yml",
}

COMBOS = helpers.combinations_for(helpers.hook_boolean_dependencies())


def _enabled(combo: dict[str, bool]) -> str:
    return ",".join(key for key, value in combo.items() if value) or "<none>"


def test_hook_only_depends_on_deletion_switches() -> None:
    assert set(helpers.hook_boolean_dependencies()) == set(SWITCH_TO_PATH)


def test_hook_deletes_exactly_the_paths_of_disabled_switches_for_all_combinations() -> None:
    failures = []
    for combo in COMBOS:
        context = helpers.build_context(combo)
        expected = {
            path for switch, path in SWITCH_TO_PATH.items() if not combo[switch]
        }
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
        if combo["use_inproject_venv"]:
            expected.add("poetry.toml")
        if combo["enable_pre_commit"]:
            expected.add(".pre-commit-config.yaml")
        if combo["include_git_cliff"]:
            expected.add("cliff.toml")
        if combo["setup_ci"]:
            expected.add(".cnb.yml")

        actual = helpers.final_tree_paths(context)
        if actual != expected:
            failures.append(
                f"[{_enabled(combo)}]\n"
                f"  missing: {sorted(expected - actual)}\n"
                f"  unexpected: {sorted(actual - expected)}"
            )
    assert not failures, "\n".join(failures[:20])
