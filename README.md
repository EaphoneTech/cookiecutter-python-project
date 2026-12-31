# cookiecutter-python-project

cookiecutter template for Python projects

## 用法

### 新建项目

```bash
$ uv tool run cookiecutter gh:EaphoneTech/cookiecutter-python-project
```

## 开发

### 测试

```bash
$ uv sync
$ uv run pytest
```

测试会按每个模板文件实际引用的开关推导依赖组合，校验渲染结果（空行、尾随空格、行尾、残留 Jinja）、TOML/YAML/JSON/Python 解析、条件语义对应、文件树与 post-gen hook 行为。

也可以直接生成项目检查效果：

```bash
$ uv run cookiecutter .
```
