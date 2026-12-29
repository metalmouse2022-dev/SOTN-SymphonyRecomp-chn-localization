#!/usr/bin/env python3
"""
translate_sotn.py
使用 Gemini API 结合术语表与译文库去重，批量初译 SymphonyRecomp 词条与过场脚本，
并校验控制码与固定槽位字节预算。

环境变量:
    GEMINI_API_KEY   一个或多个 Gemini API Key（多 Key 用英文逗号分隔，绝不写入代码）

用法:
    python tools/translate_sotn.py \
        --work-dir work \
        --glossary templates/glossary.json \
        --models gemini-2.5-flash,gemini-2.5-flash-lite
"""

import argparse
import concurrent.futures
import json
import os
import pathlib
import re
import threading
import time
import urllib.error
import urllib.request

LOCK = threading.Lock()
MODEL_CALLS: dict[str, int] = {}
CTRL_RE = re.compile(r"[\ue000-\ue0ff]|%[0-9a-zA-Z]+|@|\|")

# 默认候选模型列表；可通过 --models 按账号实际可用模型自定义覆盖
DEFAULT_MODELS = ["gemini-2.5-flash", "gemini-2.5-flash-lite"]


def load_api_keys(env_name: str) -> list[str]:
    raw = os.environ.get(env_name, "").strip()
    keys = [part.strip() for part in raw.split(",") if part.strip()]
    if not keys:
        raise RuntimeError(
            f"未检测到环境变量 {env_name}，请先设置你的 Gemini API Key（多 Key 用逗号分隔）。"
        )
    return keys


def call_gemini(api_key: str, model: str, system_prompt: str, user_prompt: str, timeout: int = 90) -> str:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": 0.2,
            "responseMimeType": "application/json",
        },
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with LOCK:
        MODEL_CALLS[model] = MODEL_CALLS.get(model, 0) + 1
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        res = json.loads(resp.read().decode("utf-8"))
    cands = res.get("candidates") or []
    if not cands:
        raise RuntimeError(f"empty candidates from {model}")
    parts = cands[0].get("content", {}).get("parts") or []
    return "".join(p.get("text", "") for p in parts)


def call_with_fallback(
    keys: list[str],
    models: list[str],
    preferred_idx: int,
    system_prompt: str,
    user_prompt: str,
    daily_limit: int,
) -> tuple[str, str]:
    start = preferred_idx % len(models)
    order = models[start:] + models[:start]
    last_err = None
    for m in order:
        with LOCK:
            if MODEL_CALLS.get(m, 0) >= daily_limit:
                continue
        for attempt in range(2):
            key = keys[(preferred_idx + attempt) % len(keys)]
            try:
                return call_gemini(key, m, system_prompt, user_prompt), m
            except Exception as e:
                last_err = e
                time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"All models failed: {last_err}")


def extract_json_map(raw: str) -> dict[str, str]:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    obj = json.loads(raw)
    if not isinstance(obj, dict):
        raise ValueError("Expected JSON object")
    return {str(k): str(v) for k, v in obj.items()}


def load_tm(tm_path: pathlib.Path) -> dict[str, str]:
    if tm_path.exists():
        return json.loads(tm_path.read_text(encoding="utf-8"))
    return {}


def save_tm(tm_path: pathlib.Path, tm: dict[str, str]) -> None:
    with LOCK:
        tm_path.write_text(json.dumps(tm, ensure_ascii=False, indent=2), encoding="utf-8")


def encoded_len_est(zh: str, enc: str) -> int:
    if enc == "sotn-glyph-8":
        # 最终方案: 非 ASCII 占 2 字节 (0xE8..0xFD)，ASCII 占 1 字节，末尾终止符 FF 00 占 2 字节
        return sum(2 if ord(c) >= 0x80 else 1 for c in zh) + 2
    # ascii / shift-jis: 非 ASCII 占 2 字节，ASCII 占 1 字节，末尾 NUL 终止符占 1 字节
    return sum(2 if ord(c) >= 0x80 else 1 for c in zh) + 1


def translate_strings(
    work_dir: pathlib.Path,
    keys: list[str],
    models: list[str],
    glossary: dict[str, str],
    tm_path: pathlib.Path,
    tm: dict[str, str],
    daily_limit: int,
    workers: int,
) -> dict[str, str]:
    src_path = work_dir / "translatable_en.json"
    if not src_path.exists():
        print(f"[Strings] 跳过: 未找到 {src_path}（请先由用户自备词条导出文件）")
        return {}
    src = json.loads(src_path.read_text(encoding="utf-8"))
    out_path = work_dir / "strings_zh_cn.json"
    results: dict[str, str] = {}
    if out_path.exists():
        results = json.loads(out_path.read_text(encoding="utf-8"))

    pending: list[tuple[str, dict]] = []
    for k, info in src.items():
        if k in results and results[k]:
            continue
        orig = info["original"]
        if orig in tm:
            results[k] = tm[orig]
            continue
        pending.append((k, info))

    print(f"[Strings] Total={len(src)}, cached={len(results)}, pending={len(pending)}")
    if not pending:
        out_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
        return results

    glossary_txt = "\n".join(f"{en} -> {zh}" for en, zh in glossary.items())
    sys_prompt = (
        "你是经典游戏《恶魔城X：月下夜想曲》（Castlevania: Symphony of the Night）的资深汉化专家。\n"
        "请将输入的英文词条JSON对象翻译为简洁、地道、符合恶魔城经典惯例的简体中文。\n"
        "严格规则：\n"
        "1. 必须输出合法 JSON 对象，key 与输入完全一致，value 为简体中文译文。\n"
        "2. 严格保留所有控制符与格式符号：如 `|`、`\\uE00E`（等 U+E000..U+E0FF 字符）、`@`（游戏内换行符）、`%d`、`%x`。\n"
        "3. 如果某项标注了 `maxBytes`（固定槽位字节上限）：每个中文字符计 2 字节，ASCII 计 1 字节，末尾终止符计 2 字节(sotn-glyph-8)或 1 字节(ascii/shift-jis)。译文必须严格不超过 `maxBytes`！\n"
        "4. 如果条目像 `item.*.description`（物品说明），请简短有力（一般10~24汉字以内，用 `@` 控制换行，不要超过2行）。\n"
        "5. 严格遵守以下术语表：\n" + glossary_txt
    )

    batches = [pending[i : i + 55] for i in range(0, len(pending), 55)]

    def run_batch(idx: int, batch: list[tuple[str, dict]]) -> tuple[int, dict[str, str], str]:
        payload = {}
        for k, info in batch:
            item = {"text": info["original"], "type": info["encoding"]}
            if info.get("maxBytes") is not None:
                item["maxBytes"] = info["maxBytes"]
            payload[k] = item
        user_prompt = json.dumps(payload, ensure_ascii=False)
        raw, model = call_with_fallback(keys, models, idx, sys_prompt, user_prompt, daily_limit)
        parsed = extract_json_map(raw)
        return idx, parsed, model

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(run_batch, i, b) for i, b in enumerate(batches)]
        for fut in concurrent.futures.as_completed(futs):
            idx, parsed, model = fut.result()
            batch = batches[idx]
            for k, info in batch:
                zh = parsed.get(k, "").strip() or info["original"]
                if info["original"].endswith(" ") and not zh.endswith(" "):
                    zh += " "
                results[k] = zh
                if info.get("maxBytes") is None:
                    tm[info["original"]] = zh
            print(f"  [Batch {idx+1}/{len(batches)}] done via {model} ({len(parsed)}/{len(batch)})")
            save_tm(tm_path, tm)
            out_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")

    over = []
    for k, info in src.items():
        if info.get("maxBytes") is not None:
            est = encoded_len_est(results[k], info["encoding"])
            if est > info["maxBytes"]:
                over.append((k, est, info["maxBytes"], info["original"], results[k]))
    print(f"[Strings] Done. Over-budget fixed slots: {len(over)}")
    for row in over[:20]:
        print("  OVER:", row)
    return results


def translate_scripts(
    work_dir: pathlib.Path,
    keys: list[str],
    models: list[str],
    glossary: dict[str, str],
    daily_limit: int,
    workers: int,
) -> None:
    en_dir = work_dir / "scripts_en"
    if not en_dir.exists():
        print(f"[Scripts] 跳过: 未找到 {en_dir}")
        return
    zh_dir = work_dir / "scripts_zh"
    zh_dir.mkdir(parents=True, exist_ok=True)
    glossary_txt = "\n".join(f"{en} -> {zh}" for en, zh in glossary.items())

    sys_prompt = (
        "你是经典游戏《恶魔城X：月下夜想曲》过场剧情汉化专家。\n"
        "我会给你一段过场脚本中的所有 TEXT 行（按顺序编号为 r0, r1...）。\n"
        "严格规则：\n"
        "1. 返回 JSON 对象，key 与输入编号完全一致，value 为对应的简体中文。\n"
        "2. 结合上下文自然翻译，口吻贴合角色。\n"
        "3. 对白窗口每行最多约 15 个汉字！每条 TEXT 尽量控制在合理字数内。\n"
        "4. 职员表中的职位标题译为中文，英文人名保留或简明音译。\n"
        "5. 严格遵守术语表：\n" + glossary_txt
    )

    yaml_files = sorted(en_dir.glob("*.yaml"))
    pending_files = [f for f in yaml_files if not (zh_dir / f.name).exists()]
    print(f"[Scripts] Total={len(yaml_files)}, pending={len(pending_files)}")

    def process_file(idx: int, fpath: pathlib.Path) -> tuple[str, str]:
        lines = fpath.read_text(encoding="utf-8").splitlines()
        text_indices: list[int] = []
        payload: dict[str, str] = {}
        for i, line in enumerate(lines):
            m = re.match(r'^(\s*-\s*\[TEXT,\s*)"(.*)"(\]\s*)$', line)
            if m:
                raw_val = m.group(2)
                val = raw_val.replace('\\"', '"').replace('\\\\', '\\')
                text_indices.append(i)
                payload[f"r{len(text_indices)-1}"] = val

        if not payload:
            (zh_dir / fpath.name).write_text("\n".join(lines) + "\n", encoding="utf-8")
            return fpath.name, "no-text"

        keys_list = list(payload.keys())
        translated: dict[str, str] = {}
        model_used = ""
        for start in range(0, len(keys_list), 60):
            sub = {k: payload[k] for k in keys_list[start : start + 60]}
            raw, model_used = call_with_fallback(
                keys,
                models,
                idx + start,
                sys_prompt,
                f"Script: {fpath.name}\n" + json.dumps(sub, ensure_ascii=False),
                daily_limit,
            )
            translated.update(extract_json_map(raw))

        new_lines = list(lines)
        for ti, line_idx in enumerate(text_indices):
            rk = f"r{ti}"
            zh = translated.get(rk, payload[rk]).strip()
            zh_esc = zh.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "")
            new_lines[line_idx] = f'  - [TEXT, "{zh_esc}"]'

        (zh_dir / fpath.name).write_text("\n".join(new_lines) + "\n", encoding="utf-8")
        return fpath.name, model_used

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(process_file, i, f) for i, f in enumerate(pending_files)]
        for fut in concurrent.futures.as_completed(futs):
            name, model = fut.result()
            print(f"  [Script] {name} done via {model}")


def main() -> None:
    parser = argparse.ArgumentParser(description="使用 Gemini API 批量初译 SymphonyRecomp 词条与过场脚本")
    parser.add_argument("--work-dir", default="work", help="工作目录（含 translatable_en.json 与 scripts_en/）")
    parser.add_argument("--glossary", default="templates/glossary.json", help="术语表 JSON 路径")
    parser.add_argument("--tm", default="", help="可选翻译记忆缓存 JSON 路径（默认 <work-dir>/tm_cache.json）")
    parser.add_argument("--api-key-env", default="GEMINI_API_KEY", help="存放 Gemini API Key 的环境变量名")
    parser.add_argument(
        "--models",
        default=",".join(DEFAULT_MODELS),
        help="逗号分隔的模型优先级列表（默认 gemini-2.5-flash,gemini-2.5-flash-lite）",
    )
    parser.add_argument("--daily-limit", type=int, default=480, help="单模型每次运行请求上限（默认 480）")
    parser.add_argument("--workers", type=int, default=3, help="并发线程数（默认 3）")
    args = parser.parse_args()

    work_dir = pathlib.Path(args.work_dir)
    glossary_path = pathlib.Path(args.glossary)
    tm_path = pathlib.Path(args.tm) if args.tm else (work_dir / "tm_cache.json")
    models = [m.strip() for m in args.models.split(",") if m.strip()]
    if not models:
        raise ValueError("--models 不能为空")

    keys = load_api_keys(args.api_key_env)
    glossary = json.loads(glossary_path.read_text(encoding="utf-8")) if glossary_path.exists() else {}
    tm = load_tm(tm_path)

    translate_strings(work_dir, keys, models, glossary, tm_path, tm, args.daily_limit, args.workers)
    translate_scripts(work_dir, keys, models, glossary, args.daily_limit, args.workers)
    print("[ALL DONE] API calls per model:", MODEL_CALLS)


if __name__ == "__main__":
    main()
