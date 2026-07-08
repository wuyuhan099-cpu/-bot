"""
🌾 产粮日记灵感收集机器人
────────────────────────────────────────────────
功能：
  • 接收文字 / 图片 / 链接
  • 60 秒内连续发送的消息自动合并为一条灵感
  • 调用 Claude API 分析并结构化
  • 交互确认 / 修改字段后保存到 data/inspirations.json
  • 内置 HTTP 服务，供本地网页读取最新数据
────────────────────────────────────────────────
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
import uuid
from datetime import datetime
from pathlib import Path

from aiohttp import web
from dotenv import load_dotenv
from telegram import BotCommand, Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from claude_helper import analyze_inspiration
from storage import DATA_FILE, IMAGES_DIR, load_inspirations, save_inspiration, search_inspirations

load_dotenv()

# ── 配置 ─────────────────────────────────────────────────
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
ALLOWED_USER_ID = int(os.getenv("ALLOWED_USER_ID", "0"))   # 0 = 不限制
MERGE_DELAY = int(os.getenv("MERGE_DELAY", "60"))          # 合并等待秒数
HTTP_PORT = int(os.getenv("PORT", "8080"))

logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ── 用户状态（内存） ─────────────────────────────────────
# { user_id: { phase, messages, image_paths, pending } }
_states: dict = {}

PHASE_COLLECTING = "collecting"
PHASE_CONFIRMING = "confirming"

FIELD_MAP = {
    "标题": "title",
    "来源": "fandom",
    "作品来源": "fandom",
    "角色": "characters",
    "类型": "genres",
    "标签": "tags",
    "进度": "status",
    "灵感来源": "inspiration",
    "分类": "category",
    "链接": "link",
    "正文": "content",
    "内容": "content",
}
STATUS_VALUES = {"构思中": "drafting", "在生了": "writing", "已完成": "completed"}
LIST_FIELDS = {"characters", "genres", "tags", "platforms"}
STATUS_LABELS = {
    "drafting": "🌱 构思中",
    "writing": "✍️ 在生了",
    "completed": "✅ 已完成",
}


# ── 工具函数 ─────────────────────────────────────────────
def get_state(user_id: int) -> dict:
    if user_id not in _states:
        _states[user_id] = {
            "phase": None,
            "messages": [],
            "image_paths": [],
            "pending": None,
        }
    return _states[user_id]


def _fmt_list(lst: list) -> str:
    return "、".join(str(x) for x in lst) if lst else "（未填）"


def format_confirmation(r: dict) -> str:
    lines = [
        "📋 *灵感整理确认*\n",
        f"📝 *标题*：{r.get('title') or '（未填）'}",
        f"📖 *作品来源*：{r.get('fandom') or '（未填）'}",
        f"👤 *角色*：{_fmt_list(r.get('characters', []))}",
        f"🎨 *类型*：{_fmt_list(r.get('genres', []))}",
        f"🏷️ *标签*：{_fmt_list(r.get('tags', []))}",
        f"🌱 *进度*：{STATUS_LABELS.get(r.get('status', 'drafting'), '🌱 构思中')}",
        f"💡 *灵感来源*：{r.get('inspiration') or '（未填）'}",
        f"📂 *分类*：{r.get('category') or '（未填）'}",
    ]
    if r.get("link"):
        lines.append(f"🔗 *链接*：{r['link']}")

    content = r.get("content", "")
    preview = (content[:200] + "…") if len(content) > 200 else content
    lines += [
        "",
        f"📄 *正文预览*",
        f"_{preview}_",
        "",
        "──────────────────────",
        "✅ 回复 `确认` 保存",
        "✏️  修改：`标题：xxx` `来源：xxx` `标签：甜文 HE`",
        "      `角色：名字` `类型：绘图` `进度：构思中`",
        "❌ 回复 `取消` 放弃",
    ]
    return "\n".join(lines)


# ── 核心：批量处理 ───────────────────────────────────────
async def process_batch(user_id: int, chat_id: int, bot) -> None:
    """收集阶段结束，调用 Claude 分析后进入确认阶段。"""
    state = get_state(user_id)
    messages = state["messages"].copy()
    image_paths = state["image_paths"].copy()

    if not messages and not image_paths:
        return

    # 清空收集缓冲
    state["messages"] = []
    state["image_paths"] = []
    state["phase"] = PHASE_CONFIRMING

    proc_msg = await bot.send_message(
        chat_id=chat_id,
        text="🔍 正在用 AI 分析灵感内容，稍等片刻…",
    )

    try:
        combined = "\n".join(messages)
        record = await analyze_inspiration(combined, image_paths)
    except Exception as e:
        logger.exception("Claude 分析失败")
        # 降级：保留原始内容
        content_raw = "\n".join(messages)
        record = {
            "title": content_raw[:20] if content_raw else "灵感",
            "content": content_raw,
            "fandom": "",
            "characters": [],
            "genres": [],
            "tags": [],
            "category": "其他",
            "inspiration": "",
            "status": "drafting",
            "link": "",
            "platforms": [],
        }
        await bot.edit_message_text(
            chat_id=chat_id,
            message_id=proc_msg.message_id,
            text=f"⚠️ AI 分析暂时失败（{type(e).__name__}），已填入原始内容，你可手动补充字段。",
        )
    else:
        await bot.delete_message(chat_id=chat_id, message_id=proc_msg.message_id)

    # 补全 id / time / image
    record["id"] = str(uuid.uuid4())[:8]
    record["time"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    record["image"] = image_paths[0] if image_paths else ""

    state["pending"] = record
    await bot.send_message(
        chat_id=chat_id,
        text=format_confirmation(record),
        parse_mode="Markdown",
    )


# ── job_queue 回调 ────────────────────────────────────────
async def _batch_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    data = context.job.data
    await process_batch(data["user_id"], data["chat_id"], context.bot)


def _reset_timer(user_id: int, chat_id: int, context: ContextTypes.DEFAULT_TYPE) -> None:
    """取消旧定时器，重新启动 MERGE_DELAY 秒计时。"""
    for job in context.job_queue.get_jobs_by_name(str(user_id)):
        job.schedule_removal()
    context.job_queue.run_once(
        _batch_job,
        MERGE_DELAY,
        name=str(user_id),
        data={"user_id": user_id, "chat_id": chat_id},
    )


# ── 消息处理器 ───────────────────────────────────────────
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    chat_id = update.effective_chat.id

    # 权限检查
    if ALLOWED_USER_ID and user_id != ALLOWED_USER_ID:
        await update.message.reply_text("⛔ 你没有权限使用此机器人。")
        return

    state = get_state(user_id)
    msg = update.message
    text = (msg.text or msg.caption or "").strip()

    # ── 确认阶段：处理确认 / 取消 / 字段修改 ──
    was_confirming = state["phase"] == PHASE_CONFIRMING
    if was_confirming:
        handled = await _handle_confirm(update, context, user_id, text)
        if handled:
            return
        # 既不是确认/取消，也不是字段修改 → 视为新灵感
        # （_handle_confirm 已丢弃上一条未确认的卡片）继续向下走收集流程

    # ── 快捷查询（不进入收集流程）──
    if text.startswith("搜索"):
        q = re.sub(r"^搜索[：: ]*", "", text).strip()
        await _do_search(update, q)
        return
    if text == "今天":
        await _do_today(update)
        return

    # ── 收集阶段 ──
    state["phase"] = PHASE_COLLECTING

    if msg.photo:
        # 下载图片
        photo = msg.photo[-1]
        tg_file = await context.bot.get_file(photo.file_id)
        IMAGES_DIR.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{ts}_{photo.file_id[:8]}.jpg"
        await tg_file.download_to_drive(str(IMAGES_DIR / filename))
        state["image_paths"].append(f"images/{filename}")

    if text:
        state["messages"].append(text)

    _reset_timer(user_id, chat_id, context)

    # 仅第一条消息时提示用户
    total = len(state["messages"]) + len(state["image_paths"])
    if total == 1:
        if was_confirming:
            await msg.reply_text(
                f"📝 已跳过上一条未确认的灵感，开始记录新内容！\n"
                f"{MERGE_DELAY} 秒内继续发送会合并，发完等 AI 自动整理，或发 /done 立即处理。"
            )
        else:
            await msg.reply_text(
                f"✨ 已收到！{MERGE_DELAY} 秒内继续发送的消息会合并为一条灵感。\n"
                f"发完后等 AI 自动整理，或发 /done 立即处理。"
            )


# ── 确认阶段逻辑 ─────────────────────────────────────────
async def _handle_confirm(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    user_id: int,
    text: str,
) -> bool:
    """处理确认阶段的回复。

    返回 True  → 已作为 确认 / 取消 / 字段修改 处理完毕；
    返回 False → 这条消息既不是确认指令也不是字段修改，应当作一条新灵感
                 （此时已丢弃上一条未确认的卡片）。
    """
    state = get_state(user_id)
    record = state.get("pending")
    if not record:
        return False

    # ── 保存 ──
    if text == "确认":
        ok = save_inspiration(record)
        state["phase"] = None
        state["pending"] = None
        if ok:
            total = len(load_inspirations())
            await update.message.reply_text(
                f"✅ *已保存！*\n\n"
                f"📝 「{record.get('title', '无标题')}」\n"
                f"🏷️ {' '.join(record.get('tags', []))}\n\n"
                f"共收录 {total} 条灵感。",
                parse_mode="Markdown",
            )
        else:
            await update.message.reply_text("⚠️ 保存失败，请检查文件权限。")
        return True

    # ── 放弃 ──
    if text == "取消":
        state["phase"] = None
        state["pending"] = None
        await update.message.reply_text("❌ 已取消，此条灵感未保存。")
        return True

    # ── 字段修改 ──
    for cn, key in FIELD_MAP.items():
        m = re.match(rf"^{re.escape(cn)}[：:]\s*(.+)$", text, re.DOTALL)
        if m:
            val = m.group(1).strip()
            if key in LIST_FIELDS:
                record[key] = [x.strip() for x in re.split(r"[、,，\s]+", val) if x.strip()]
            elif key == "status":
                record[key] = STATUS_VALUES.get(val, "drafting")
            else:
                record[key] = val
            await update.message.reply_text(format_confirmation(record), parse_mode="Markdown")
            return True

    # ── 既不是确认/取消，也不是字段修改 → 当作新灵感 ──
    # 丢弃上一条未确认的卡片，让调用方按新消息流程处理
    state["phase"] = None
    state["pending"] = None
    return False


# ── 搜索 & 今天 ──────────────────────────────────────────
async def _do_search(update: Update, query: str) -> None:
    if not query:
        await update.message.reply_text(
            "请提供搜索关键词，例如：`搜索 咖啡店AU`", parse_mode="Markdown"
        )
        return
    results = search_inspirations(query)
    if not results:
        await update.message.reply_text(f"🔍 没有找到关于「{query}」的记录。")
        return
    lines = [f"🔍 找到 {len(results)} 条关于「{query}」的记录：\n"]
    for r in results[:5]:
        c = r.get("content", "")
        preview = (c[:80] + "…") if len(c) > 80 else c
        lines += [
            "──────────",
            f"📝 *{r.get('title', '无标题')}*  _{r.get('time', '')}_",
            preview,
        ]
        if r.get("tags"):
            lines.append(f"🏷️ {' '.join(r['tags'])}")
    if len(results) > 5:
        lines.append(f"\n…还有 {len(results) - 5} 条，请缩小搜索范围。")
    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")


async def _do_today(update: Update) -> None:
    today = datetime.now().strftime("%Y-%m-%d")
    records = [r for r in load_inspirations() if r.get("time", "").startswith(today)]
    if not records:
        await update.message.reply_text(
            f"📅 今天（{today}）还没有灵感记录，快发第一条吧！💡"
        )
        return
    lines = [f"📅 今天共记录 *{len(records)}* 条灵感：\n"]
    for r in records:
        t = r.get("time", "").split(" ")[-1]
        lines.append(f"• `{t}` *{r.get('title', '无标题')}*")
        if r.get("tags"):
            lines.append(f"  🏷️ {' '.join(r['tags'])}")
    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")


# ── 命令 ─────────────────────────────────────────────────
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "🌾 *产粮日记灵感机器人* 已就绪！\n\n"
        "直接发消息来记录灵感：\n"
        "  💬 文字描述\n"
        "  🖼️ 图片（附文字说明更好）\n"
        "  🔗 链接\n\n"
        f"{MERGE_DELAY} 秒内连续发送的消息自动合并为一条。\n\n"
        "查询：`搜索 关键词` 或 `今天`\n"
        "/done — 立即处理  /list — 最近记录  /help — 帮助",
        parse_mode="Markdown",
    )


async def cmd_done(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """立即处理，不等 MERGE_DELAY 秒。"""
    user_id = update.effective_user.id
    chat_id = update.effective_chat.id
    state = get_state(user_id)

    if not state["messages"] and not state["image_paths"]:
        await update.message.reply_text("暂无待处理的内容。")
        return

    # 取消定时器，直接触发
    for job in context.job_queue.get_jobs_by_name(str(user_id)):
        job.schedule_removal()

    await process_batch(user_id, chat_id, context.bot)


async def cmd_list(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    records = load_inspirations()
    if not records:
        await update.message.reply_text("还没有灵感记录，快发第一条吧！💡")
        return
    recent = records[-5:][::-1]
    lines = [f"📚 最近 {len(recent)} 条（共 {len(records)} 条）：\n"]
    for r in recent:
        lines.append(f"• {r.get('time', '')} *{r.get('title', '无标题')}*")
        if r.get("tags"):
            lines.append(f"  🏷️ {' '.join(r['tags'])}")
    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "📖 *使用帮助*\n\n"
        "*收集灵感*\n"
        "  直接发文字 / 图片 / 链接\n"
        f"  {MERGE_DELAY}秒内连续发送自动合并\n"
        "  /done — 立即处理\n\n"
        "*确认阶段*\n"
        "  `确认` 保存   `取消` 放弃\n"
        "  `标题：xxx`   `来源：xxx`\n"
        "  `标签：甜文 HE`   `角色：七海`\n"
        "  `类型：同人文`   `进度：构思中`\n\n"
        "*查询*\n"
        "  `搜索 关键词` — 全文搜索\n"
        "  `今天` — 今日灵感\n"
        "  /list — 最近5条",
        parse_mode="Markdown",
    )


# ── HTTP 服务（供本地/云端网页读取）──────────────────────
_CORS = {"Access-Control-Allow-Origin": "*"}


async def _http_serve_json(request: web.Request) -> web.Response:
    records = load_inspirations()
    return web.json_response(records, headers=_CORS)


async def _http_delete_inspiration(request: web.Request) -> web.Response:
    insp_id = request.match_info["id"]
    items = load_inspirations()
    new_items = [i for i in items if i.get("id") != insp_id]
    if len(new_items) == len(items):
        return web.json_response({"error": "not found"}, status=404, headers=_CORS)
    try:
        import json as _json
        DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            _json.dump(new_items, f, ensure_ascii=False, indent=2)
        return web.json_response({"ok": True}, headers=_CORS)
    except Exception as e:
        return web.json_response({"error": str(e)}, status=500, headers=_CORS)


async def _http_options(request: web.Request) -> web.Response:
    return web.Response(headers={
        **_CORS,
        "Access-Control-Allow-Methods": "GET, DELETE, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type",
    })


async def _http_health(request: web.Request) -> web.Response:
    return web.Response(text="ok")


_http_runner: web.AppRunner | None = None


async def start_http_server() -> None:
    global _http_runner
    http_app = web.Application()
    http_app.router.add_get("/data/inspirations.json", _http_serve_json)
    http_app.router.add_delete("/data/inspirations/{id}", _http_delete_inspiration)
    http_app.router.add_route("OPTIONS", "/data/inspirations/{id}", _http_options)
    http_app.router.add_get("/health", _http_health)
    # 图片静态服务（网页端 <img> 直接引用云端图片）
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    http_app.router.add_static("/images/", path=str(IMAGES_DIR), show_index=False)
    _http_runner = web.AppRunner(http_app)
    await _http_runner.setup()
    site = web.TCPSite(_http_runner, "0.0.0.0", HTTP_PORT)
    await site.start()
    logger.info(f"HTTP 服务已启动：http://0.0.0.0:{HTTP_PORT}")


async def _post_init(application: Application) -> None:
    await start_http_server()
    await application.bot.set_my_commands([
        BotCommand("start",  "开始 / 帮助"),
        BotCommand("done",   "立即处理当前消息"),
        BotCommand("list",   "查看最近记录"),
        BotCommand("help",   "使用帮助"),
    ])
    logger.info("机器人初始化完成")


# ── 主入口 ───────────────────────────────────────────────
def main() -> None:
    if not BOT_TOKEN:
        raise SystemExit("❌ 请在 .env 中设置 TELEGRAM_BOT_TOKEN")

    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .post_init(_post_init)
        .build()
    )

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help",  cmd_help))
    app.add_handler(CommandHandler("done",  cmd_done))
    app.add_handler(CommandHandler("list",  cmd_list))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.add_handler(MessageHandler(filters.PHOTO, handle_message))

    logger.info("产粮日记机器人启动中…")
    app.run_polling(drop_pending_updates=False)


if __name__ == "__main__":
    main()
