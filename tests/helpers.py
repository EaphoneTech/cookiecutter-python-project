"""Shared helpers for testing the cookiecutter template."""

from __future__ import annotations

import itertools
import json
import re
from dataclasses import dataclass
from fnmatch import fnmatch
from functools import lru_cache
from pathlib import Path
from typing import Any

from jinja2 import Environment, StrictUndefined, nodes
from jinja2.visitor import NodeVisitor

REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_ROOT = REPO_ROOT / "{{cookiecutter.project_name}}"
HOOK_PATH = REPO_ROOT / "hooks" / "post_gen_project.py"
CONFIG_PATH = REPO_ROOT / "cookiecutter.json"


@lru_cache(maxsize=1)
def load_raw_config() -> dict[str, Any]:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def make_env() -> Environment:
    return Environment(undefined=StrictUndefined, keep_trailing_newline=True)


def boolean_keys() -> list[str]:
    cfg = load_raw_config()
    return [
        key
        for key, value in cfg.items()
        if not key.startswith("_") and isinstance(value, bool)
    ]


def choice_keys() -> list[str]:
    cfg = load_raw_config()
    return [
        key
        for key, value in cfg.items()
        if not key.startswith("_") and isinstance(value, list)
    ]


def switch_keys() -> list[str]:
    cfg = load_raw_config()
    return [
        key
        for key, value in cfg.items()
        if not key.startswith("_") and isinstance(value, (bool, list))
    ]


def values_for(key: str) -> tuple[Any, ...]:
    raw = load_raw_config()[key]
    if isinstance(raw, bool):
        return (False, True)
    if isinstance(raw, list):
        return tuple(raw)
    raise KeyError(f"{key} is not a boolean or choice switch")


def combinations_for(
    keys: list[str] | tuple[str, ...],
) -> tuple[dict[str, Any], ...]:
    return tuple(
        dict(zip(keys, values))
        for values in itertools.product(*(values_for(key) for key in keys))
    )


def build_context(overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build a cookiecutter-like context from defaults plus overrides."""
    cfg = load_raw_config()
    env = make_env()
    overrides = overrides or {}
    ctx: dict[str, Any] = {}
    for key, raw in cfg.items():
        if key.startswith("_"):
            continue
        if key in overrides:
            ctx[key] = overrides[key]
        elif isinstance(raw, str) and "{{" in raw:
            ctx[key] = env.from_string(raw).render(cookiecutter=ctx)
        elif isinstance(raw, list):
            ctx[key] = raw[0]
        else:
            ctx[key] = raw
    return ctx


class _CookiecutterUseVisitor(NodeVisitor):
    """Collect keys accessed as ``cookiecutter.<key>`` or ``cookiecutter['<key>']``."""

    def __init__(self) -> None:
        self.keys: set[str] = set()

    def visit_Getattr(self, node: nodes.Getattr) -> None:
        if isinstance(node.node, nodes.Name) and node.node.name == "cookiecutter":
            self.keys.add(node.attr)
        self.generic_visit(node)

    def visit_Getitem(self, node: nodes.Getitem) -> None:
        if (
            isinstance(node.node, nodes.Name)
            and node.node.name == "cookiecutter"
            and isinstance(node.arg, nodes.Const)
            and isinstance(node.arg.value, str)
        ):
            self.keys.add(node.arg.value)
        self.generic_visit(node)


def _referenced_cookiecutter_keys(env: Environment, source: str) -> set[str]:
    visitor = _CookiecutterUseVisitor()
    visitor.visit(env.parse(source))
    return visitor.keys


@dataclass(frozen=True)
class TemplateFile:
    relpath_template: str
    source: str
    copy_only: bool


@lru_cache(maxsize=1)
def template_files() -> tuple[TemplateFile, ...]:
    cfg = load_raw_config()
    patterns = cfg.get("_copy_without_render", [])
    files = []
    for path in sorted(TEMPLATE_ROOT.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(TEMPLATE_ROOT).as_posix()
        copy_only = any(fnmatch(rel, pattern) for pattern in patterns)
        files.append(
            TemplateFile(
                relpath_template=rel,
                source=path.read_text(encoding="utf-8"),
                copy_only=copy_only,
            )
        )
    return tuple(files)


@lru_cache(maxsize=1)
def file_switch_dependencies() -> dict[str, tuple[str, ...]]:
    """Map each rendered template path to the boolean/choice switches it depends on."""
    env = make_env()
    all_keys = switch_keys()
    context = build_context()
    deps: dict[str, tuple[str, ...]] = {}
    for tf in template_files():
        relpath = env.from_string(tf.relpath_template).render(cookiecutter=context)
        sources = [tf.relpath_template]
        if not tf.copy_only:
            sources.append(tf.source)
        used: set[str] = set()
        for source in sources:
            used |= _referenced_cookiecutter_keys(env, source)
        deps[relpath] = tuple(key for key in all_keys if key in used)
    return deps


@lru_cache(maxsize=1)
def file_dependency_combinations() -> tuple[tuple[str, dict[str, Any]], ...]:
    """All (file, switch combination) pairs needed to cover every branch."""
    entries: list[tuple[str, dict[str, Any]]] = []
    for relpath, deps in file_switch_dependencies().items():
        for combo in combinations_for(deps):
            entries.append((relpath, combo))
    return tuple(entries)


@lru_cache(maxsize=1)
def hook_switch_dependencies() -> tuple[str, ...]:
    env = make_env()
    used = _referenced_cookiecutter_keys(env, HOOK_PATH.read_text(encoding="utf-8"))
    return tuple(key for key in switch_keys() if key in used)


@lru_cache(maxsize=1)
def _template_files_by_path() -> dict[str, TemplateFile]:
    env = make_env()
    context = build_context()
    return {
        env.from_string(tf.relpath_template).render(cookiecutter=context): tf
        for tf in template_files()
    }


def render_single_file(relpath: str, context: dict[str, Any]) -> str:
    tf = _template_files_by_path()[relpath]
    if tf.copy_only:
        return tf.source
    return make_env().from_string(tf.source).render(cookiecutter=context)


def render_paths(context: dict[str, Any]) -> set[str]:
    env = make_env()
    return {
        env.from_string(tf.relpath_template).render(cookiecutter=context)
        for tf in template_files()
    }


def copy_only_relpaths() -> set[str]:
    """Rendered relative paths of files copied without rendering."""
    context = build_context()
    env = make_env()
    return {
        env.from_string(tf.relpath_template).render(cookiecutter=context)
        for tf in template_files()
        if tf.copy_only
    }


def render_template_tree(context: dict[str, Any]) -> dict[str, str]:
    """Render every template file in memory, mirroring cookiecutter.

    Text is always read with universal newlines, so the returned content uses
    LF regardless of the checkout's line endings.
    """
    env = make_env()
    rendered: dict[str, str] = {}
    for tf in template_files():
        relpath = env.from_string(tf.relpath_template).render(cookiecutter=context)
        if tf.copy_only:
            rendered[relpath] = tf.source
        else:
            rendered[relpath] = env.from_string(tf.source).render(cookiecutter=context)
    return rendered


def _hook_namespace(context: dict[str, Any]) -> dict[str, Any]:
    """Render and execute the post-gen hook without running its main block."""
    rendered = make_env().from_string(HOOK_PATH.read_text(encoding="utf-8")).render(
        cookiecutter=context
    )
    namespace: dict[str, Any] = {"__name__": "post_gen_project_for_test"}
    exec(compile(rendered, str(HOOK_PATH), "exec"), namespace)
    return namespace


def hook_deletions(context: dict[str, Any]) -> set[str]:
    namespace = _hook_namespace(context)
    return {path for path in namespace["__TO_DELETE_FILES"] if path}


def hook_renames(context: dict[str, Any]) -> dict[str, str]:
    namespace = _hook_namespace(context)
    return dict(namespace["__TO_RENAME_FILES"])


def final_tree_paths(context: dict[str, Any]) -> set[str]:
    deleted = hook_deletions(context)
    renames = hook_renames(context)
    paths = set()
    for path in render_paths(context):
        if any(path == d or path.startswith(d + "/") for d in deleted):
            continue
        paths.add(renames.get(path, path))
    return paths


def hygiene_violations(text: str, *, check_jinja_markers: bool = True) -> list[str]:
    """Return formatting problems in a rendered text file."""
    problems: list[str] = []
    if "\r" in text:
        problems.append("contains CR (expected LF)")

    if text and not text.endswith("\n"):
        problems.append("missing final newline")
    if text.endswith("\n\n"):
        problems.append("extra trailing blank line")

    lines = text.splitlines()
    if lines and lines[0] == "":
        problems.append("starts with a blank line")

    blank_run = 0
    for lineno, line in enumerate(lines, start=1):
        if line.strip() == "":
            blank_run += 1
            if line != "":
                problems.append(f"line {lineno}: whitespace-only line")
            if blank_run == 2:
                problems.append(f"line {lineno}: consecutive blank lines")
        else:
            blank_run = 0
        if line != line.rstrip(" \t"):
            problems.append(f"line {lineno}: trailing whitespace")

    if check_jinja_markers and re.search(r"(?<!\$)\{\{|\{%|\{#", text):
        problems.append("leftover Jinja markers")
    return problems


def parse_toml(text: str) -> dict[str, Any]:
    try:
        import tomllib
    except ModuleNotFoundError:  # Python < 3.11
        import tomli as tomllib
    return tomllib.loads(text)


def parse_yaml(text: str) -> Any:
    import yaml

    return yaml.safe_load(text)


def parse_jsonc(text: str) -> Any:
    """Parse JSON with full-line // comments (as used by VS Code tasks.json)."""
    import json

    without_comments = re.sub(r"(?m)^\s*//.*\n?", "", text)
    return json.loads(without_comments)


# Representative profiles used for end-to-end generation and snapshots.
_SCRIPT_SWITCHES: dict[str, Any] = {
    "install_as_package": False,
    "use_inproject_venv": False,
    "include_sphinx": True,
    "include_jupyter_in_doc": True,
    "include_pytest": False,
    "include_git_cliff": True,
    "enable_pre_commit": True,
    "enforce_conventional_commits": True,
    "require_private_repo": True,
}

PROFILES: dict[str, dict[str, Any]] = {
    "defaults": {},
    "everything_on": {
        **{key: True for key in boolean_keys()},
        "package_manager": "poetry",
        "ci_provider": "cnb",
    },
    "uv_github_everything_on": {
        **{key: True for key in boolean_keys()},
        "package_manager": "uv",
        "ci_provider": "github",
    },
    "everything_off": {
        **{key: False for key in boolean_keys()},
        "package_manager": "uv",
        "ci_provider": "none",
    },
    "poetry_github_script": {
        **_SCRIPT_SWITCHES,
        "package_manager": "poetry",
        "ci_provider": "github",
    },
    "uv_cnb_script": {
        **_SCRIPT_SWITCHES,
        "package_manager": "uv",
        "ci_provider": "cnb",
    },
}


def file_tree(root: Path) -> dict[str, str]:
    """Read all text files under root, keyed by POSIX relative path (LF-normalized)."""
    tree: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        tree[rel] = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    return tree
