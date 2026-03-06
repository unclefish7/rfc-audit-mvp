#!/usr/bin/env python3
import argparse
import hashlib
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import yaml


def normalize_prompt_language(value: str):
	lang = (value or "en").strip().lower()
	return "zh" if lang.startswith("zh") else "en"


def create_progress_bar(total: int, desc: str, unit: str):
	"""按需创建进度条。若 tqdm 不可用，则返回 None。"""
	try:
		from tqdm import tqdm
		return tqdm(total=total, desc=desc, unit=unit)
	except Exception:
		return None


def update_progress_bar(bar, llm_count: int, cache_count: int):
	if bar is None:
		return
	bar.update(1)
	bar.set_postfix({"llm": llm_count, "cache": cache_count})


def stable_hash(text: str):
	return hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()


def make_function_hash(item: dict, code: str, llm_cfg: dict):
	basis = {
		"file": item.get("file", ""),
		"name": item.get("name", "<unknown>"),
		"start_line": int(item.get("start_line", 0)),
		"end_line": int(item.get("end_line", 0)),
		"code": code,
		"prompt_language": llm_cfg["prompt_language"],
		"model": llm_cfg["model"],
		"prompt_schema": "v1",
	}
	return stable_hash(json.dumps(basis, ensure_ascii=False, sort_keys=True))


def make_file_hash(file_path: str, function_rows: list, llm_cfg: dict):
	basis = {
		"path": file_path,
		"functions": [
			{
				"name": fn["name"],
				"start_line": fn["start_line"],
				"end_line": fn["end_line"],
				"hash": fn["hash"],
			}
			for fn in function_rows
		],
		"prompt_language": llm_cfg["prompt_language"],
		"model": llm_cfg["model"],
		"prompt_schema": "v1",
	}
	return stable_hash(json.dumps(basis, ensure_ascii=False, sort_keys=True))


def make_directory_hash(dir_path: str, children: list, llm_cfg: dict):
	basis = {
		"path": dir_path,
		"children": [
			{
				"type": c["type"],
				"path": c["path"],
				"hash": c["hash"],
			}
			for c in children
		],
		"prompt_language": llm_cfg["prompt_language"],
		"model": llm_cfg["model"],
		"prompt_schema": "v1",
	}
	return stable_hash(json.dumps(basis, ensure_ascii=False, sort_keys=True))


def make_repo_hash(top_dirs: list, llm_cfg: dict):
	basis = {
		"top_directories": [{"path": d["path"], "hash": d["hash"]} for d in top_dirs],
		"prompt_language": llm_cfg["prompt_language"],
		"model": llm_cfg["model"],
		"prompt_schema": "v1",
	}
	return stable_hash(json.dumps(basis, ensure_ascii=False, sort_keys=True))


def load_previous_cache(index_path: Path, use_cache: bool):
	if not use_cache or not index_path.exists():
		return {}, {}, {}, {}
	try:
		with index_path.open("r", encoding="utf-8") as f:
			data = json.load(f)
	except Exception:
		return {}, {}, {}, {}

	prev_func_map = {}
	prev_file_map = {}
	prev_dir_map = {}
	prev_repo_map = {}

	# Backward-compatible: old flat format
	for file_item in data.get("files", []):
		for fn in file_item.get("functions", []):
			fn_hash = fn.get("hash")
			if fn_hash and fn.get("summary"):
				prev_func_map[fn_hash] = fn.get("summary")
		file_hash = file_item.get("hash")
		if file_hash and file_item.get("summary"):
			prev_file_map[file_hash] = file_item.get("summary")

	for dir_item in data.get("directories", []):
		dir_hash = dir_item.get("hash")
		if dir_hash and dir_item.get("summary"):
			prev_dir_map[dir_hash] = dir_item.get("summary")

	repo_hash = data.get("repo_hash")
	repo_summary = data.get("repo_summary")
	if repo_hash and repo_summary:
		prev_repo_map[repo_hash] = repo_summary

	# New tree format: recursively collect cache entries from root
	root = data.get("root")
	if isinstance(root, dict):
		stack = [root]
		while stack:
			node = stack.pop()
			node_type = node.get("type")
			node_hash = node.get("hash")
			node_summary = node.get("summary")

			if node_hash and node_summary:
				if node_type == "function":
					prev_func_map[node_hash] = node_summary
				elif node_type == "file":
					prev_file_map[node_hash] = node_summary
				elif node_type == "directory":
					prev_dir_map[node_hash] = node_summary
				elif node_type == "repo":
					prev_repo_map[node_hash] = node_summary

			for child in node.get("children", []):
				if isinstance(child, dict):
					stack.append(child)

	return prev_func_map, prev_file_map, prev_dir_map, prev_repo_map


def build_function_prompt(func_item: dict, code: str, prompt_language: str):
	if prompt_language == "zh":
		return (
			"[Function-level Summary]\n"
			"请总结下面这段源代码内容: { Section }\n"
			"请用1-2句话总结该片段。\n\n"
			"Constraints:\n"
			"- 聚焦行为、关键输入输出和副作用。\n"
			"- 避免空泛表述。\n"
			"- 仅输出纯文本。\n\n"
			f"Function Name: {func_item.get('name', '<unknown>')}\n"
			f"File: {func_item.get('file', '')}\n"
			f"Line Range: {func_item.get('start_line', 0)}-{func_item.get('end_line', 0)}\n"
			"{ Section }:\n"
			f"{code}"
		)
	return (
		"[Function-level Summary]\n"
		"Summarize the following section from source code: { Section }\n"
		"Write a 1-2 sentence summary of this section.\n\n"
		"Constraints:\n"
		"- Focus on behavior, key inputs/outputs, and side effects.\n"
		"- Be precise and avoid generic statements.\n"
		"- Output plain text only.\n\n"
		f"Function Name: {func_item.get('name', '<unknown>')}\n"
		f"File: {func_item.get('file', '')}\n"
		f"Line Range: {func_item.get('start_line', 0)}-{func_item.get('end_line', 0)}\n"
		"{ Section }:\n"
		f"{code}"
	)


def build_file_prompt(file_path: str, function_items: list, prompt_language: str):
	if prompt_language == "zh":
		lines = [
			"[File-level Summary]",
			"下面是一个文件中的函数及其摘要: { Function Summaries }",
			"请基于上述函数摘要，写一段该文件摘要。",
			"",
			"Constraints:",
			"- 强调文件层面的职责与协作关系。",
			"- 避免机械重复函数摘要。",
			"- 仅输出纯文本。",
			"",
			f"File: {file_path}",
			"{ Function Summaries }:",
		]
		for item in function_items:
			lines.append(f"- {item['name']} ({item['start_line']}-{item['end_line']}): {item['summary']}")
		return "\n".join(lines)

	lines = [
		"[File-level Summary]",
		"Here is a list of functions in a file and their summaries: { Function Summaries }",
		"Write a paragraph summary of this file based on the above functions.",
		"",
		"Constraints:",
		"- Highlight file-level responsibility and interaction patterns.",
		"- Avoid repeating identical phrases from function summaries.",
		"- Output plain text only.",
		"",
		f"File: {file_path}",
		"{ Function Summaries }:",
	]
	for item in function_items:
		lines.append(f"- {item['name']} ({item['start_line']}-{item['end_line']}): {item['summary']}")
	return "\n".join(lines)


def build_directory_prompt(dir_path: str, children: list, prompt_language: str):
	title = dir_path if dir_path else "."
	if prompt_language == "zh":
		lines = [
			"[Directory-level Summary]",
			"下面是某目录下文件或子目录及其摘要:",
			"{ File or Sub-directory Summaries }",
			"请基于以上摘要写一段目录级总结。",
			"",
			"Constraints:",
			"- 描述目录层面的整体职责。",
			"- 必要时点出关键子项作用。",
			"- 仅输出纯文本。",
			"",
			f"Directory: {title}",
			"{ File or Sub-directory Summaries }:",
		]
		for child in children:
			lines.append(f"- [{child['type']}] {child['path']}: {child['summary']}")
		return "\n".join(lines)

	lines = [
		"[Directory-level Summary]",
		"Here is a list of files or sub-directories under a directory and their summaries:",
		"{ File or Sub-directory Summaries }",
		"Write a paragraph summary of this directory based on the summaries above.",
		"",
		"Constraints:",
		"- Describe cohesive responsibility at directory level.",
		"- Mention important child roles if relevant.",
		"- Output plain text only.",
		"",
		f"Directory: {title}",
		"{ File or Sub-directory Summaries }:",
	]
	for child in children:
		lines.append(f"- [{child['type']}] {child['path']}: {child['summary']}")
	return "\n".join(lines)


def build_repo_prompt(top_dirs: list, prompt_language: str):
	if prompt_language == "zh":
		lines = [
			"[Repository-level Summary]",
			"下面是仓库顶层目录及其摘要: { Directory Summaries }",
			"请基于这些目录摘要生成仓库级摘要。",
			"",
			"Constraints:",
			"- 概括仓库核心目标与主要模块。",
			"- 保持技术性与简洁性。",
			"- 仅输出纯文本。",
			"",
			"{ Directory Summaries }:",
		]
		for item in top_dirs:
			lines.append(f"- {item['path']}: {item['summary']}")
		return "\n".join(lines)

	lines = [
		"[Repository-level Summary]",
		"Here is a list of top-level directories and their summaries: { Directory Summaries }",
		"Write a concise repository summary based on the above directory summaries.",
		"",
		"Constraints:",
		"- Describe the repository's core purpose and major components.",
		"- Keep it technical and concise.",
		"- Output plain text only.",
		"",
		"{ Directory Summaries }:",
	]
	for item in top_dirs:
		lines.append(f"- {item['path']}: {item['summary']}")
	return "\n".join(lines)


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


def call_llm(prompt: str, model: str, api_key: str, base_url: str, temperature: float, max_tokens: int, timeout_sec: int, prompt_language: str):
	try:
		import requests
	except ImportError:
		print("[ERROR] 缺少 requests，请先执行: pip install requests")
		return "ERROR: requests not installed"

	if prompt_language == "zh":
		system_content = "你是一个网络协议代码分析助手。请输出简洁、准确、技术化的中文摘要。"
	else:
		system_content = "You summarize C networking code in concise, accurate technical English."

	endpoint = base_url.rstrip("/") + "/chat/completions"
	payload = {
		"model": model,
		"messages": [
			{"role": "system", "content": system_content},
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
	prompt = build_function_prompt(func_item, code, llm_cfg["prompt_language"])
	return call_llm(
		prompt=prompt,
		model=llm_cfg["model"],
		api_key=llm_cfg["api_key"],
		base_url=llm_cfg["base_url"],
		temperature=llm_cfg["temperature"],
		max_tokens=llm_cfg["max_tokens"],
		timeout_sec=llm_cfg["timeout_sec"],
		prompt_language=llm_cfg["prompt_language"],
	)


def summarize_file(file_path: str, function_items: list, llm_cfg: dict):
	prompt = build_file_prompt(file_path, function_items, llm_cfg["prompt_language"])
	return call_llm(
		prompt=prompt,
		model=llm_cfg["model"],
		api_key=llm_cfg["api_key"],
		base_url=llm_cfg["base_url"],
		temperature=llm_cfg["temperature"],
		max_tokens=llm_cfg["max_tokens"],
		timeout_sec=llm_cfg["timeout_sec"],
		prompt_language=llm_cfg["prompt_language"],
	)


def summarize_directory(dir_path: str, children: list, llm_cfg: dict):
	prompt = build_directory_prompt(dir_path, children, llm_cfg["prompt_language"])
	return call_llm(
		prompt=prompt,
		model=llm_cfg["model"],
		api_key=llm_cfg["api_key"],
		base_url=llm_cfg["base_url"],
		temperature=llm_cfg["temperature"],
		max_tokens=llm_cfg["max_tokens"],
		timeout_sec=llm_cfg["timeout_sec"],
		prompt_language=llm_cfg["prompt_language"],
	)


def summarize_repo(top_dirs: list, llm_cfg: dict):
	prompt = build_repo_prompt(top_dirs, llm_cfg["prompt_language"])
	return call_llm(
		prompt=prompt,
		model=llm_cfg["model"],
		api_key=llm_cfg["api_key"],
		base_url=llm_cfg["base_url"],
		temperature=llm_cfg["temperature"],
		max_tokens=llm_cfg["max_tokens"],
		timeout_sec=llm_cfg["timeout_sec"],
		prompt_language=llm_cfg["prompt_language"],
	)


def find_common_ancestor_dir(file_paths: list) -> str:
	"""找到所有文件路径的最小公共父目录"""
	if not file_paths:
		return ""
	
	# 获取所有文件的父目录路径部分
	path_parts_list = []
	for fpath in file_paths:
		p = Path(fpath)
		if len(p.parts) > 1:
			path_parts_list.append(p.parts[:-1])  # 去掉文件名，只保留目录部分
		else:
			path_parts_list.append(())  # 根目录下的文件
	
	if not path_parts_list:
		return ""
	
	# 找到最短路径长度
	min_len = min(len(parts) for parts in path_parts_list)
	if min_len == 0:
		return ""  # 有文件在根目录，公共祖先就是根
	
	# 逐层比较，找到公共前缀
	common_parts = []
	for i in range(min_len):
		part = path_parts_list[0][i]
		if all(parts[i] == part for parts in path_parts_list):
			common_parts.append(part)
		else:
			break
	
	if not common_parts:
		return ""
	
	return Path(*common_parts).as_posix()


def build_directory_graph(file_summaries: list, min_common_dir: str = None):
	"""构建目录图，可选限制到最小公共目录"""
	files_by_dir = defaultdict(list)
	all_dirs = set()
	
	for f in file_summaries:
		p = Path(f["path"])
		dir_path = p.parent.as_posix()
		if dir_path == ".":
			dir_path = ""
		files_by_dir[dir_path].append(f)
		
		# 构建该文件的所有父目录路径
		parts = p.parts[:-1]
		for i in range(1, len(parts) + 1):
			dir_candidate = Path(*parts[:i]).as_posix()
			# 如果指定了最小公共目录，只添加该目录及其子目录
			if min_common_dir:
				if dir_candidate == min_common_dir or dir_candidate.startswith(min_common_dir + "/"):
					all_dirs.add(dir_candidate)
			else:
				all_dirs.add(dir_candidate)

	subdirs_by_dir = defaultdict(list)
	for d in all_dirs:
		parent = Path(d).parent.as_posix()
		if parent == ".":
			parent = ""
		if d != parent:
			# 如果指定了最小公共目录，确保父目录也在范围内
			if min_common_dir:
				if parent == "" and d != min_common_dir:
					# 父目录是根，但子目录不是最小公共目录，跳过
					continue
				elif parent and parent != min_common_dir and not parent.startswith(min_common_dir + "/"):
					# 父目录不在最小公共目录范围内
					continue
			subdirs_by_dir[parent].append(d)

	for k in files_by_dir:
		all_dirs.add(k)
	if "" in all_dirs:
		all_dirs.remove("")
	
	# 如果指定了最小公共目录，过滤掉该目录之上的目录
	if min_common_dir and min_common_dir in all_dirs:
		all_dirs = {d for d in all_dirs if d == min_common_dir or d.startswith(min_common_dir + "/")}

	return files_by_dir, subdirs_by_dir, sorted(all_dirs, key=lambda x: x.count("/"), reverse=True), min_common_dir or ""


def build_tree_structure(file_summaries: list, dir_summary_map: dict, repo_summary: str, repo_hash: str, min_common_dir: str = ""):
	"""构建树形结构，从根节点开始递归"""
	file_map = {f["path"]: f for f in file_summaries}
	
	# 构建父子关系映射
	children_by_parent = defaultdict(list)
	for dir_path in dir_summary_map.keys():
		parent = Path(dir_path).parent.as_posix()
		if parent == ".":
			parent = ""
		children_by_parent[parent].append(dir_path)
	
	for file_path in file_map.keys():
		parent = Path(file_path).parent.as_posix()
		if parent == ".":
			parent = ""
		children_by_parent[parent].append(file_path)
	
	# 递归构建节点
	def build_node(path):
		if path in file_map:
			# 这是一个文件
			file_info = file_map[path]
			return {
				"type": "file",
				"path": path,
				"hash": file_info.get("hash"),
				"summary": file_info["summary"],
				"children": [
					{
						"type": "function",
						"name": fn["name"],
						"start_line": fn["start_line"],
						"end_line": fn["end_line"],
						"hash": fn.get("hash"),
						"summary": fn["summary"]
					}
					for fn in file_info.get("functions", [])
				]
			}
		elif path in dir_summary_map:
			# 这是一个目录
			dir_info = dir_summary_map[path]
			children = []
			for child_path in sorted(children_by_parent.get(path, [])):
				child_node = build_node(child_path)
				if child_node:
					children.append(child_node)
			return {
				"type": "directory",
				"path": path,
				"hash": dir_info.get("hash"),
				"summary": dir_info["summary"],
				"children": children
			}
		else:
			return None
	
	# 如果有最小公共目录，从它开始构建；否则从根开始
	if min_common_dir and min_common_dir in dir_summary_map:
		# 直接构建最小公共目录节点
		root_node = build_node(min_common_dir)
		# 将目录节点转换为 repo 节点
		if root_node:
			root_node["type"] = "repo"
			root_node["path"] = "/"
			root_node["hash"] = repo_hash
			root_node["summary"] = repo_summary
			return root_node
	
	# 传统模式：从根目录开始
	root_children = []
	for child_path in sorted(children_by_parent.get("", [])):
		child_node = build_node(child_path)
		if child_node:
			root_children.append(child_node)
	
	return {
		"type": "repo",
		"path": "/",
		"hash": repo_hash,
		"summary": repo_summary,
		"children": root_children
	}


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
		"prompt_language": normalize_prompt_language(llm_cfg_raw.get("prompt_language", "en")),
		"temperature": float(llm_cfg_raw.get("temperature", 0.0)),
		"max_tokens": int(llm_cfg_raw.get("max_tokens", 512)),
		"timeout_sec": int(llm_cfg_raw.get("timeout_sec", 60)),
	}

	outputs_dir = repo_root / config["paths"]["outputs_dir"]
	outputs_dir.mkdir(parents=True, exist_ok=True)

	in_functions_name = config.get("indexing", {}).get("in_functions_json") or config["extract_functions"]["out_json"]
	out_index_name = config.get("indexing", {}).get("out_index_json", "index.json")
	use_cache = bool(config.get("indexing", {}).get("use_cache", False))
	in_functions_path = outputs_dir / in_functions_name
	out_index_path = outputs_dir / out_index_name
	prev_func_map, prev_file_map, prev_dir_map, prev_repo_map = load_previous_cache(out_index_path, use_cache)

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

	func_cache_hits = 0
	file_cache_hits = 0
	dir_cache_hits = 0
	repo_cache_hits = 0
	func_llm_calls = 0
	file_llm_calls = 0
	dir_llm_calls = 0
	repo_llm_calls = 0

	func_bar = create_progress_bar(total=len(function_items), desc="Function summaries", unit="func")

	function_results = []
	for item in function_items:
		code = truncate_code(item.get("code", ""), max_code_chars)
		fn_hash = make_function_hash(item, code, llm_cfg)
		if use_cache and fn_hash in prev_func_map:
			summary = prev_func_map[fn_hash]
			func_cache_hits += 1
		else:
			summary = summarize_function(item, max_code_chars=max_code_chars, llm_cfg=llm_cfg)
			func_llm_calls += 1
		function_results.append({
			"file": item.get("file", ""),
			"name": item.get("name", "<unknown>"),
			"start_line": int(item.get("start_line", 0)),
			"end_line": int(item.get("end_line", 0)),
			"hash": fn_hash,
			"summary": summary,
		})
		update_progress_bar(func_bar, func_llm_calls, func_cache_hits)

	if func_bar is not None:
		func_bar.close()

	file_map = defaultdict(list)
	for f in function_results:
		file_map[f["file"]].append(f)

	file_items = sorted(file_map.items(), key=lambda x: x[0])
	file_bar = create_progress_bar(total=len(file_items), desc="File summaries", unit="file")

	file_summaries = []
	for file_path, funcs in file_items:
		file_hash = make_file_hash(file_path, funcs, llm_cfg)
		if use_cache and file_hash in prev_file_map:
			file_summary = prev_file_map[file_hash]
			file_cache_hits += 1
		else:
			file_summary = summarize_file(file_path, funcs, llm_cfg)
			file_llm_calls += 1
		file_summaries.append({
			"path": file_path,
			"hash": file_hash,
			"summary": file_summary,
			"functions": [
				{
					"name": fn["name"],
					"start_line": fn["start_line"],
					"end_line": fn["end_line"],
					"hash": fn["hash"],
					"summary": fn["summary"],
				}
				for fn in funcs
			],
		})
		update_progress_bar(file_bar, file_llm_calls, file_cache_hits)

	if file_bar is not None:
		file_bar.close()

	# 计算最小公共目录
	file_paths = [f["path"] for f in file_summaries]
	min_common_dir = find_common_ancestor_dir(file_paths)
	if min_common_dir:
		print(f"最小公共目录: {min_common_dir}")
	else:
		print("最小公共目录: (根目录)")

	files_by_dir, subdirs_by_dir, dirs_bottom_up, root_dir = build_directory_graph(file_summaries, min_common_dir)
	dir_summary_map = {}
	directories_output = []
	dir_bar = create_progress_bar(total=len(dirs_bottom_up), desc="Directory summaries", unit="dir")

	for dir_path in dirs_bottom_up:
		children = []
		for f in sorted(files_by_dir.get(dir_path, []), key=lambda x: x["path"]):
			children.append({"type": "file", "path": f["path"], "hash": f["hash"], "summary": f["summary"]})
		for d in sorted(subdirs_by_dir.get(dir_path, [])):
			if d in dir_summary_map:
				children.append({"type": "directory", "path": d, "hash": dir_summary_map[d]["hash"], "summary": dir_summary_map[d]["summary"]})
		dir_hash = make_directory_hash(dir_path, children, llm_cfg)
		if use_cache and dir_hash in prev_dir_map:
			dir_summary = prev_dir_map[dir_hash]
			dir_cache_hits += 1
		else:
			dir_summary = summarize_directory(dir_path, children, llm_cfg)
			dir_llm_calls += 1
		dir_summary_map[dir_path] = {"hash": dir_hash, "summary": dir_summary}
		directories_output.append({
			"path": dir_path,
			"hash": dir_hash,
			"summary": dir_summary,
			"children": [{"type": c["type"], "path": c["path"], "summary": c["summary"], "hash": c["hash"]} for c in children],
		})
		update_progress_bar(dir_bar, dir_llm_calls, dir_cache_hits)

	if dir_bar is not None:
		dir_bar.close()

	# 找到顶层目录：如果有最小公共目录，就用它；否则用传统逻辑
	top_dirs = []
	if min_common_dir and min_common_dir in dir_summary_map:
		# 使用最小公共目录作为顶层
		top_dirs.append({"path": min_common_dir, "hash": dir_summary_map[min_common_dir]["hash"], "summary": dir_summary_map[min_common_dir]["summary"]})
	else:
		# 传统逻辑：找父目录为空的所有目录
		for d, s in sorted(dir_summary_map.items(), key=lambda x: x[0]):
			parent = Path(d).parent.as_posix()
			if parent == ".":
				parent = ""
			if parent == "":
				top_dirs.append({"path": d, "hash": s["hash"], "summary": s["summary"]})

	repo_bar = create_progress_bar(total=1, desc="Repo summary", unit="repo")
	if not top_dirs and file_summaries:
		pseudo_children = [{"path": f["path"], "hash": f["hash"], "summary": f["summary"]} for f in file_summaries]
		repo_hash = make_repo_hash(pseudo_children, llm_cfg)
		if use_cache and repo_hash in prev_repo_map:
			repo_summary = prev_repo_map[repo_hash]
			repo_cache_hits += 1
		else:
			repo_summary = summarize_repo(pseudo_children, llm_cfg)
			repo_llm_calls += 1
	else:
		repo_hash = make_repo_hash(top_dirs, llm_cfg)
		if use_cache and repo_hash in prev_repo_map:
			repo_summary = prev_repo_map[repo_hash]
			repo_cache_hits += 1
		else:
			repo_summary = summarize_repo(top_dirs, llm_cfg)
			repo_llm_calls += 1

	update_progress_bar(repo_bar, repo_llm_calls, repo_cache_hits)
	if repo_bar is not None:
		repo_bar.close()

	# 构建树形结构
	root_tree = build_tree_structure(file_summaries, dir_summary_map, repo_summary, repo_hash, min_common_dir)
	
	output_obj = {
		"generated_at": datetime.now(timezone.utc).isoformat(),
		"repo_hash": repo_hash,
		"repo_summary": repo_summary,
		"root": root_tree,
	}

	with out_index_path.open("w", encoding="utf-8") as f:
		json.dump(output_obj, f, ensure_ascii=False, indent=2)

	print(f"函数数: {len(function_results)}")
	print(f"文件数: {len(file_summaries)}")
	print(f"目录数: {len(directories_output)}")
	print(f"缓存命中(function/file/dir/repo): {func_cache_hits}/{file_cache_hits}/{dir_cache_hits}/{repo_cache_hits}")
	print(f"LLM调用(function/file/dir/repo): {func_llm_calls}/{file_llm_calls}/{dir_llm_calls}/{repo_llm_calls}")
	print(f"use_cache: {use_cache}")
	print(f"输出路径: {out_index_path}")


if __name__ == "__main__":
	main()
