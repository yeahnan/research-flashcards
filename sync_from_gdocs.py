#!/usr/bin/env python3
"""
从 Google Docs 自动同步科研名词闪卡词库。
支持文档中存在一个或多个 JSON 数组块，自动解析、去重、归类，
并生成 cards.json 与 cards-data.js（供网页直接加载）。
"""

import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime

DOC_ID = "1q_DXv195HaOhiS5G5XkywKmvhE3BzzCqva3voNne8kk"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CARDS_JSON = os.path.join(BASE_DIR, "cards.json")
CARDS_JS = os.path.join(BASE_DIR, "cards-data.js")


def map_group(cat: str) -> str:
    """将细分类归并为清爽的 4 大主题，方便游戏化进度条展示"""
    c = (cat or "").strip()
    if any(k in c for k in ["写作", "论文", "衔接", "结论", "创新", "局限"]):
        if "技术局限" not in c:
            return "学术论文写作"
    if any(k in c for k in ["遗产", "景观", "文化", "民族志", "表演", "社会", "农业", "土地"]):
        return "文化遗产与景观"
    if any(k in c for k in ["规划", "空间", "地理", "GIS", "区域"]):
        return "空间规划与GIS"
    return "研究与实验方法"


def make_id(en: str) -> str:
    return hashlib.md5(en.strip().lower().encode("utf-8")).hexdigest()[:10]


def fetch_doc_text(doc_id: str) -> str:
    res = subprocess.run(
        ["gdocs", "readonly", "read", doc_id],
        capture_output=True,
        text=True,
        check=True,
    )
    return res.stdout


def extract_cards_from_text(text: str) -> list:
    # 还原 Google Docs Markdown 导出的常见转义符
    cleaned = text
    for esc, rep in [(r"\[", "["), (r"\]", "]"), (r"\_", "_"), (r"\*", "*"), (r"\-", "-"), (r"\~", "~")]:
        cleaned = cleaned.replace(esc, rep)
    # 去除可能存在的代码块标记与智能引号
    cleaned = re.sub(r"```(?:json)?", "", cleaned)
    cleaned = cleaned.replace("“", '"').replace("”", '"')

    cards = []
    decoder = json.JSONDecoder()
    idx = 0
    n = len(cleaned)

    # 逐个解析 JSON 对象 {...}，比整块解析 [...] 容错率高得多
    while idx < n:
        pos = cleaned.find("{", idx)
        if pos == -1:
            break
        try:
            obj, end = decoder.raw_decode(cleaned, pos)
            if isinstance(obj, dict) and obj.get("en") and obj.get("zh"):
                cards.append(obj)
            idx = end
        except json.JSONDecodeError:
            idx = pos + 1

    return cards


def main():
    source_file = sys.argv[1] if len(sys.argv) > 1 else None
    if source_file:
        with open(source_file, "r", encoding="utf-8") as f:
            raw_text = f.read()
    else:
        raw_text = fetch_doc_text(DOC_ID)

    parsed = extract_cards_from_text(raw_text)

    # 读取已有词库以便增量合并去重
    existing_map = {}
    if os.path.exists(CARDS_JSON):
        try:
            with open(CARDS_JSON, "r", encoding="utf-8") as f:
                old_data = json.load(f)
                for c in old_data.get("cards", []):
                    existing_map[c["en"].strip().lower()] = c
        except Exception:
            pass

    added = 0
    updated = 0
    for item in parsed:
        en = str(item.get("en", "")).strip()
        zh = str(item.get("zh", "")).strip()
        if not en or not zh:
            continue
        key = en.lower()
        cat = str(item.get("cat", "其他")).strip()
        card = {
            "id": make_id(en),
            "en": en,
            "zh": zh,
            "type": str(item.get("type", "词条")).strip(),
            "cat": cat,
            "group": map_group(cat),
            "example": str(item.get("example", "")).strip(),
        }
        if key not in existing_map:
            added += 1
        elif existing_map[key] != card:
            updated += 1
        existing_map[key] = card

    all_cards = list(existing_map.values())
    payload = {
        "updatedAt": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "docId": DOC_ID,
        "total": len(all_cards),
        "cards": all_cards,
    }

    with open(CARDS_JSON, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    with open(CARDS_JS, "w", encoding="utf-8") as f:
        f.write("window.FLASHCARD_DATA = ")
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write(";\n")

    print(f"同步完成！共 {len(all_cards)} 张卡片（本次新增 {added} 张，更新 {updated} 张）。")


if __name__ == "__main__":
    main()
