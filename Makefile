# 所有检查都使用项目虚拟环境；可以用 make PYTHON=/path/to/python check 覆盖。
PYTHON ?= .venv/bin/python

.PHONY: check check-backend check-frontend format

check:
	$(PYTHON) tools/check.py

check-backend:
	$(PYTHON) tools/check.py --backend-only

check-frontend:
	$(PYTHON) tools/check.py --frontend-only

# 只做排版，不静默修改业务逻辑；格式化后再运行 make check。
format:
	$(PYTHON) -m ruff format --no-cache swiss-knife-backend tools
	cd swiss-knife-frontend && npm run format
