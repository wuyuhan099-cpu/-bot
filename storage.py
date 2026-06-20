"""
存储模块 —— 管理 inspirations.json
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Dict, List

logger = logging.getLogger(__name__)

DATA_DIR = Path(os.getenv("DATA_DIR", "data"))
DATA_FILE = DATA_DIR / "inspirations.json"
IMAGES_DIR = DATA_DIR / "images"


def _ensure_dirs():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)


def load_inspirations() -> List[Dict]:
    """读取所有灵感记录，失败则返回空列表。"""
    if not DATA_FILE.exists():
        return []
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception as e:
        logger.error(f"读取 inspirations.json 失败: {e}")
        return []


def save_inspiration(record: Dict) -> bool:
    """追加一条记录，不覆盖已有数据。返回是否成功。"""
    _ensure_dirs()
    records = load_inspirations()
    # 防重：同 id 不重复插入
    if any(r.get("id") == record.get("id") for r in records):
        logger.warning(f"记录 {record.get('id')} 已存在，跳过")
        return False
    records.append(record)
    try:
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(records, f, ensure_ascii=False, indent=2)
        return True
    except Exception as e:
        logger.error(f"写入 inspirations.json 失败: {e}")
        return False


def search_inspirations(query: str, limit: int = 10) -> List[Dict]:
    """在标题、内容、来源、标签、角色中全文搜索。"""
    q = query.lower()
    results = []
    for r in load_inspirations():
        haystack = " ".join([
            r.get("title", ""),
            r.get("content", ""),
            r.get("fandom", ""),
            r.get("category", ""),
            r.get("inspiration", ""),
            " ".join(r.get("tags", [])),
            " ".join(r.get("characters", [])),
            " ".join(r.get("genres", [])),
        ]).lower()
        if q in haystack:
            results.append(r)
    return results[:limit]
