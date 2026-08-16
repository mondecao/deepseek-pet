# -*- coding: utf-8 -*-
"""桌面宠物控件：透明无边框置顶的"小猫团子"，带状态动画与说话气泡。

- 左键按住拖动
- 右键弹出菜单（动作由 main.py 通过回调提供）
- 支持文本 / 链接拖放到宠物上投喂
"""
import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QMenu, QWidget


class PetWidget(QWidget):
    IDLE, EATING, DONE, DUP, FAIL = "idle", "eating", "done", "dup", "fail"

    def __init__(self, menu_callback=None, feed_callback=None):
        """menu_callback(action_id) 处理右键菜单；feed_callback(text) 处理投喂文本。"""
        super().__init__()
        self._menu_cb = menu_callback
        self._feed_cb = feed_callback
        self.state = self.IDLE
        self.bubble_text = None
        self._bubble_until = -1.0
        self._t = 0.0
        self._drag_origin = None
        self._last_dx = 0.0  # 摇头相位
        self._blink = 0.0    # 眨眼计时

        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.resize(190, 210)

        self._ticker = self._new_timer()
        self._ticker.timeout.connect(self._tick)
        self._ticker.start(33)  # ~30fps

    def _new_timer(self):
        from PySide6.QtCore import QTimer
        return QTimer(self)

    # ---------------------------------------------------------------- 状态 API
    def set_state(self, state, text=None, duration=3.2):
        self.state = state
        self.bubble_text = text
        self._bubble_until = self._t + duration
        self.update()

    def say(self, text, duration=3.2):
        self.set_state(self.IDLE, text, duration)

    def clear_bubble(self):
        self.bubble_text = None
        self.update()

    # ---------------------------------------------------------------- 动画循环
    def _tick(self):
        self._t += 0.033
        self._blink = max(0.0, self._blink - 0.033)
        # 状态到期回到待机
        if self.bubble_text is not None and self._t > self._bubble_until:
            self.bubble_text = None
            self.state = self.IDLE
        self.update()

    # ---------------------------------------------------------------- 鼠标交互
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag_origin = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
        e.accept()

    def mouseMoveEvent(self, e):
        if self._drag_origin is not None and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag_origin)
        e.accept()

    def mouseReleaseEvent(self, e):
        self._drag_origin = None
        e.accept()

    def contextMenuEvent(self, e):
        if self._menu_cb is None:
            return
        menu = QMenu(self)
        items = [
            ("feed", "🍽️ 投喂链接…"),
            ("clipboard", "📋 剪贴板监听"),
            ("saved", "📂 查看已保存会话"),
            ("open_dir", "🗂️ 打开保存目录"),
            ("settings", "⚙️ 更改保存目录"),
            ("log", "📄 打开日志"),
            ("quit", "🚪 退出"),
        ]
        for key, label in items:
            act = menu.addAction(label)
            act.triggered.connect(lambda _=False, k=key: self._menu_cb(k))
        menu.exec(e.globalPos())

    # ---------------------------------------------------------------- 拖放投喂
    def dragEnterEvent(self, e):
        md = e.mimeData()
        if md.hasText() or md.hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        md = e.mimeData()
        text = ""
        if md.hasText():
            text = md.text()
        elif md.hasUrls():
            text = "\n".join(u.toString() for u in md.urls())
        if text.strip() and self._feed_cb:
            self._feed_cb(text)
        e.acceptProposedAction()

    # ---------------------------------------------------------------- 绘制
    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()

        # 气泡
        if self.bubble_text:
            self._draw_bubble(p, w, h)

        # 宠物位置与浮动
        bob = math.sin(self._t * 2.0 * math.pi * 0.45) * 4.0
        cx = w / 2.0
        cy = h - 58.0 + bob
        r = 46.0
        # 摇头相位（重复状态左右快速摆）
        shake = 0.0
        if self.state == self.DUP:
            shake = math.sin(self._t * 10.0) * 6.0

        # 尾巴
        self._draw_tail(p, cx, cy, r, bob)
        # 身体
        self._draw_body(p, cx + shake, cy, r)
        # 耳朵
        self._draw_ears(p, cx + shake, cy, r)
        # 脸
        self._draw_face(p, cx + shake, cy, r)
        p.end()

    def _draw_tail(self, p, cx, cy, r, bob):
        tail_sway = math.sin(self._t * 1.8) * 0.35 + 0.5
        path = QPainterPath()
        path.moveTo(cx - r * 0.55, cy + r * 0.75)
        path.cubicTo(
            cx - r * 1.6, cy + r * 0.5 - tail_sway * 10,
            cx - r * 1.9, cy + r * 0.2 - tail_sway * 14,
            cx - r * 1.7, cy - r * 0.25 - tail_sway * 8,
        )
        p.setPen(QPen(QColor(255, 183, 197), 10, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(path)

    def _draw_body(self, p, cx, cy, r):
        grad = QRadialGradient(QPointF(cx - r * 0.3, cy - r * 0.4), r * 1.9)
        grad.setColorAt(0.0, QColor(255, 244, 235))
        grad.setColorAt(0.75, QColor(255, 214, 224))
        grad.setColorAt(1.0, QColor(250, 190, 208))
        p.setPen(Qt.NoPen)
        p.setBrush(grad)
        p.drawEllipse(QPointF(cx, cy), r, r * 0.98)

    def _draw_ears(self, p, cx, cy, r):
        p.setBrush(QColor(255, 214, 224))
        p.setPen(QPen(QColor(250, 190, 208), 2))
        for s in (-1, 1):
            ex = cx + s * r * 0.62
            ey = cy - r * 0.72
            tri = QPainterPath()
            tri.moveTo(ex - r * 0.32, ey + r * 0.18)
            tri.lineTo(ex, ey - r * 0.42)
            tri.lineTo(ex + r * 0.32, ey + r * 0.18)
            tri.closeSubpath()
            p.drawPath(tri)
            # 内耳
            inner = QPainterPath()
            inner.moveTo(ex - r * 0.15, ey + r * 0.06)
            inner.lineTo(ex, ey - r * 0.2)
            inner.lineTo(ex + r * 0.15, ey + r * 0.06)
            inner.closeSubpath()
            p.setBrush(QColor(255, 183, 197))
            p.drawPath(inner)
            p.setBrush(QColor(255, 214, 224))

    def _eye_pair(self, cx, cy, r, dx=0.0):
        return (cx - r * 0.36 + dx, cy - r * 0.08), (cx + r * 0.36 + dx, cy - r * 0.08)

    def _draw_face(self, p, cx, cy, r):
        st = self.state
        # 眼睛
        e1, e2 = self._eye_pair(cx, cy, r)
        eye_r = r * 0.11
        pen = QPen(QColor(60, 44, 52), 2.2)
        if st == self.DONE or st == self.EATING:
            # 开心弯眼（∩ ∩）或进食眯眼（> <）
            for ex, ey in (e1, e2):
                arc = QPainterPath()
                if st == self.DONE:
                    arc.moveTo(ex - eye_r * 1.2, ey)
                    arc.cubicTo(ex - eye_r * 0.5, ey - eye_r * 1.6,
                                ex + eye_r * 0.5, ey - eye_r * 1.6,
                                ex + eye_r * 1.2, ey)
                else:
                    arc.moveTo(ex - eye_r * 1.3, ey - eye_r * 0.7)
                    arc.lineTo(ex - eye_r * 0.3, ey + eye_r * 0.7)
                    arc.moveTo(ex + eye_r * 0.3, ey + eye_r * 0.7)
                    arc.lineTo(ex + eye_r * 1.3, ey - eye_r * 0.7)
                p.setPen(pen)
                p.drawPath(arc)
        elif st == self.FAIL:
            for ex, ey in (e1, e2):
                arc = QPainterPath()
                arc.moveTo(ex - eye_r * 1.3, ey - eye_r * 0.7)
                arc.lineTo(ex + eye_r * 1.3, ey + eye_r * 0.7)
                arc.moveTo(ex + eye_r * 1.3, ey - eye_r * 0.7)
                arc.lineTo(ex - eye_r * 1.3, ey + eye_r * 0.7)
                p.setPen(pen)
                p.drawPath(arc)
        else:
            # 正常圆眼，眨眼时半闭
            blink = self._blink > 0 and self._blink < 0.18
            if blink:
                for ex, ey in (e1, e2):
                    p.setPen(pen)
                    p.drawLine(QPointF(ex - eye_r, ey), QPointF(ex + eye_r, ey))
            else:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(60, 44, 52))
                p.drawEllipse(QPointF(*e1), eye_r, eye_r)
                p.drawEllipse(QPointF(*e2), eye_r, eye_r)
                p.setBrush(QColor(255, 255, 255))
                p.drawEllipse(QPointF(e1[0] - eye_r * 0.35, e1[1] - eye_r * 0.35),
                              eye_r * 0.28, eye_r * 0.28)
                p.drawEllipse(QPointF(e2[0] - eye_r * 0.35, e2[1] - eye_r * 0.35),
                              eye_r * 0.28, eye_r * 0.28)

        # 腮红
        p.setPen(Qt.NoPen)
        blush = QColor(255, 140, 160, 110)
        p.setBrush(blush)
        p.drawEllipse(QPointF(cx - r * 0.72, cy + r * 0.18), r * 0.13, r * 0.09)
        p.drawEllipse(QPointF(cx + r * 0.72, cy + r * 0.18), r * 0.13, r * 0.09)

        # 嘴
        mouth = QPainterPath()
        p.setPen(QPen(QColor(120, 70, 80), 2.0))
        if st == self.EATING:
            # 张嘴进食
            mouth.moveTo(cx - r * 0.18, cy + r * 0.32)
            mouth.quadTo(cx, cy + r * 0.58, cx + r * 0.18, cy + r * 0.32)
            mouth.moveTo(cx - r * 0.18, cy + r * 0.32)
            mouth.quadTo(cx, cy + r * 0.34, cx + r * 0.18, cy + r * 0.32)
        elif st == self.FAIL:
            mouth.moveTo(cx - r * 0.14, cy + r * 0.42)
            mouth.quadTo(cx, cy + r * 0.22, cx + r * 0.14, cy + r * 0.42)
        elif st == self.DUP:
            # 吃惊 O 形嘴
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(120, 70, 80))
            p.drawEllipse(QPointF(cx, cy + r * 0.38), r * 0.09, r * 0.11)
            p.setPen(QPen(QColor(120, 70, 80), 2.0))
            return
        else:
            mouth.moveTo(cx - r * 0.12, cy + r * 0.34)
            mouth.quadTo(cx, cy + r * 0.44, cx + r * 0.12, cy + r * 0.34)
        p.drawPath(mouth)

        # 胡须
        p.setPen(QPen(QColor(200, 150, 160), 1.4))
        for s in (-1, 1):
            hx = cx + s * r * 0.6
            hy = cy + r * 0.1
            p.drawLine(QPointF(hx, hy), QPointF(hx + s * r * 0.35, hy - r * 0.08))
            p.drawLine(QPointF(hx, hy + r * 0.12), QPointF(hx + s * r * 0.38, hy + r * 0.16))

    # ---------------------------------------------------------------- 气泡
    def _draw_bubble(self, p, w, h):
        text = self.bubble_text or ""
        font = QFont("Microsoft YaHei", 9)
        p.setFont(font)
        fm = QFontMetrics(font)
        max_w = w - 24
        lines = self._wrap(text, fm, max_w)
        line_h = fm.height() + 3
        bw = max(max_w, max(fm.horizontalAdvance(t) for t in lines) + 18)
        bw = min(bw, w - 16)
        bh = line_h * len(lines) + 12
        bx = (w - bw) / 2.0
        by = 8.0

        # 气泡阴影与本体
        p.setPen(QPen(QColor(0, 0, 0, 40), 1))
        p.setBrush(QColor(255, 255, 255, 245))
        p.drawRoundedRect(QRectF(bx, by, bw, bh), 10, 10)
        # 指向宠物的三角
        tri = QPainterPath()
        tri.moveTo(w / 2.0 - 7, by + bh)
        tri.lineTo(w / 2.0 + 7, by + bh)
        tri.lineTo(w / 2.0, by + bh + 9)
        tri.closeSubpath()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 245))
        p.drawPath(tri)

        # 文字（最多 4 行，超出省略）
        p.setPen(QColor(60, 44, 52))
        ty = by + 7
        for i, line in enumerate(lines[:4]):
            p.drawText(QPointF(bx + 9, ty + fm.ascent()), line)
            ty += line_h
        if len(lines) > 4:
            p.drawText(QPointF(bx + 9, ty), "…")

    @staticmethod
    def _wrap(text, fm, max_w):
        lines = []
        for para in text.split("\n"):
            if not para:
                lines.append("")
                continue
            cur = ""
            for ch in para:
                if fm.horizontalAdvance(cur + ch) > max_w and cur:
                    lines.append(cur)
                    cur = ch
                else:
                    cur += ch
            lines.append(cur)
        return lines
