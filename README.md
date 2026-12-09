# AI Answer Overlay · AI 辅助答题悬浮窗

![Platform](https://img.shields.io/badge/platform-Windows-0078D4)
![Python](https://img.shields.io/badge/python-3.10--3.12-3776AB)
![License](https://img.shields.io/badge/license-MIT-green)

一个常驻 Windows 桌面的答题辅助悬浮窗：

**按 `F8`（或点按钮）→ 悬浮窗自动隐藏 → 截取当前屏幕 → 本地中文 OCR → 调用 DeepSeek API → 按题号显示答案和简短解析。**

不用再截图、切到聊天窗口、上传图片、等待回复、复制答案再切回来。适合日常练习、作业自查和 AI 辅助学习。

![界面演示](docs/screenshot.png)

> 截图使用模拟题目和本地 mock 接口生成，不含真实账号、API Key 或个人信息。

---

## ⚠️ 使用边界

- 这是**学习辅助工具**，不是考试作弊工具。
- 请只在日常练习、开卷作业、课后自查等允许使用 AI 的场景中使用。
- **考试、闭卷测验、禁止使用 AI 的作业，请不要使用。**
- AI 会答错，OCR 也会读错；最终答案请自己核对。
- 本项目与学习通/超星、DeepSeek 官方均无关联。

---

## 为什么做这个

把题目截图发给 AI，再复制答案回来，通常要经历：

```text
截图 → 切换窗口 → 粘贴 → 等待 → 复制答案 → 切回题目
```

题目一多，大部分时间都耗在窗口切换和重复操作上；截图里的文字还可能被压缩、裁切，AI 读不全。

这个项目把流程压缩成一次按键：

```text
F8 → 2~5 秒 → 悬浮窗里直接看到题号、答案、解析 → 点一下复制
```

同时利用 DeepSeek 的语言理解能力，纠正一部分 OCR 错字、补全被截断的选项，并按题号整理输出。

---

## 正确率是怎么提高的

> 先说清楚：**不能保证 100% 正确**。这里做的是减少 OCR 噪声、让模型输出更结构化、并提供可核对的信息。

### 1. OCR 前处理与行合并

- 使用 RapidOCR（ONNX Runtime）本地识别中文，不经过第三方 OCR 接口。
- 按文字框的纵向重叠合并成行，按阅读顺序排列。
- 过滤截图左侧答题卡里的孤立数字，避免它们被拼进题干，形成 `3 下列哪一项...` 这类噪声。
- 过滤低置信度文字框，减少乱码。

### 2. 结构化提示词

发给模型的不是一句“帮我答题”，而是一套明确规则：

- 只找出真正的题目，忽略导航栏、按钮、页眉页脚、账号信息；
- 题号优先使用页面显示的“第 X 题”；
- 忽略“2.3”这类进度数字和答题卡数字；
- OCR 丢了选项字母时，按选项出现顺序补 A/B/C/D；
- 单选给字母 + 选项内容，多选给全部字母，判断给“正确/错误”；
- 缺少图片、选项被截断时，明确输出“无法确定”；
- 输出严格 JSON，包含 `number`、`type`、`question`、`answer`、`explanation`。

模型返回后再做一层本地校验：解析 JSON、排序题号、限制题量、异常时给出可读错误。

### 3. 模型选择

- `deepseek-chat`：默认，速度快，适合大多数选择、判断、填空。
- `deepseek-reasoner`：推理更强，适合复杂计算题，但明显更慢。
- 温度设为 `0.1`，减少自由发挥。

### 4. 把“核对”做进界面

- 每道题都带一句不超过 60 字的解析；
- 可以点“查看识别文本”，看到 OCR 原文；
- 可以打开最近一次截图，确认题目有没有被截全；
- 答案由你复制和判断，而不是盲目自动提交。

### 5. 它做不到的

- 图片题、几何图、公式截图、听力题：OCR 读不到图里的内容，答案可能不准；
- 字太小、对比度太低、页面被遮挡：识别率会下降；
- 模型本身也可能答错；
- 不支持自动点击、自动提交、绕过监考或破解平台。

---

## 功能

- **一键读题**：全局快捷键 `F8`，也可点悬浮窗按钮。
- **自动隐藏再截图**：悬浮窗先变透明，避免把自己识别进去。
- **本地中文 OCR**：RapidOCR + ONNX Runtime，不上传截图。
- **按题号显示答案**：单选、多选、判断、填空、简答、计算题。
- **答案 + 解析**：先给答案，再给一句解析，方便核对。
- **单题复制**：格式 `第1题：A. xxx`。
- **识别文本查看器**：查看 OCR 结果，打开最近截图。
- **可调设置**：API Key、模型、快捷键（F8/F9/F10）、截图范围、透明度。
- **可拖动、可收起**：窗口置顶；点「–」收成小横条。
- **单实例**：重复启动不会开多个窗口。
- **本地日志**：出问题看 `logs/app.log`。
- **无遥测、无账号系统、无云端存储**。

---

## 工作流程

```text
F8 / 点击按钮
      │
      ▼
悬浮窗 alpha=0（避免截到自己）
      │
      ▼
mss 截取当前屏幕（或全部屏幕）
      │
      ▼
RapidOCR 本地识别中文
      │
      ▼
过滤低置信度 / 左侧导航数字，按行合并
      │
      ▼
把纯文本发给 DeepSeek API（JSON 模式）
      │
      ▼
解析 {"questions":[...]}，按题号显示
```

- 截图只在本机内存和 `runtime/last_capture.png` 中处理。
- 发给 DeepSeek 的只有 OCR 文字，不包含截图本身。
- 没有向任何第三方发送设备信息、账号信息或使用统计。

---

## 快速开始

### 环境要求

- Windows 10 / 11（x64）
- Python 3.10 – 3.12，推荐 3.11
- 一个 DeepSeek API Key（需要账户余额）

### 1. 安装依赖

下载或克隆项目后，双击：

```text
install.bat
```

脚本会创建 `.venv`，并安装 CustomTkinter、RapidOCR、ONNX Runtime、OpenCV、mss、Pillow、requests 等依赖。

首次安装需要下载约 150–300 MB，视网络情况可能需要几分钟。脚本会先试官方 PyPI，失败后自动尝试清华镜像。

### 2. 配置 API Key

1. 打开 <https://platform.deepseek.com/api_keys> 创建 Key；
2. 双击 `run.bat` 启动；
3. 点右上角 **⚙**；
4. 粘贴 Key →「测试连接」→「保存」。

> Key 只保存在本机 `config.json`，该文件已被 `.gitignore` 排除，不会进入仓库或压缩包。

### 3. 使用

1. 浏览器打开题目页面，让题目显示在屏幕上；
2. 按 **`F8`**；
3. 等 2–5 秒，悬浮窗按题号显示答案；
4. 点每道题右侧的「复制」。

---

## 设置说明

| 设置 | 说明 |
| --- | --- |
| API Key | DeepSeek 密钥，保存在本机 |
| API 地址 | 默认 `https://api.deepseek.com`，一般不用改 |
| 模型 | `deepseek-chat` 更快；`deepseek-reasoner` 更强但更慢 |
| 全局快捷键 | `F8` / `F9` / `F10`，冲突时换一个 |
| 截图范围 | 当前屏幕 / 全部屏幕（多显示器） |
| 悬浮窗透明度 | 75%–100%，默认 100% 最清晰 |

窗口操作：

- 拖动顶栏移动位置，退出时记住；
- 点「–」收起，点「+」展开；
- 点「⚙」设置；
- 点「×」退出；
- 点「查看识别文本」查看 OCR 原文；
- 点「清空」回到待读题状态。

---

## 隐私与安全

这是本项目最在意的部分之一。

### 不会进入仓库的内容

以下内容都被 `.gitignore` 排除，也不会出现在源码压缩包里：

```text
config.json        # 你的 API Key 和窗口设置
.venv/             # 本地 Python 环境
logs/              # 本地日志
runtime/           # 最近一次截图
dist/              # 本地构建产物
```

### 数据流

- **截图**：只在本机 `runtime/last_capture.png`，每次覆盖；
- **OCR**：本地 RapidOCR，不调用云端 OCR；
- **发给 DeepSeek 的内容**：只有 OCR 出来的文字；
- **不发送**：截图、文件名、账号、设备信息、使用统计；
- **API Key**：只存在本机 `config.json`，请求时放在 Authorization 头里；
- **日志**：只记录时间、行数、耗时、错误信息，不记录 Key。

### 提交前自查

如果你要 fork 或二次开发，提交前请确认：

```bash
git status
git diff --cached
```

不要提交 `config.json`、`.env`、日志、截图或任何带 Key 的文件。

---

## 常见问题

### 按 F8 没反应

- 看底部状态是否提示“F8 被占用”，在设置里换成 F9 或 F10；
- 也可以直接点「读取题目」；
- 如果状态是“需要配置 API Key”，先填 Key。

### 提示“没有识别到文字”

- 确认题目在当前屏幕可见，没有被其他窗口遮挡；
- 多显示器时，把截图范围改成“全部屏幕”；
- 点「查看识别文本」→「打开截图」，检查截到的画面；
- 把浏览器页面放大到 110%–125% 再试。

### 401 / API Key 无效

- Key 复制错误、过期或带了空格；
- 到 DeepSeek 控制台重新创建，粘贴后点「测试连接」。

### 402 / 余额不足

- DeepSeek 账户需要充值，按平台提示处理。

### 429 / 请求太频繁

- 等十几秒再按 F8，不要连续快速点击。

### OCR 读错字、选项字母丢了

- 这是 OCR 的正常误差，模型会结合上下文尽量纠正；
- 点「查看识别文本」看原文；
- 复杂公式、图片题建议直接看原题。

### 第一次读题比较慢

- 第一次会加载 OCR 模型；程序启动时已在后台预加载；
- 通常点按钮时已经就绪。

### 双击 run.bat 没反应

- 改用 `run-debug.bat`，会保留命令行并显示错误；
- 查看 `logs/app.log`；
- 依赖没装好时，重新运行 `install.bat`，或删除 `.venv` 后重装。

### 提示“答题助手已经在运行”

- 程序是单实例的；
- 如果找不到窗口，在任务管理器结束 `pythonw.exe` 后重开。

---

## 项目结构

```text
ai-answer-overlay/
├─ app.py                # 悬浮窗、读题流程、设置
├─ config.py             # 配置读写
├─ ai.py                 # DeepSeek API、提示词、JSON 解析
├─ ocr.py                # RapidOCR 封装、行合并、噪声过滤
├─ screen.py             # mss 截图
├─ hotkey.py             # 全局快捷键
├─ logging_utils.py      # 日志
├─ requirements.txt      # 固定依赖版本
├─ install.bat           # 一键安装
├─ run.bat               # 启动（无命令行窗口）
├─ run-debug.bat         # 调试启动（保留命令行）
├─ config.example.json   # 配置示例
├─ assets/icon.ico       # 图标
├─ docs/screenshot.png   # 界面演示
├─ tests/test_core.py    # 核心逻辑单元测试
└─ tools/
   ├─ make_sample.py     # 生成模拟题目图片
   └─ ocr_test.py        # OCR 独立测试
```

运行时生成（不提交）：

- `config.json`
- `logs/app.log`
- `runtime/last_capture.png`

---

## 开发与测试

```bash
# 单元测试
.venv\Scripts\python.exe -m unittest discover -s tests -v

# 生成模拟题目图
.venv\Scripts\python.exe tools\make_sample.py

# OCR 独立测试
.venv\Scripts\python.exe tools\ocr_test.py
```

技术栈：

- Python 3.11
- CustomTkinter
- mss
- RapidOCR + ONNX Runtime
- OpenCV
- DeepSeek Chat Completions API（OpenAI 兼容格式）

---

## English Overview

A Windows always-on-top overlay for AI-assisted study and self-checking. Press `F8`, and it captures the screen, runs local Chinese OCR, asks the DeepSeek API for numbered answers with short explanations, and displays the result in the overlay. It is designed to reduce repetitive screenshot/copy-paste work and to handle noisy OCR text with a structured JSON prompt. It does not include API keys, personal data, telemetry, or exam-bypassing features.

**Use it for practice and review only. Do not use it in closed-book exams.**

---

## License

[MIT](LICENSE)

DeepSeek, 学习通, 超星 and other product names are trademarks of their respective owners. This project is not affiliated with them.
