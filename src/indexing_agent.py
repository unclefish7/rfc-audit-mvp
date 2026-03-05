#!/usr/bin/env python3
import argparse
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import yaml


def load_env_file(env_path: Path):
	loaded_key_from_env = False
	if not env_path.exists():
		return loaded_key_from_env

	for raw_line in env_path.read_text(encoding="utf-8").splitlines():
		line = raw_line.strip()
		if not line or line.startswith("#"):
			continue
		if "=" not in line:
			continue
		key, value = line.split("=", 1)
		key = key.strip()
		value = value.strip()
		if (value.startswith('"') and value.endswith('"')) or (value.startswith("'") and value.endswith("'")):
			value = value[1:-1]
		if key and key not in os.environ:
			os.environ[key] = value
		if key == "DEEPSEEK_API_KEY" and value:
			loaded_key_from_env = True
	return loaded_key_from_env


def load_config(repo_root: Path):
	config_path = repo_root / "config.yaml"
	if not config_path.exists():
		raise FileNotFoundError(f"config.yaml not found: {config_path}")
	with config_path.open("r", encoding="utf-8") as f:
		return yaml.safe_load(f) or {}


def truncate_code(code: str, max_chars: int):
	if max_chars <= 0:
		return code
	if len(code) <= max_chars:
		return code
	return code[:max_chars] + "\n...<truncated>"


def call_llm(prompt: str, model: str, api_key: str, base_url: str, temperature: float, max_tokens: int, timeout_sec: int):
	try:
		import requests
	except ImportError:
		print("[ERROR] 缺少 requests，请先执行: pip install requests")
		return "ERROR: requests not installed"

	endpoint = base_url.rstrip("/") + "/chat/completions"
	payload = {
		"model": model,
		"messages": [
			{"role": "system", "content": "You summarize C networking code in concise technical Chinese."},
			{"role": "user", "content": prompt},
		],
		"temperature": temperature,
		"max_tokens": max_tokens,
	}
	headers = {
		"Authorization": f"Bearer {api_key}",
		"Content-Type": "application/json",
	}

	try:
		resp = requests.post(endpoint, headers=headers, json=payload, timeout=timeout_sec)
		resp.raise_for_status()
		data = resp.json()
		text = data.get("choices", [{}])[0].get("message", {}).get("content", "")
		text = (text or "").strip()
		return text if text else "ERROR: empty response"
	except Exception as e:
		return f"ERROR: {e}"


def summarize_function(func_item: dict, max_code_chars: int, llm_cfg: dict):
	code = truncate_code(func_item.get("code", ""), max_code_chars)
	prompt = (
		"请用1-2句中文总结这个C函数的语义、输入输出与副作用，避免空话。\n\n"
		f"函数名: {func_item.get('name', '<unknown>')}\n"
		f"文件: {func_item.get('file', '')}\n"
		f"行号: {func_item.get('start_line', 0)}-{func_item.get('end_line', 0)}\n"
		"代码:\n"
		f"{code}"
	)
	return call_llm(
		prompt=prompt,
		model=llm_cfg["model"],
		api_key=llm_cfg["api_key"],
		base_url=llm_cfg["base_url"],
		temperature=llm_cfg["temperature"],
		max_tokens=llm_cfg["max_tokens"],
		timeout_sec=llm_cfg["timeout_sec"],
	)


def summarize_file(file_path: str, function_items: list, llm_cfg: dict):
	lines = [f"文件: {file_path}", "以下是该文件函数摘要："]
	for f in function_items:
		lines.append(f"- {f['name']} ({f['start_line']}-{f['end_line']}): {f['summary']}")
	prompt = "请基于以下函数摘要，生成该文件的一段中文语义摘要（3-5句）。\n\n" + "\n".join(lines)
	return call_llm(
		prompt=prompt,
		model=llm_cfg["model"],
		api_key=llm_cfg["api_key"],
		base_url=llm_cfg["base_url"],
		temperature=llm_cfg["temperature"],
		max_tokens=llm_cfg["max_tokens"],
		timeout_sec=llm_cfg["timeout_sec"],
	)


def summarize_directory(dir_path: str, children: list, llm_cfg: dict):
	title = dir_path if dir_path else "."
	lines = [f"目录: {title}", "children 摘要："]
	for child in children:
		lines.append(f"- [{child['type']}] {child['path']}: {child['summary']}")
	prompt = "请基于该目录的 children 摘要，生成目录级语义摘要（3-5句中文）。\n\n" + "\n".join(lines)
	return call_llm(
		prompt=prompt,
		model=llm_cfg["model"],
		api_key=llm_cfg["api_key"],
		base_url=llm_cfg["base_url"],
		temperature=llm_cfg["temperature"],
		max_tokens=llm_cfg["max_tokens"],
		timeout_sec=llm_cfg["timeout_sec"],
	)


def summarize_repo(top_dirs: list, llm_cfg: dict):
	lines = ["仓库顶层目录摘要："]
	for item in top_dirs:
		lines.append(f"- {item['path']}: {item['summary']}")
	prompt = "请基于顶层目录摘要，生成仓库级语义摘要（5-8句中文）。\n\n" + "\n".join(lines)
	return call_llm(
		prompt=prompt,
		model=llm_cfg["model"],
		api_key=llm_cfg["api_key"],
		base_url=llm_cfg["base_url"],
		temperature=llm_cfg["temperature"],
		max_tokens=llm_cfg["max_tokens"],
		timeout_sec=llm_cfg["timeout_sec"],
	)


def build_directory_graph(file_summaries: list):
	files_by_dir = defaultdict(list)
	all_dirs = set()
	for f in file_summaries:
		p = Path(f["path"])
		dir_path = p.parent.as_posix()
		if dir_path == ".":
			dir_path = ""
		files_by_dir[dir_path].append(f)
		parts = p.parts[:-1]
		for i in range(1, len(parts) + 1):
			all_dirs.add(Path(*parts[:i]).as_posix())

	subdirs_by_dir = defaultdict(list)
	for d in all_dirs:
		parent = Path(d).parent.as_posix()
		if parent == ".":
			parent = ""
		if d != parent:
			subdirs_by_dir[parent].append(d)

	for k in files_by_dir:
		all_dirs.add(k)
	if "" in all_dirs:
		all_dirs.remove("")

	return files_by_dir, subdirs_by_dir, sorted(all_dirs, key=lambda x: x.count("/"), reverse=True)


def main():
	parser = argparse.ArgumentParser(description="Bottom-up semantic indexing agent")
	parser.add_argument("--limit", type=int, default=0, help="仅处理前N个函数，0表示全量")
	args = parser.parse_args()

	repo_root = Path(__file__).resolve().parents[1]
	config = load_config(repo_root)

	loaded_from_dotenv = load_env_file(repo_root / ".env")
	print(f"DEEPSEEK_API_KEY 从 .env 加载: {'已加载' if loaded_from_dotenv else '未加载'}")

	api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
	if not api_key:
		print("[ERROR] 未找到 DEEPSEEK_API_KEY。")
		print("请将 .env.example 复制为 .env，并填写 DEEPSEEK_API_KEY。")
		sys.exit(1)

	llm_cfg_raw = config.get("llm", {})
	base_url = os.getenv("DEEPSEEK_BASE_URL") or llm_cfg_raw.get("base_url") or "https://api.deepseek.com"
	llm_cfg = {
		"api_key": api_key,
		"base_url": base_url,
		"model": llm_cfg_raw.get("model", "deepseek-chat"),
		"temperature": float(llm_cfg_raw.get("temperature", 0.0)),
		"max_tokens": int(llm_cfg_raw.get("max_tokens", 512)),
		"timeout_sec": int(llm_cfg_raw.get("timeout_sec", 60)),
	}

	outputs_dir = repo_root / config["paths"]["outputs_dir"]
	outputs_dir.mkdir(parents=True, exist_ok=True)

	in_functions_name = config.get("indexing", {}).get("in_functions_json") or config["extract_functions"]["out_json"]
	out_index_name = config.get("indexing", {}).get("out_index_json", "index.json")
	in_functions_path = outputs_dir / in_functions_name
	out_index_path = outputs_dir / out_index_name

	if not in_functions_path.exists():
		print(f"[ERROR] 输入文件不存在: {in_functions_path}")
		sys.exit(1)

	with in_functions_path.open("r", encoding="utf-8") as f:
		function_items = json.load(f)
	if not isinstance(function_items, list):
		print("[ERROR] 输入 JSON 格式错误：应为数组")
		sys.exit(1)

	max_code_chars = int(config["extract_functions"].get("max_code_chars", 60000))
	limit = args.limit if args.limit and args.limit > 0 else 0
	if limit > 0:
		function_items = function_items[:limit]

	function_results = []
	for item in function_items:
		summary = summarize_function(item, max_code_chars=max_code_chars, llm_cfg=llm_cfg)
		function_results.append({
			"file": item.get("file", ""),
			"name": item.get("name", "<unknown>"),
			"start_line": int(item.get("start_line", 0)),
			"end_line": int(item.get("end_line", 0)),
			"summary": summary,
		})

	file_map = defaultdict(list)
	for f in function_results:
		file_map[f["file"]].append(f)

	file_summaries = []
	for file_path, funcs in sorted(file_map.items(), key=lambda x: x[0]):
		file_summary = summarize_file(file_path, funcs, llm_cfg)
		file_summaries.append({
			"path": file_path,
			"summary": file_summary,
			"functions": [
				{
					"name": fn["name"],
					"start_line": fn["start_line"],
					"end_line": fn["end_line"],
					"summary": fn["summary"],
				}
				for fn in funcs
			],
		})

	files_by_dir, subdirs_by_dir, dirs_bottom_up = build_directory_graph(file_summaries)
	dir_summary_map = {}
	directories_output = []

	for dir_path in dirs_bottom_up:
		children = []
		for f in sorted(files_by_dir.get(dir_path, []), key=lambda x: x["path"]):
			children.append({"type": "file", "path": f["path"], "summary": f["summary"]})
		for d in sorted(subdirs_by_dir.get(dir_path, [])):
			if d in dir_summary_map:
				children.append({"type": "directory", "path": d, "summary": dir_summary_map[d]})
		dir_summary = summarize_directory(dir_path, children, llm_cfg)
		dir_summary_map[dir_path] = dir_summary
		directories_output.append({"path": dir_path, "summary": dir_summary, "children": children})

	top_dirs = []
	for d, s in sorted(dir_summary_map.items(), key=lambda x: x[0]):
		parent = Path(d).parent.as_posix()
		if parent == ".":
			parent = ""
		if parent == "":
			top_dirs.append({"path": d, "summary": s})

	if not top_dirs and file_summaries:
		pseudo_children = [{"path": f["path"], "summary": f["summary"]} for f in file_summaries]
		repo_summary = summarize_repo(pseudo_children, llm_cfg)
	else:
		repo_summary = summarize_repo(top_dirs, llm_cfg)

	output_obj = {
		"generated_at": datetime.now(timezone.utc).isoformat(),
		"repo_summary": repo_summary,
		"files": file_summaries,
		"directories": directories_output,
	}

	with out_index_path.open("w", encoding="utf-8") as f:
		json.dump(output_obj, f, ensure_ascii=False, indent=2)

	print(f"函数数: {len(function_results)}")
	print(f"文件数: {len(file_summaries)}")
	print(f"目录数: {len(directories_output)}")
	print(f"输出路径: {out_index_path}")


if __name__ == "__main__":
	main()
