# -*- coding: utf-8 -*-
"""冒烟测试：offscreen 平台下实例化宠物控件、切换状态、渲染帧，验证 UI 代码不崩。"""
import os
import sys

LIBS = os.path.abspath(os.path.join(os.getcwd(), "..", ".pet_test", "libs"))
if os.path.isdir(LIBS):
    sys.path.insert(0, LIBS)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])

from pet_widget import PetWidget  # noqa: E402

pet = PetWidget()
pet.show()

# 各状态渲染一帧，验证绘制不崩
for state in (PetWidget.IDLE, PetWidget.EATING, PetWidget.DONE,
              PetWidget.DUP, PetWidget.FAIL):
    pet.set_state(state, "测试气泡文案：这是一条足够长的中文气泡消息，用来验证换行逻辑是否正常工作")
    img = pet.grab()
    assert not img.isNull()
    print("state OK:", state)

# 长文本换行
lines = PetWidget._wrap("这是一段超长的没有空格的中文文本需要验证按字符换行是否正常工作并且不溢出", 
                        pet.fontMetrics(), 150)
assert len(lines) >= 2
print("wrap OK:", len(lines), "行")

# 拖放事件类型验证（不实际触发，仅验证 Qt API 存在）
print("dragEnterEvent:", hasattr(pet, "dragEnterEvent"))
print("dropEvent:", hasattr(pet, "dropEvent"))

# main.py 关键组件可导入（不启动）
import main  # noqa: E402
from main import FetchWorker, SavedDialog  # noqa: E402
print("main 模块导入 OK")

# Qt.UserRole 兼容性
from PySide6.QtCore import Qt  # noqa: E402
print("Qt.UserRole:", Qt.UserRole)

# 托盘 API
from PySide6.QtWidgets import QSystemTrayIcon  # noqa: E402
print("QSystemTrayIcon:", QSystemTrayIcon)

# fetcher 回归（快速，用本地已下载数据模拟不需要网络）
from fetcher import extract_share_id  # noqa: E402
assert extract_share_id("https://chat.deepseek.com/share/li39uuk3bdy82d2g66") == "li39uuk3bdy82d2g66"
print("fetcher 回归 OK")

print("ALL SMOKE TESTS PASSED")
