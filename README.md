# rfc-audit-mvp

### 如何拉取仓库 (with lwIP submodule)
```bash
git clone --recurse-submodules <repo-url>
# or if already cloned:
git submodule update --init --recursive
```

### python环境配置
```bash
conda create -n rfcaudit python=3.11 -y
conda activate rfcaudit
pip install tree_sitter tree_sitter_languages rich pydantic tqdm
sudo apt install -y ripgrep
```
