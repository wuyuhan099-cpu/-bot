# 🌾 产粮日记灵感收集机器人

用 Telegram 随手记录灵感，AI 自动整理，保存到「我的产粮日记」网页应用。

---

## 📦 功能

| 功能 | 说明 |
|------|------|
| 多消息合并 | 60 秒内连续发的消息自动合并为一条灵感 |
| AI 分析 | 调用 Claude API，自动识别作品来源、角色、标签、分类等 |
| 交互确认 | 每条记录都先展示给你确认，支持修改任意字段 |
| 图片支持 | 发图片时 Claude 会看图分析 |
| 数据兼容 | 完全兼容网页应用的 `inspirations.json` 格式 |
| 搜索查询 | 发 `搜索 关键词` 或 `今天` 查看记录 |
| HTTP 服务 | 内置 `/data/inspirations.json` 接口供网页同步 |

---

## 🔑 第一步：获取 Token 和 API Key

### Telegram Bot Token

1. 在 Telegram 搜索 **@BotFather**，点击 START
2. 发送 `/newbot`
3. 输入机器人**名称**（如：`产粮日记`）
4. 输入机器人**用户名**（必须以 `bot` 结尾，如：`fanlore_bot`）
5. BotFather 返回形如 `7xxxxxxxxx:AAFxxx...` 的 Token，复制保存

> **找你的 Telegram 用户 ID**：
> 搜索 **@userinfobot**，发送任意消息，它会回复你的数字 ID（用于 `ALLOWED_USER_ID`）

### Anthropic API Key（Claude）

1. 访问 [console.anthropic.com](https://console.anthropic.com) 注册账号
2. 进入 **API Keys** → **Create Key**
3. 复制形如 `sk-ant-xxxx` 的 Key

> 新用户有免费额度，足够日常使用。
> 每次 Claude 分析约消耗 $0.001–0.003（Sonnet 4.6 定价）。

---

## 🚀 本地运行（开发 / 测试）

```bash
cd telegram_bot

# 1. 安装依赖
pip install -r requirements.txt

# 2. 复制配置文件
cp .env.example .env

# 3. 编辑 .env，填入 Token 和 API Key
#    如果想直接写入网页应用的 data 目录：
#    DATA_DIR=../data

# 4. 启动机器人
python bot.py
```

本地运行时数据默认保存到 `telegram_bot/data/inspirations.json`。  
如果想让机器人直接写入网页应用的数据文件夹，在 `.env` 中设置：
```
DATA_DIR=../data
```

---

## ☁️ 云端部署（推荐：Railway）

### Railway 部署步骤

**Railway 免费套餐**：每月 $5 额度，够 24/7 运行小机器人。

1. 注册 [Railway](https://railway.app)，用 GitHub 登录

2. 把 `telegram_bot/` 文件夹推送到 GitHub（或整个项目）

3. Railway → **New Project** → **Deploy from GitHub Repo**

4. 选择仓库，Railway 自动检测 Python 环境

5. 进入 **Variables**，添加以下环境变量：
   ```
   TELEGRAM_BOT_TOKEN = 你的Bot Token
   ANTHROPIC_API_KEY  = 你的Claude Key
   ALLOWED_USER_ID    = 你的Telegram用户ID
   DATA_DIR           = /data
   ```

6. 添加持久化储存（关键！否则重启会丢数据）：
   - 进入项目 → **Volumes** → **New Volume**
   - Mount Path 填 `/data`
   - 点击 **Add**

7. 部署完成后，进入 **Settings** → **Networking** → **Generate Domain**
   复制得到的 URL（如 `https://fanlore-bot.railway.app`）

8. 把这个 URL 填到本地的 `.env` 中：
   ```
   BOT_URL=https://fanlore-bot.railway.app
   ```

### Render 部署步骤

1. 注册 [Render](https://render.com)，用 GitHub 登录

2. **New** → **Web Service** → 选择仓库

3. 设置：
   - **Root Directory**：`telegram_bot`
   - **Build Command**：`pip install -r requirements.txt`
   - **Start Command**：`python bot.py`

4. 在 **Environment** 中添加 `TELEGRAM_BOT_TOKEN`、`ANTHROPIC_API_KEY`、`ALLOWED_USER_ID`

5. 在 **Disks** 中添加持久磁盘：
   - Mount Path：`/var/data/inspirations`
   - 同时设置环境变量 `DATA_DIR=/var/data/inspirations`

6. 部署完成后复制 URL，填入本地 `.env` 的 `BOT_URL`

---

## 🔄 同步数据到本地网页

机器人部署后，数据在云端。有两种方式在本地网页中查看：

### 方式 A：手动同步（推荐）

```bash
cd telegram_bot
python sync.py
```

这会把云端的 `inspirations.json` 下载到 `../data/inspirations.json`，  
然后用本地服务器（`start.command`）打开网页即可看到最新数据。

### 方式 B：直接从云端读取

在浏览器中打开：
```
https://your-bot.railway.app/data/inspirations.json
```

或者，在网页应用启动时先把数据同步进来，写一个小脚本定期运行 `sync.py`。

---

## 💬 机器人使用方法

### 发送灵感

直接发消息，60 秒内连续发送的内容会合并为一条：

```
咖啡店AU：A是夜班写手，B是早班咖啡师，每天清晨五点交错……
```

发图片也可以，Claude 会看图分析。

### 确认卡片

AI 分析完后，机器人会发一张确认卡片：

```
📋 灵感整理确认

📝 标题：咖啡店AU灵感
📖 作品来源：（未填）
👤 角色：（未填）
🎨 类型：同人文
🏷️ 标签：咖啡店AU、甜文
🌱 进度：🌱 构思中
💡 灵感来源：（未填）
📂 分类：故事灵感

📄 正文预览
咖啡店AU：A是夜班写手...
```

### 修改字段

直接回复修改指令：

```
来源：咒术回战
角色：七海建人 五条悟
标签：甜文 HE 咖啡店AU
进度：在生了
```

### 保存

回复 `确认` 保存，`取消` 放弃。

### 命令

| 命令 | 说明 |
|------|------|
| `/done` | 立即处理（不等 60 秒）|
| `/list` | 查看最近 5 条记录 |
| `/help` | 查看帮助 |
| `搜索 关键词` | 全文搜索 |
| `今天` | 查看今日记录 |

---

## 📁 文件说明

```
telegram_bot/
├── bot.py              # 机器人主程序
├── claude_helper.py    # Claude API 分析模块
├── storage.py          # JSON 存储管理
├── sync.py             # 数据同步脚本（拉取云端数据到本地）
├── requirements.txt
├── Procfile            # Railway 启动配置
├── railway.toml        # Railway 配置
├── render.yaml         # Render 配置
├── .env.example        # 环境变量模板
└── data/               # 本地运行时的数据目录
    └── images/         # 图片存储
```

---

## ❓ 常见问题

**Q：机器人不响应？**  
A：检查 `TELEGRAM_BOT_TOKEN` 是否正确；检查是否设置了 `ALLOWED_USER_ID`（如设置，确保是你自己的 ID）。

**Q：Claude 分析失败？**  
A：检查 `ANTHROPIC_API_KEY` 是否有效；检查账号余额。分析失败时机器人会降级保存原始内容。

**Q：重启后数据丢失？**  
A：必须配置持久化储存（Railway Volume / Render Disk）并设置 `DATA_DIR` 指向挂载路径。

**Q：图片在本地网页上看不到？**  
A：图片保存在云端服务器。运行 `sync.py` 只同步 JSON，暂不下载图片。  
可在本地 `.env` 中设置 `DATA_DIR=../data` 让机器人直接写本地文件夹（仅本地运行时有效）。
