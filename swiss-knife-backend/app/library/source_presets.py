"""内置来源只保存订阅入口；提示词与图片不随代码仓库发布。"""

REGISTRY_BASE = "https://raw.githubusercontent.com/yukkcat/image-prompts/main/dist/sources"
REGISTRY_HOME = "https://github.com/yukkcat/image-prompts"
SOURCE_PRESETS = (
    ("banana-prompt-quicker", "Banana Prompt Quicker"),
    ("davidwu-gpt-image2-prompts", "DavidWu GPT Image 2"),
    ("freestylefly-gpt-image-2", "Freestylefly GPT Image 2"),
    ("awesome-gpt-image", "Awesome GPT Image"),
    ("awesome-gpt4o-image-prompts", "Awesome GPT-4o"),
    ("youmind-gpt-image-2", "YouMind GPT Image 2"),
    ("youmind-nano-banana-pro", "YouMind Nano Banana Pro"),
)

# 仅为这些确切的官方订阅地址提供固定镜像；自定义来源不会被改写或追加请求。
SOURCE_MIRRORS = {
    f"{REGISTRY_BASE}/{identifier}.json": f"https://cdn.jsdelivr.net/gh/yukkcat/image-prompts@main/dist/sources/{identifier}.json"
    for identifier, _ in SOURCE_PRESETS
}
