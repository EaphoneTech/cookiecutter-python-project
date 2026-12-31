from __future__ import annotations

import ast

import helpers


def _combos_for(relpath: str) -> list[dict[str, bool]]:
    return list(helpers.combinations_for(helpers.file_boolean_dependencies()[relpath]))


def test_pyproject_sections_match_switches() -> None:
    relpath = "pyproject.toml"
    deps = helpers.file_boolean_dependencies()[relpath]
    assert set(deps) == {
        "install_as_package",
        "setup_ci",
        "include_sphinx",
        "include_jupyter_in_doc",
        "include_pytest",
    }
    for combo in helpers.combinations_for(deps):
        context = helpers.build_context(combo)
        data = helpers.parse_toml(helpers.render_single_file(relpath, context))
        poetry = data["tool"]["poetry"]
        assert ("packages" in poetry) is combo["install_as_package"]
        assert ("package-mode" in poetry) is (not combo["install_as_package"])

        groups = poetry.get("group", {})
        assert ("dev" in groups) is combo["setup_ci"]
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
            assert set(groups["testing"]["dependencies"]) == {"pytest", "pytest-cov"}
            addopts = data["tool"]["pytest"]["ini_options"]["addopts"]
            assert f"--cov=eaphone.{context['project_package']}" in addopts
        else:
            assert "pytest" not in data["tool"]


def test_cnb_stages_and_groups_match_switches() -> None:
    relpath = ".cnb.yml"
    for combo in _combos_for(relpath):
        data = helpers.parse_yaml(
            helpers.render_single_file(relpath, helpers.build_context(combo))
        )
        build_stages = data["build"]["stages"]
        expected_build_names = ["安装依赖项"]
        if combo["install_as_package"]:
            expected_build_names.append("编译 package")
        if combo["include_pytest"]:
            expected_build_names += ["单元测试", "收集测试覆盖率"]
        assert [stage["name"] for stage in build_stages] == expected_build_names

        build_groups = ["dev"]
        if combo["include_pytest"]:
            build_groups.append("testing")
        if combo["include_sphinx"]:
            build_groups.append("docs")
        assert build_stages[0]["script"] == (
            "poetry install --with " + ",".join(build_groups)
        )

        deploy_stages = data[".deploy"]["stages"]
        expected_deploy_names = ["安装依赖项"]
        if combo["install_as_package"]:
            expected_deploy_names += ["编译 package", "发布制品"]
        if combo["include_sphinx"]:
            expected_deploy_names.append("编译文档")
        expected_deploy_names += ["获取版本号", "生成 changelog", "发布 release"]
        assert [stage["name"] for stage in deploy_stages] == expected_deploy_names

        deploy_groups = ["dev"]
        if combo["include_sphinx"]:
            deploy_groups.append("docs")
        assert deploy_stages[0]["script"] == (
            "poetry install --with " + ",".join(deploy_groups)
        )


def test_tasks_json_entries_match_switches() -> None:
    relpath = ".vscode/tasks.json"
    deps = helpers.file_boolean_dependencies()[relpath]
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
        assert "repos" in data

    for combo in _combos_for("docs/source/conf.py"):
        text = helpers.render_single_file(
            "docs/source/conf.py", helpers.build_context(combo)
        )
        ast.parse(text)
        assert ('"myst_nb"' in text) is combo["include_jupyter_in_doc"]
        assert '"sphinx.ext.autodoc"' in text
