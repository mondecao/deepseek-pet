# 🐾 DeepSeek 桌面小宠物

> 把 DeepSeek 网页版的**分享链接**「投喂」给一只桌面小猫，它自动下载完整会话、**去重后固化保存**为 JSON 文件——让聊天记录备份变成一件有温度的小事。

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![GUI](https://img.shields.io/badge/GUI-PySide6%20%2F%20Qt6-ffb7c5.svg)](https://doc.qt.io/qtforpython-6/)

## ✨ 特性

- 🐱 **桌面宠物**：透明置顶的小猫团子，状态动画（待机浮动 / 进食 / 开心 / 摇头 / 哭脸）+ 说话气泡，可随意拖拽
- 🍽️ **四种投喂方式**：右键/托盘粘贴、剪贴板自动侦测（可开关）、拖拽到宠物身上、浏览器书签一键投喂
- 🔁 **自动去重**：`index.json` 索引查重，同一链接只吃一次
- 📦 **固化存储**：每会话一份**官方接口完整原始 JSON** + 一份**可读 Markdown**，索引与日志全程记录
- 📂 **本地管理**：托盘查看已保存列表、打开目录、切换保存目录
- 🔒 **纯本地运行**：数据不上传任何第三方；书签服务仅监听 `127.0.0.1`

## 📸 截图

<!-- 可将实际运行截图放在这里：
![桌面宠物](docs/screenshot.png)
-->

## 🚀 快速开始

### 方式一：便携版（免安装 Python）

1. 从 [Releases](../../releases) 下载 `DeepSeekPet-便携版.zip`（PyInstaller onedir 打包，约 120MB）
2. 解压，双击 `DeepSeekPet/DeepSeekPet.exe` 即可运行

### 方式二：源码运行

要求 **Python 3.10+**（Windows）：

```bash
git clone https://github.com/<你的用户名>/deepseek-pet.git
cd deepseek-pet
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

或直接双击 `run.bat`（自动建虚拟环境并安装依赖）。

## 🎯 使用指南

### 投喂方式

| 方式 | 操作 |
|---|---|
| 🖱️ 右键 / 托盘 | 右键宠物或托盘图标 → 「投喂链接…」粘贴链接 |
| 📋 剪贴板 | 复制含 `chat.deepseek.com/share/...` 的文本，自动侦测（可开关） |
| 🎯 拖拽 | 把链接文字直接拖到宠物身上 |
| 🔖 书签 | 右键宠物 → 「复制一键投喂书签」→ 浏览器新建书签粘贴 → 在分享页点书签 |

### 宠物状态

| 状态 | 表现 |
|---|---|
| 待机 | 轻轻浮动，偶尔眨眼 |
| 进食中 | 眯眼张嘴，气泡「正在下载…」 |
| 成功 | 弯眼开心，气泡「吃到啦！N 条消息已固化」 |
| 重复 | 快速摇头，气泡「这条我吃过啦」 |
| 失败 | 哭脸 + 错误原因（链接失效 / 网络异常等） |

### 保存目录

默认 `C:\Users\<用户名>\DeepSeekPets\`（可用环境变量 `DEEPSPEAK_PET_DATA_DIR` 覆盖，或在托盘「更改保存目录」）：

```
DeepSeekPets/
├── settings.json        # 配置：保存目录 / 端口 / 剪贴板开关
├── index.json           # 会话索引（去重依据）
├── feed.log             # 运行日志
└── sessions/
    ├── <share_id>.json  # 官方接口完整原始响应（固化存储）
    └── <share_id>.md    # 人类可读 Markdown
```

## 🛠️ 技术实现

- **语言/GUI**：Python + PySide6 (Qt6) —— 透明置顶窗口、系统托盘、剪贴板监听、本地 HTTP 服务
- **数据源**：DeepSeek 官方**公开**分享接口 `GET /api/v0/share/content?share_id=<id>`（无需登录、无需浏览器扩展）
- **打包**：PyInstaller onedir 模式（免安装、无运行时解压，规避杀软误报）

```
┌────────────┐   投喂    ┌─────────────┐   urllib   ┌──────────────────┐
│ 浏览器分享页 │ ───────▶ │ 桌面小猫宠物  │ ─────────▶ │ DeepSeek 官方接口 │
└────────────┘          │ (托盘/剪贴板/ │            └──────────────────┘
                        │  HTTP 服务)   │                 │
                        └──────┬──────┘                 │ 完整对话数据
                               │ 去重 + 固化              ▼
                               └────────────▶ sessions/<share_id>.json + .md
```

## 🧪 测试

```bash
python smoke_test.py        # UI 冒烟测试（offscreen 模式）
python -X utf8 -c "..."     # fetcher 单测（解析/去重/存储/幂等，见代码注释）
```

已验证：链接解析 6/6、真实抓取 32 条消息会话、去重、索引持久化、幂等保存、onedir exe 端到端（HTTP 投喂 → 下载 → 固化 → 去重）。

## ⚠️ 声明

- **非官方项目**：与 DeepSeek 官方无任何关联，仅供个人备份学习使用
- **公开链接风险**：DeepSeek 分享链接为**公开内容**，任何持有链接者均可查看，请勿投喂含敏感信息的对话
- 抓取走官方公开接口，接口行为变化可能导致程序需适配更新

## 📄 License

[MIT](LICENSE) © 2026 deepseek-pet contributors
