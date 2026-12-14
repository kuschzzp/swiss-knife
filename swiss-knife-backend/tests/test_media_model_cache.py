"""本地图片推理模型统一使用仓库级缓存目录。"""

import os

from app.core.paths import MODELS_DIRECTORY, PROJECT_ROOT
from app.media import routes


def test_rembg_cache_is_configured_inside_project_models_directory():
    assert MODELS_DIRECTORY == PROJECT_ROOT / ".models"
    assert os.environ["U2NET_HOME"] == str(MODELS_DIRECTORY)
    assert routes.MODELS_DIRECTORY == MODELS_DIRECTORY
