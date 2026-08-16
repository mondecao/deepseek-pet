# -*- coding: utf-8 -*-
"""DeepSeek 分享链接抓取与固化存储核心逻辑（纯标准库，可独立测试）。

职责：
- 从 URL / 文本中提取 share_id
- 调用 DeepSeek 官方公开分享接口获取完整会话数据
- 去重（index.json 索引）
- 固化保存：每个会话一份原始 JSON + 一份可读 Markdown
"""
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

API_CONTENT = "https://chat.deepseek.com/api/v0/share/content?share_id={sid}"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")
CST = timezone(timedelta(hours=8))

SHARE_URL_RE = re.compile(r"share/([a-z0-9]{8,40})", re.IGNORECASE)
SHARE_ID_RE = re.compile(r"^[a-z0-9]{8,40}$", re.IGNORECASE)


class FetchError(Exception):
    """抓取/保存过程中的可预期错误，message 可直接展示给用户。"""


def now_iso():
    """当前北京时间 ISO 字符串。"""
    return datetime.now(CST).isoformat(timespec="seconds")


def extract_share_id(text):
    """从 URL 或任意文本中提取 share_id；找不到返回 None。"""
    if not text:
        return None
    m = SHARE_URL_RE.search(text)
    if m:
        return m.group(1)
    s = text.strip()
    if SHARE_ID_RE.match(s):
        return s
    return None


def fetch_share(share_id, timeout=30):
    """调用 DeepSeek 公开分享接口，返回完整响应 dict。

    抛出 FetchError（含用户可读信息）。
    """
    url = API_CONTENT.format(sid=share_id)
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": UA,
            "Referer": "https://chat.deepseek.com/share/" + share_id,
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as e:
        raise FetchError(f"接口返回 HTTP {e.code}") from e
    except urllib.error.URLError as e:
        reason = getattr(e, "reason", None)
        raise FetchError(f"网络错误: {reason or e}") from e
    except OSError as e:
        raise FetchError(f"网络错误: {e}") from e
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception as e:
        raise FetchError("接口响应不是有效 JSON") from e
    biz = data.get("data") or {}
    if data.get("code") != 0 or biz.get("biz_code") != 0:
        msg = biz.get("biz_msg") or data.get("msg") or f"code={data.get('code')}"
        raise FetchError(f"接口返回错误: {msg}")
    msgs = (biz.get("biz_data") or {}).get("messages")
    if not msgs:
        raise FetchError("分享内容为空（链接可能已失效或被删除）")
    return data


def describe(data):
    """从接口数据提取展示用元信息。"""
    bd = data["data"]["biz_data"]
    msgs = bd["messages"]
    title = (bd.get("title") or "Shared Conversation").strip()
    if not title or title == "Shared Conversation":
        title = ""
        for m in msgs:
            if m.get("role") == "USER" and m.get("content"):
                title = " ".join(m["content"].split())[:30]
                break
        if not title:
            title = "未命名会话"
    users = sum(1 for m in msgs if m.get("role") == "USER")
    return {
        "title": title,
        "messages": len(msgs),
        "users": users,
        "saved_at": now_iso(),
    }


def _fmt_time(ts):
    try:
        return datetime.fromtimestamp(float(ts), CST).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return ""


def make_markdown(data, share_id, url):
    """生成人类可读的对话 Markdown。"""
    bd = data["data"]["biz_data"]
    msgs = bd["messages"]
    meta = describe(data)
    out = []
    out.append("# DeepSeek 分享对话备份\n")
    out.append(f"- **来源链接**: {url}")
    out.append(f"- **导出时间**: {meta['saved_at']}")
    out.append(f"- **消息数**: {meta['messages']} 条"
               f"（{meta['users']} 问 / {meta['messages'] - meta['users']} 答）")
    out.append(f"- **主题**: {meta['title']}\n")
    out.append("---\n")
    for m in msgs:
        role = m.get("role", "")
        who = "🧑 **用户**" if role == "USER" else "🤖 **DeepSeek**"
        out.append(f"\n## {who} · {_fmt_time(m.get('inserted_at'))}\n")
        model = m.get("model")
        if model:
            out.append(f"> 模型: {model}\n")
        thinking = m.get("thinking_content") or ""
        if m.get("thinking_enabled") and thinking.strip():
            out.append("\n<details>"
                       f"<summary>💭 思考过程（{max(1, len(thinking) // 100) / 10}K 字符）"
                       "</summary>\n")
            out.append(thinking)
            out.append("\n</details>\n")
        out.append("\n" + (m.get("content") or "(空)") + "\n")
    out.append("\n---\n")
    out.append("*由 deepseek-pet 从公开分享链接自动导出。"
               "分享链接为公开内容，任何持有链接者均可查看。*\n")
    return "\n".join(out)


class Saver:
    """管理保存目录、index.json 索引与去重。"""

    def __init__(self, data_dir):
        self.data_dir = os.path.abspath(data_dir)
        self.sessions_dir = os.path.join(self.data_dir, "sessions")
        self.index_path = os.path.join(self.data_dir, "index.json")
        os.makedirs(self.sessions_dir, exist_ok=True)
        self.index = self._load_index()

    def _load_index(self):
        try:
            with open(self.index_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def _save_index(self):
        tmp = self.index_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.index, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.index_path)

    def is_duplicate(self, share_id):
        return any(e.get("share_id") == share_id for e in self.index)

    def save(self, share_id, url, data):
        """固化保存一份会话；返回 index 条目 dict。"""
        meta = describe(data)
        json_name = f"{share_id}.json"
        md_name = f"{share_id}.md"
        entry = {
            "share_id": share_id,
            "url": url,
            "title": meta["title"],
            "messages": meta["messages"],
            "users": meta["users"],
            "saved_at": meta["saved_at"],
            "file": f"sessions/{json_name}",
            "markdown": f"sessions/{md_name}",
        }
        # 原始 API 响应完整固化
        json_path = os.path.join(self.sessions_dir, json_name)
        tmp = json_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, json_path)
        # 可读 Markdown
        md_path = os.path.join(self.sessions_dir, md_name)
        with open(md_path, "w", encoding="utf-8") as f:
            f.write(make_markdown(data, share_id, url))
        # 更新索引（幂等：若已存在则替换）
        self.index = [e for e in self.index if e.get("share_id") != share_id]
        self.index.append(entry)
        self._save_index()
        return entry

    def list_saved(self):
        return sorted(self.index, key=lambda e: e.get("saved_at", ""), reverse=True)
