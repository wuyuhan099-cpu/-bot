"""
Claude API 集成 —— 分析灵感内容，返回结构化记录
"""
from __future__ import annotations

import base64
import json
import logging
import os
from pathlib import Path
from typing import Dict, List

import anthropic

logger = logging.getLogger(__name__)

# 懒加载，避免模块导入时就读取环境变量
_client: anthropic.AsyncAnthropic | None = None


def get_client() -> anthropic.AsyncAnthropic:
    global _client
    if _client is None:
        api_key = os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            raise RuntimeError("未设置环境变量 ANTHROPIC_API_KEY")
        _client = anthropic.AsyncAnthropic(api_key=api_key)
    return _client


# ── 系统提示 ──────────────────────────────────────────────
SYSTEM_PROMPT = (
    "你是一个同人/二次创作助手，专门帮用户整理创作灵感。"
    "你熟悉各类动漫、游戏、影视同人圈的常用标签体系。"
)

USER_PROMPT_TEMPLATE = """\
请分析以下灵感内容，整理成结构化记录。
对于无法从内容中判断的字段，请留空字符串或空数组，不要填写"未知"。

【用户内容】
{content}

请严格返回如下 JSON 格式（不要包含任何注释或额外文字）：
{{
  "title":       "15字以内的简洁标题",
  "content":     "整理后的正文（保留原意，可适当断句）",
  "fandom":      "作品来源，如：咒术回战、原神（判断不出则为空字符串）",
  "characters":  ["角色名列表，判断不出则为空数组"],
  "genres":      ["创作类型，如：同人文、绘图/插画、视频混剪，判断不出则为空数组"],
  "tags":        ["标签，如：HE、治愈、咖啡店AU，最多5个，判断不出则为空数组"],
  "category":    "从以下选一个：视觉灵感 / 故事灵感 / 音乐灵感 / 台词灵感 / 设定灵感 / 其他",
  "inspiration": "灵感来源说明（判断不出则为空字符串）",
  "status":      "drafting",
  "link":        "内容中出现的链接（没有则为空字符串）",
  "platforms":   []
}}

【分类参考】
- 视觉灵感：画面、插画、截图、美图
- 故事灵感：故事梗概、情节、AU设定、对话
- 音乐灵感：歌词感受、混剪想法
- 台词灵感：经典台词、对话片段
- 设定灵感：世界观、能力、关系设定
"""


async def analyze_inspiration(
    text: str,
    image_paths: List[str] | None = None,
) -> Dict:
    """
    调用 Claude 分析灵感内容。
    image_paths: 相对于 DATA_DIR 的图片路径列表，如 ['images/xxx.jpg']
    返回结构化 dict。
    """
    client = get_client()
    content_blocks = []

    # ── 图片 (vision) ──────────────────────────────────────
    if image_paths:
        data_dir = Path(os.getenv("DATA_DIR", "data"))
        for rel_path in image_paths[:3]:  # 最多传3张
            abs_path = data_dir / rel_path
            if abs_path.exists():
                try:
                    with open(abs_path, "rb") as f:
                        img_data = base64.standard_b64encode(f.read()).decode()
                    # 根据扩展名确定 media_type
                    ext = abs_path.suffix.lower()
                    media_type = {
                        ".jpg": "image/jpeg",
                        ".jpeg": "image/jpeg",
                        ".png": "image/png",
                        ".gif": "image/gif",
                        ".webp": "image/webp",
                    }.get(ext, "image/jpeg")
                    content_blocks.append({
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": media_type,
                            "data": img_data,
                        },
                    })
                except Exception as e:
                    logger.warning(f"读取图片失败 {rel_path}: {e}")

    # ── 文字内容 ──────────────────────────────────────────
    content_str = text.strip() if text else "（用户只发送了图片，无文字）"
    content_blocks.append({
        "type": "text",
        "text": USER_PROMPT_TEMPLATE.format(content=content_str),
    })

    response = await client.messages.create(
        model="claude-sonnet-5",
        max_tokens=2048,
        thinking={"type": "disabled"},  # 结构化提取任务，关闭思考保证低延迟和输出预算
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": content_blocks}],
    )

    raw = next(
        (block.text for block in response.content if block.type == "text"), ""
    ).strip()

    # 去除 Markdown 代码块包裹
    if raw.startswith("```"):
        lines = raw.split("\n")
        raw = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])
    raw = raw.strip()

    record = json.loads(raw)

    # 保证关键字段存在
    record.setdefault("title", content_str[:20])
    record.setdefault("content", content_str)
    record.setdefault("fandom", "")
    record.setdefault("characters", [])
    record.setdefault("genres", [])
    record.setdefault("tags", [])
    record.setdefault("category", "其他")
    record.setdefault("inspiration", "")
    record.setdefault("status", "drafting")
    record.setdefault("link", "")
    record.setdefault("platforms", [])

    return record
