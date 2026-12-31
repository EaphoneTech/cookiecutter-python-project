from __future__ import annotations

import ast

import helpers

COPY_ONLY = helpers.copy_only_relpaths()
PARSEABLE_SUFFIXES = (".toml", ".yml", ".yaml", ".json", ".py")


def _enabled(combo: dict[str, object]) -> str:
    return ",".join(f"{key}={value}" for key, value in combo.items()) or "<none>"


def test_every_template_file_has_dependency_combinations() -> None:
    deps = helpers.file_switch_dependencies()
    covered = {relpath for relpath, _ in helpers.file_dependency_combinations()}
    assert covered == set(deps)
    assert set(deps) == helpers.render_paths(helpers.build_context())


def test_rendered_text_is_well_formatted_for_each_file_combination() -> None:
    errors: list[str] = []
    for relpath, combo in helpers.file_dependency_combinations():
        context = helpers.build_context(combo)
        text = helpers.render_single_file(relpath, context)
        label = f"{relpath} [{_enabled(combo)}]"
        for problem in helpers.hygiene_violations(
            text, check_jinja_markers=relpath not in COPY_ONLY
        ):
            errors.append(f"{label}: {problem}")
    assert not errors, "\n".join(errors[:50])


def test_rendered_configs_parse_for_each_file_combination() -> None:
    errors: list[str] = []
    for relpath, combo in helpers.file_dependency_combinations():
        if not relpath.endswith(PARSEABLE_SUFFIXES):
            continue
        context = helpers.build_context(combo)
        text = helpers.render_single_file(relpath, context)
        label = f"{relpath} [{_enabled(combo)}]"
        try:
            if relpath.endswith(".toml"):
                helpers.parse_toml(text)
            elif relpath.endswith(".json"):
                helpers.parse_jsonc(text)
            elif relpath.endswith(".py"):
                ast.parse(text)
            else:
                helpers.parse_yaml(text)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{label}: {type(exc).__name__}: {exc}")
    assert not errors, "\n".join(errors[:50])
