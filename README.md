# rfc-audit-mvp

> 当前仓库只是一个RFCAUDIT的工程化复现，咱不保证准确率

## 如何拉取仓库 (with lwIP submodule)
```bash
git clone --recurse-submodules git@github.com:unclefish7/rfc-audit-mvp.git
# or if already cloned:
git submodule update --init --recursive
```

## python环境配置
```bash
conda create -n rfcaudit python=3.11 -y
conda activate rfcaudit
pip install -r requirements.txt
```

## 如何运行

### Phase1, Code Semantic Indexing

```bash
python src/build_semantic_index.py
```

亦可基于该文件进行外部调用

```python
from src.build_semantic_index import run_extract_then_index

result = run_extract_then_index(limit=0)  # 0 = 全量
print(result["extract_output"])
print(result["index_output"])
```

### Phase2, Retrieval-guided Detection

运行测试程序
```bash
python tests/phase2/test_run_phase2.py
```


## Citation

If you find this repository useful, please also cite the original paper:

Mingwei Zheng, Chengpeng Wang, Xuwei Liu, Jinyao Guo, Shiwei Feng, and Xiangyu Zhang.  
**RFCAUDIT: AI Agent for Auditing Protocol Implementations Against RFC Specifications**.  
In *2025 IEEE/ACM International Conference on Automated Software Engineering (ASE 2025)*.  
DOI: 10.1109/ASE63991.2025.00105

This repository is a personal reproduction / MVP implementation inspired by the paper, rather than the official artifact.