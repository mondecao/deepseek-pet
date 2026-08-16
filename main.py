# -*- coding: utf-8 -*-
"""DeepSeek 桌面小宠物 —— 把分享链接"投喂"给宠物，自动下载会话并固化保存。

运行：python main.py （或双击 run.bat）

投喂方式：
1. 右键宠物 → 投喂链接… 粘贴链接
2. 复制含分享链接的文本（剪贴板监听，默认开启）
3. 把链接文本/书签拖到宠物身上
4. 浏览器书签一键投喂（本地 HTTP 服务）
"""
import json
import os
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PySide6.QtCore import QObject, QTimer, Signal, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from fetcher import FetchError, Saver, extract_share_id, fetch_share
from pet_widget import PetWidget

APP_NAME = "DeepSeek 小宠物"
DEFAULT_DIR = os.environ.get("DEEPSPEAK_PET_DATA_DIR") or os.path.join(
    os.path.expanduser("~"), "DeepSeekPets")
DEFAULT_PORT = 17529
SETTINGS_FILE = os.path.join(DEFAULT_DIR, "settings.json")
BOOKMARK_JS = (
    "javascript:void fetch('http://127.0.0.1:{port}/feed?url='"
    "+encodeURIComponent(location.href)).then(r=>r.text()).then(t=>alert(t))"
)


# ---------------------------------------------------------------- 抓取工作线程
class FetchWorker(QObject):
    finished = Signal(dict)

    def __init__(self, saver):
        super().__init__()
        self.saver = saver

    def run(self, share_id, url):
        try:
            data = fetch_share(share_id)
            entry = self.saver.save(share_id, url, data)
            self.finished.emit({
                "ok": True,
                "entry": entry,
                "msg": f"吃到啦！{entry['messages']} 条消息已固化 📦",
            })
        except FetchError as e:
            self.finished.emit({"ok": False, "msg": str(e)})
        except Exception as e:  # noqa: BLE001 - 兜底
            self.finished.emit({"ok": False, "msg": f"保存失败: {e}"})


# ---------------------------------------------------------------- 已保存列表
class SavedDialog(QDialog):
    def __init__(self, saver, parent=None):
        super().__init__(parent)
        self.saver = saver
        self.setWindowTitle("已保存的会话")
        self.resize(560, 420)
        lay = QVBoxLayout(self)
        self.listw = QListWidget(self)
        lay.addWidget(self.listw)
        row = QHBoxLayout()
        open_btn = QPushButton("打开 JSON", self)
        open_btn.clicked.connect(self._open_json)
        open_md = QPushButton("打开 Markdown", self)
        open_md.clicked.connect(self._open_md)
        open_dir = QPushButton("打开所在文件夹", self)
        open_dir.clicked.connect(self._open_folder)
        refresh = QPushButton("刷新", self)
        refresh.clicked.connect(self._reload)
        row.addWidget(open_btn)
        row.addWidget(open_md)
        row.addWidget(open_dir)
        row.addStretch(1)
        row.addWidget(refresh)
        lay.addLayout(row)
        self._reload()

    def _reload(self):
        self.listw.clear()
        for e in self.saver.list_saved():
            item = QListWidgetItem(
                f"{e.get('saved_at', '?')}  [{e.get('messages', '?')} 条]  {e.get('title', '')}"
            )
            item.setData(Qt.UserRole, e)
            self.listw.addItem(item)

    def _current(self):
        item = self.listw.currentItem()
        return item.data(Qt.UserRole) if item else None

    def _open_json(self):
        e = self._current()
        if e:
            self._open_path(os.path.join(self.saver.data_dir, e["file"]))

    def _open_md(self):
        e = self._current()
        if e:
            self._open_path(os.path.join(self.saver.data_dir, e["markdown"]))

    def _open_folder(self):
        e = self._current()
        if e:
            self._open_path(os.path.dirname(os.path.join(self.saver.data_dir, e["file"])))

    @staticmethod
    def _open_path(path):
        try:
            os.startfile(path)  # noqa: S606 - Windows 专用
        except Exception as err:
            QMessageBox.warning(None, APP_NAME, f"无法打开: {err}")


# ---------------------------------------------------------------- 应用主体
class PetApp(QObject):
    feed_requested = Signal(str, str)  # (text, source) 跨线程投喂请求

    def __init__(self, app: QApplication):
        super().__init__()
        self.app = app
        self.settings = self._load_settings()
        self.saver = Saver(self.settings["data_dir"])
        self.log(f"启动，保存目录: {self.saver.data_dir}")
        # HTTP 线程通过信号把投喂请求投递到主线程（QueuedConnection）
        self.feed_requested.connect(self.feed_text)

        self.pet = PetWidget(
            menu_callback=self._on_menu,
            feed_callback=self.feed_text,
        )
        self.pet.show()
        self.pet.say("把 DeepSeek 分享链接投喂给我 🐾", 5.0)

        self._build_tray()
        self._clip_timer = QTimer(self)
        self._clip_timer.timeout.connect(self._check_clipboard)
        self._clip_timer.start(1500)
        self._last_clip = ""
        self._workers = []  # 持有引用防 GC，完成后移除
        self._start_http()

    # ------------------------------------------------------------ 配置与日志
    def _load_settings(self):
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {"data_dir": DEFAULT_DIR, "port": DEFAULT_PORT,
                    "clipboard": True}

    def _save_settings(self):
        try:
            os.makedirs(os.path.dirname(SETTINGS_FILE), exist_ok=True)
            with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
                json.dump(self.settings, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def log(self, msg):
        try:
            os.makedirs(self.saver.data_dir, exist_ok=True)
            with open(os.path.join(self.saver.data_dir, "feed.log"), "a",
                      encoding="utf-8") as f:
                f.write(msg + "\n")
        except Exception:
            pass

    # ------------------------------------------------------------ 托盘
    def _build_tray(self):
        self.tray = QSystemTrayIcon(self._make_icon(), self)
        self.tray.setToolTip(APP_NAME)
        menu = QMenu()
        acts = [
            ("feed", "🍽️ 投喂链接…"),
            ("saved", "📂 查看已保存会话"),
            ("open_dir", "🗂️ 打开保存目录"),
            ("settings", "⚙️ 更改保存目录"),
            ("bookmark", "🔖 复制一键投喂书签"),
            (None, None),
            ("quit", "🚪 退出"),
        ]
        for key, label in acts:
            if key is None:
                menu.addSeparator()
                continue
            act = menu.addAction(label)
            act.triggered.connect(lambda _=False, k=key: self._on_menu(k))
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.Trigger:
            self._on_menu("feed")

    def _make_icon(self):
        pm = QPixmap(64, 64)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor(255, 214, 224))
        p.setPen(Qt.NoPen)
        p.drawEllipse(6, 6, 52, 52)
        p.setBrush(QColor(60, 44, 52))
        p.drawEllipse(20, 24, 8, 8)
        p.drawEllipse(38, 24, 8, 8)
        p.setPen(QPen(QColor(120, 70, 80), 3))
        p.drawArc(22, 32, 20, 12, 0, 180 * 16)
        p.end()
        return QIcon(pm)

    # ------------------------------------------------------------ 菜单动作
    def _on_menu(self, key):
        if key == "feed":
            self._ask_feed()
        elif key == "clipboard":
            self.settings["clipboard"] = not self.settings.get("clipboard", True)
            self._save_settings()
            on = "开" if self.settings["clipboard"] else "关"
            self.pet.say(f"剪贴板监听已{on} 📋")
        elif key == "saved":
            dlg = SavedDialog(self.saver)
            dlg.exec()
        elif key == "open_dir":
            self._open_folder(self.saver.data_dir)
        elif key == "settings":
            d = QFileDialog.getExistingDirectory(None, "选择保存目录",
                                                 self.saver.data_dir)
            if d:
                old = self.saver.data_dir
                self.settings["data_dir"] = d
                self._save_settings()
                try:
                    self.saver = Saver(d)
                except Exception as e:
                    self.settings["data_dir"] = old
                    self._save_settings()
                    self.pet.set_state(PetWidget.FAIL, f"切换目录失败: {e}")
                    return
                self.pet.say(f"保存目录已切换 🗂️ {d}")
        elif key == "bookmark":
            self._copy_bookmark()
        elif key == "log":
            self._open_folder(os.path.join(self.saver.data_dir, "feed.log"))
        elif key == "quit":
            self.tray.hide()
            self.app.quit()

    def _ask_feed(self):
        text, ok = QInputDialog.getMultiLineText(
            None, "投喂链接", "粘贴 DeepSeek 分享链接（或整段含链接的文本）：")
        if ok and text.strip():
            self.feed_text(text)

    def _copy_bookmark(self):
        js = BOOKMARK_JS.format(port=self.settings.get("port", DEFAULT_PORT))
        QApplication.clipboard().setText(js)
        self.pet.say("书签已复制到剪贴板 🔖\n在浏览器把收藏夹地址改为这段 JS 即可", 6.0)

    @staticmethod
    def _open_folder(path):
        try:
            os.startfile(path)  # noqa: S606
        except Exception as e:
            QMessageBox.warning(None, APP_NAME, f"无法打开: {e}")

    # ------------------------------------------------------------ 剪贴板监听
    def _check_clipboard(self):
        if not self.settings.get("clipboard", True):
            return
        try:
            text = QApplication.clipboard().text() or ""
        except Exception:
            return
        if text and text != self._last_clip and "share/" in text:
            self._last_clip = text
            self.log(f"[剪贴板] 检测到含分享链接的文本")
            self.feed_text(text, source="clipboard")

    # ------------------------------------------------------------ 投喂主流程
    def feed_text(self, text, source="manual"):
        share_id = extract_share_id(text)
        if not share_id:
            self.pet.set_state(PetWidget.FAIL, "没有找到分享链接 🤔\n需要 chat.deepseek.com/share/... 格式", 4.0)
            self.log(f"[{source}] 无法提取 share_id: {text[:120]!r}")
            return
        url = f"https://chat.deepseek.com/share/{share_id}"
        if self.saver.is_duplicate(share_id):
            self.pet.set_state(PetWidget.DUP, "这条我吃过啦 🍽️ 跳过", 3.0)
            self.log(f"[{source}] 重复投喂，跳过: {share_id}")
            return
        self.pet.set_state(PetWidget.EATING, "正在下载… 🍽️", 6.0)
        self.log(f"[{source}] 开始下载: {share_id}")
        worker = FetchWorker(self.saver)
        worker.finished.connect(self._on_fetch_done)
        worker.finished.connect(lambda _=False, w=worker: self._workers.remove(w))
        self._workers.append(worker)
        threading.Thread(target=worker.run, args=(share_id, url), daemon=True).start()

    def _on_fetch_done(self, result):
        if result["ok"]:
            self.pet.set_state(PetWidget.DONE, result["msg"], 4.5)
            self.log(f"[完成] {result['entry']['share_id']} -> "
                     f"{result['entry']['file']}")
        else:
            self.pet.set_state(PetWidget.FAIL, result["msg"], 5.0)
            self.log(f"[失败] {result['msg']}")

    # ------------------------------------------------------------ HTTP 投喂服务
    def _start_http(self):
        port = int(self.settings.get("port", DEFAULT_PORT))

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                try:
                    self._handle()
                except Exception as e:  # noqa: BLE001
                    self._reply(f"error: {e}")

            def _handle(self):
                path = urllib.parse.urlparse(self.path).path
                qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                if path == "/feed":
                    text = (qs.get("url") or qs.get("text") or [""])[0]
                    if text:
                        self.server.app.feed_requested.emit(text, "http")
                        self._reply("收到，开始投喂 🍽️")
                    else:
                        self._reply("缺少 url 参数")
                elif path == "/ping":
                    self._reply("pong")
                else:
                    self._reply("deepseek-pet 服务运行中。\n"
                                "用法: /feed?url=<分享链接>")

            def _reply(self, msg):
                body = msg.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):  # noqa: A003
                pass

        try:
            httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
            httpd.app = self
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            self.log(f"[HTTP] 投喂服务: http://127.0.0.1:{port}/feed?url=...")
        except OSError as e:
            self.log(f"[HTTP] 端口 {port} 启动失败: {e}（书签投喂不可用）")


def main():
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName(APP_NAME)
    pet_app = PetApp(app)
    app._pet_app = pet_app  # 保持引用
    if not QSystemTrayIcon.isSystemTrayAvailable():
        pet_app.log("[警告] 系统托盘不可用，托盘菜单功能受限（宠物窗口仍可用）")
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
