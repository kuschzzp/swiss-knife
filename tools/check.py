"""在本地与 CI 执行同一套质量检查，不连接开发服务器或真实生图渠道。

激活所选虚拟环境后运行：`python tools/check.py`，也可使用该环境Python的完整路径。
仅检查一侧时可传 `--backend-only` 或 `--frontend-only`，便于并行 CI。
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_check(label: str, command: list[str], directory: Path = ROOT) -> None:
    """顺序执行检查，继承退出码；任一步失败就停止，避免后续输出掩盖错误。"""
    print(f"\n[检查] {label}", flush=True)
    # 测试与静态检查都不生成持久调试缓存；项目运行时环境变量保持原值。
    environment = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    subprocess.run(command, cwd=directory, env=environment, check=True)


def backend_checks() -> None:
    """使用当前解释器执行 Ruff 和隔离数据库测试，防止误用系统 Python。"""
    run_check(
        "Python 静态检查",
        [sys.executable, "-m", "ruff", "check", "--no-cache", "swiss-knife-backend", "tools"],
    )
    run_check(
        "Python 格式检查",
        [
            sys.executable,
            "-m",
            "ruff",
            "format",
            "--no-cache",
            "--check",
            "swiss-knife-backend",
            "tools",
        ],
    )
    # pytest 默认保留最近几次的临时数据库；统一入口改为检查结束即回收。
    with tempfile.TemporaryDirectory(prefix="swiss-knife-tests-") as temporary:
        run_check(
            "后端测试",
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "-p",
                "no:cacheprovider",
                "--basetemp",
                temporary,
            ],
            ROOT / "swiss-knife-backend",
        )


def frontend_checks() -> None:
    """调用锁定在项目中的前端工具；缺少依赖时给出安装指引，不自动安装。"""
    npm = shutil.which("npm")
    if npm is None:
        raise RuntimeError("没有找到 npm，请先安装项目规定的 Node.js 22。")
    if not (ROOT / "swiss-knife-frontend/node_modules").is_dir():
        raise RuntimeError("缺少前端依赖，请先在 swiss-knife-frontend 目录运行 npm ci。")
    run_check("前端格式、测试、类型与构建", [npm, "run", "check"], ROOT / "swiss-knife-frontend")


def main() -> int:
    """解析检查范围并保持适合终端、PyCharm 和 CI 使用的退出状态。"""
    parser = argparse.ArgumentParser(description=__doc__)
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--backend-only", action="store_true", help="只检查后端及 Python 维护脚本")
    scope.add_argument("--frontend-only", action="store_true", help="只检查前端")
    options = parser.parse_args()
    try:
        if not options.frontend_only:
            backend_checks()
        if not options.backend_only:
            frontend_checks()
    except subprocess.CalledProcessError as error:
        print(f"\n检查未通过，退出码：{error.returncode}。", file=sys.stderr)
        return error.returncode
    except RuntimeError as error:
        print(str(error), file=sys.stderr)
        return 1
    print("\n所选质量检查全部通过。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
