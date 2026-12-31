# 该脚本由 cookiecutter 在生成项目之后运行, 主要目的是为了删去一些不需要的文件

import shutil
from pathlib import Path

# 此处由 cookiecutter 由各个条件传入要删除的文件或文件夹
__TO_DELETE_FILES = [
{%- if not cookiecutter.install_as_package %}
    "eaphone",
{%- endif %}
{%- if not cookiecutter.include_sphinx %}
    "docs",
{%- endif %}
{%- if not cookiecutter.include_pytest %}
    "tests",
{%- endif %}
{%- if cookiecutter.package_manager != "poetry" or not cookiecutter.use_inproject_venv %}
    "poetry.toml",
{%- endif %}
{%- if not cookiecutter.enable_pre_commit %}
    ".pre-commit-config.yaml",
{%- endif %}
{%- if not cookiecutter.include_git_cliff %}
    "cliff.toml",
{%- endif %}
{%- if cookiecutter.ci_provider != "cnb" %}
    ".cnb.yml",
{%- endif %}
{%- if cookiecutter.ci_provider != "github" %}
    ".github",
{%- endif %}
{%- if cookiecutter.package_manager == "poetry" %}
    "pyproject.uv.toml",
{%- else %}
    "pyproject.poetry.toml",
{%- endif %}
]

# 此处由 cookiecutter 传入要重命名的文件 (源路径 -> 目标路径)
__TO_RENAME_FILES = {
{%- if cookiecutter.package_manager == "poetry" %}
    "pyproject.poetry.toml": "pyproject.toml",
{%- else %}
    "pyproject.uv.toml": "pyproject.toml",
{%- endif %}
}

if __name__ == "__main__":
    for src, dst in __TO_RENAME_FILES.items():
        p = Path(src)
        if p.is_file():
            print("将要重命名文件: ", p.absolute(), " -> ", dst)
            p.replace(dst)
    for file in __TO_DELETE_FILES:
        p = Path(file)
        if p.is_file():
            print("将要删除文件: ", p.absolute())
            p.unlink(missing_ok=True)
        elif p.is_dir():
            print("将要删除文件夹: ", p.absolute())
            shutil.rmtree(p, ignore_errors=True)
