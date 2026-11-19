# 默认使用当前终端中的Python，请先激活所选虚拟环境；位置由开发者自行选择。
# 不激活环境时，可用 make PYTHON=/path/to/python check 显式指定解释器。
PYTHON ?= python

.PHONY: check check-backend check-frontend format

check:
	"$(PYTHON)" tools/check.py

check-backend:
	"$(PYTHON)" tools/check.py --backend-only

check-frontend:
	"$(PYTHON)" tools/check.py --frontend-only

# 只做排版，不静默修改业务逻辑；格式化后再运行 make check。
format:
	"$(PYTHON)" -m ruff format --no-cache swiss-knife-backend tools
	cd swiss-knife-frontend && npm run format
