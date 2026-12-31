from __future__ import annotations

import ast
from typing import Any

import helpers


def _combos_for(relpath: str) -> list[dict[str, Any]]:
    return list(
        helpers.combinations_for(helpers.file_switch_dependencies()[relpath])
    )


def _expected_groups(combo: dict[str, Any], *, for_poetry: bool) -> list[str]:
    groups: list[str] = ["dev"] if for_poetry else []
    if combo["include_pytest"]:
        groups.append("testing")
    if combo["include_sphinx"]:
        groups.append("docs")
    return groups


def test_poetry_pyproject_sections_match_switches() -> None:
    relpath = "pyproject.poetry.toml"
    deps = helpers.file_switch_dependencies()[relpath]
    assert set(deps) == {
        "ci_provider",
        "install_as_package",
        "include_sphinx",
        "include_jupyter_in_doc",
        "include_pytest",
    }
    for combo in helpers.combinations_for(deps):
        context = helpers.build_context(combo)
        data = helpers.parse_toml(helpers.render_single_file(relpath, context))
        project = data["project"]
        tool = data["tool"]
        assert project["name"] == context["project_full_package"]
        assert project["dynamic"] == ["dependencies"]
        assert data["build-system"]["build-backend"] == "poetry.core.masonry.api"

        poetry = tool["poetry"]
        assert ("packages" in poetry) is combo["install_as_package"]
        assert ("package-mode" in poetry) is (not combo["install_as_package"])

        groups = poetry.get("group", {})
        assert ("dev" in groups) is (combo["ci_provider"] != "none")
        assert ("docs" in groups) is combo["include_sphinx"]
        if combo["include_sphinx"]:
            docs_deps = groups["docs"]["dependencies"]
            expected = {
                "sphinx_rtd_theme",
                "sphinx-last-updated-by-git",
                "sphinx",
            }
            if combo["include_jupyter_in_doc"]:
                expected.add("myst-nb")
            assert set(docs_deps) == expected

        assert ("testing" in groups) is combo["include_pytest"]
        if combo["include_pytest"]:
            assert set(groups["testing"]["dependencies"]) == {
                "pytest",
                "pytest-cov",
            }
        sources = [source["name"] for source in poetry["source"]]
        assert sources == ["aliyun-mirror", "eaphone-protected"]
        assert "dependency-groups" not in data

        if combo["include_pytest"]:
            addopts = tool["pytest"]["ini_options"]["addopts"]
            assert f"--cov=eaphone.{context['project_package']}" in addopts
        else:
            assert "pytest" not in tool
        assert set(tool["ruff"]["lint"]["select"])


def test_uv_pyproject_sections_match_switches() -> None:
    relpath = "pyproject.uv.toml"
    deps = helpers.file_switch_dependencies()[relpath]
    assert set(deps) == {
        "install_as_package",
        "include_sphinx",
        "include_jupyter_in_doc",
        "include_pytest",
    }
    for combo in helpers.combinations_for(deps):
        context = helpers.build_context(combo)
        data = helpers.parse_toml(helpers.render_single_file(relpath, context))
        project = data["project"]
        tool = data["tool"]
        assert project["name"] == context["project_full_package"]
        assert project["dependencies"] == ["structlog>=25"]
        assert "dynamic" not in project

        assert ("build-system" in data) is combo["install_as_package"]
        if combo["install_as_package"]:
            assert data["build-system"]["build-backend"] == "uv_build"
            assert "uv_build>=0.14.0,<0.15" in data["build-system"]["requires"]
            build_backend = tool["uv"]["build-backend"]
            assert build_backend["module-name"] == (
                f"eaphone.{context['project_package']}"
            )
            assert build_backend["module-root"] == ""
            assert "package" not in tool["uv"]
        else:
            assert tool["uv"]["package"] is False

        groups = data.get("dependency-groups", {})
        assert ("docs" in groups) is combo["include_sphinx"]
        assert ("testing" in groups) is combo["include_pytest"]
        if combo["include_sphinx"]:
            docs_deps = set(groups["docs"])
            expected = {
                "sphinx-rtd-theme>=3",
                "sphinx-last-updated-by-git",
                "sphinx>=9",
            }
            if combo["include_jupyter_in_doc"]:
                expected.add("myst-nb>=1.4")
            assert docs_deps == expected
        if combo["include_pytest"]:
            assert set(groups["testing"]) == {"pytest>=9", "pytest-cov>=7"}
        indexes = {index["name"]: index for index in tool["uv"]["index"]}
        assert set(indexes) == {"aliyun-mirror", "eaphone-protected"}
        assert indexes["aliyun-mirror"]["default"] is True

        if combo["include_pytest"]:
            addopts = tool["pytest"]["ini_options"]["addopts"]
            assert f"--cov=eaphone.{context['project_package']}" in addopts
        else:
            assert "pytest" not in tool
        assert set(tool["ruff"]["lint"]["select"])


def test_cnb_stages_and_groups_match_switches() -> None:
    relpath = ".cnb.yml"
    for combo in _combos_for(relpath):
        data = helpers.parse_yaml(
            helpers.render_single_file(relpath, helpers.build_context(combo))
        )
        is_uv = combo["package_manager"] == "uv"
        build_stages = data["build"]["stages"]
        expected_build_names = ["安装依赖项"]
        if combo["install_as_package"]:
            expected_build_names.append("编译 package")
        if combo["include_pytest"]:
            expected_build_names += ["单元测试", "收集测试覆盖率"]
        assert [stage["name"] for stage in build_stages] == expected_build_names

        build_groups = _expected_groups(combo, for_poetry=not is_uv)
        if is_uv:
            expected_install = "uv sync" + "".join(
                f" --group {group}" for group in build_groups
            )
            install_env = {
                "UV_INDEX_EAPHONE_PROTECTED_USERNAME",
                "UV_INDEX_EAPHONE_PROTECTED_PASSWORD",
            }
        else:
            expected_install = "poetry install --with " + ",".join(build_groups)
            install_env = {
                "POETRY_HTTP_BASIC_EAPHONE_PROTECTED_USERNAME",
                "POETRY_HTTP_BASIC_EAPHONE_PROTECTED_PASSWORD",
            }
        assert build_stages[0]["script"] == expected_install
        assert set(build_stages[0]["env"]) == install_env
        assert ("uv" in data["build"]["docker"]["image"]) is is_uv

        deploy_stages = data[".deploy"]["stages"]
        expected_deploy_names = ["安装依赖项"]
        if combo["install_as_package"]:
            expected_deploy_names += ["编译 package", "发布制品"]
        if combo["include_sphinx"]:
            expected_deploy_names.append("编译文档")
        expected_deploy_names += ["获取版本号", "生成 changelog", "发布 release"]
        assert [stage["name"] for stage in deploy_stages] == expected_deploy_names

        deploy_groups = _expected_groups(combo, for_poetry=not is_uv)
        deploy_groups = [group for group in deploy_groups if group != "testing"]
        if is_uv:
            expected_deploy_install = "uv sync" + "".join(
                f" --group {group}" for group in deploy_groups
            )
        else:
            expected_deploy_install = "poetry install --with " + ",".join(
                deploy_groups
            )
        assert deploy_stages[0]["script"] == expected_deploy_install


def test_github_workflow_matches_switches() -> None:
    relpath = ".github/workflows/ci.yml"
    for combo in _combos_for(relpath):
        data = helpers.parse_yaml(
            helpers.render_single_file(relpath, helpers.build_context(combo))
        )
        is_uv = combo["package_manager"] == "uv"
        build_steps = data["jobs"]["build"]["steps"]
        named = {step["name"]: step for step in build_steps if "name" in step}
        expected_names = ["安装依赖项"]
        if not is_uv:
            expected_names.insert(0, "安装 Poetry")
        if combo["install_as_package"]:
            expected_names.append("编译 package")
        if combo["include_pytest"]:
            expected_names.append("单元测试")
        if combo["include_sphinx"]:
            expected_names.append("编译文档")
        assert [step["name"] for step in build_steps if "name" in step] == expected_names

        build_groups = _expected_groups(combo, for_poetry=not is_uv)
        if is_uv:
            expected_install = "uv sync" + "".join(
                f" --group {group}" for group in build_groups
            )
        else:
            expected_install = "poetry install --with " + ",".join(build_groups)
        assert named["安装依赖项"]["run"] == expected_install
        assert "secrets.CNB_TOKEN" in str(named["安装依赖项"]["env"])

        assert ("publish" in data["jobs"]) is combo["install_as_package"]
        if combo["install_as_package"]:
            assert "编译 package" in named
            publish_names = [
                step["name"]
                for step in data["jobs"]["publish"]["steps"]
                if "name" in step
            ]
            assert publish_names[-1] == "发布制品"


def test_tasks_json_entries_match_switches() -> None:
    relpath = ".vscode/tasks.json"
    deps = helpers.file_switch_dependencies()[relpath]
    assert set(deps) == {"include_pytest", "include_git_cliff"}
    for combo in helpers.combinations_for(deps):
        context = helpers.build_context(combo)
        data = helpers.parse_jsonc(helpers.render_single_file(relpath, context))
        expected_labels = []
        if combo["include_pytest"]:
            expected_labels.append("Coverage with pytest")
        if combo["include_git_cliff"]:
            expected_labels.append("git cliff")
        assert [task["label"] for task in data["tasks"]] == expected_labels


def test_remaining_template_files_match_switches() -> None:
    for combo in _combos_for(".pre-commit-config.yaml"):
        data = helpers.parse_yaml(
            helpers.render_single_file(
                ".pre-commit-config.yaml", helpers.build_context(combo)
            )
        )
        assert ("default_install_hook_types" in data) is combo[
            "enforce_conventional_commits"
        ]
        hook_ids = {
            hook["id"]
            for repo in data["repos"]
            for hook in repo["hooks"]
        }
        assert ("poetry-check" in hook_ids) is (
            combo["package_manager"] == "poetry"
        )
        assert {"ruff", "ruff-format"} <= hook_ids

    for combo in _combos_for("docs/source/conf.py"):
        text = helpers.render_single_file(
            "docs/source/conf.py", helpers.build_context(combo)
        )
        ast.parse(text)
        assert ('"myst_nb"' in text) is combo["include_jupyter_in_doc"]
        assert '"sphinx.ext.autodoc"' in text
