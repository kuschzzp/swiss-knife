"""源码部署的公共路径；与虚拟环境位置无关，容器可用环境变量覆盖数据路径。"""

from pathlib import Path

BACKEND_DIRECTORY = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIRECTORY.parent
MODELS_DIRECTORY = PROJECT_ROOT / ".models"
