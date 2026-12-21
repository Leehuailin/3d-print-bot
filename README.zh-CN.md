[English](README.md)

# 3D Print Manager

一个用于管理共享 3D 打印机排队队列的 Discord 机器人。用户通过斜杠命令提交打印任务，任务以状态卡片的形式在公开频道中跟踪，完成后自动归档。整个服务由单个 Python 文件（`bot.py`）实现，部署于 Render 免费档，并通过外部定时请求保持在线。

## 概述

社团和实验室的共享打印机通常靠群聊消息协调排队，顺序难以追踪。本项目在 Discord 内提供结构化、可视的队列：

1. 用户使用 `/print` 命令提交任务并附上模型文件；
2. 弹窗表单收集打印材料与数量；
3. 任务以排队卡片形式发布到频道，显示文件、状态、材料、数量与提交人；
4. 操作者开始打印时点击「Start Printing」，卡片状态原地更新；
5. 打印完成后点击「Printing Complete」，机器人提醒提交人取件，将卡片从队列频道移除，并转发一份到归档频道（`#print-history`）。

系统不使用数据库，队列状态保存在卡片消息本身，通过按钮交互更新。

## 演示

一分钟演示提交与排队流程：[在 YouTube 观看](https://www.youtube.com/watch?v=jebYgaO5MPY)
（[English version](https://www.youtube.com/watch?v=j3UnyEOwinw)）。
模拟界面演示带旁白，非真实录屏。

## 功能

- `/print` 斜杠命令，模型文件为必填附件
- 弹窗表单填写材料与数量
- 每个任务一张公开排队卡片（文件、状态、材料、数量、提交人）
- 「Start Printing」按钮：原地更新卡片状态
- 「Printing Complete」按钮：提醒提交人、删除队列卡片、将完成卡片转发至归档频道
- 内置 Flask 保活端点，适配免费档托管（见「架构」）

## 架构

| 组件 | 职责 |
|---|---|
| Discord 机器人（`discord.py`） | 斜杠命令、弹窗表单、排队卡片与按钮处理；连接 Discord 网关 |
| Flask 保活页 | 在同一进程的后台线程中响应 `GET /`，使托管平台将其识别为存活的 Web 服务 |
| Render（免费 Web Service） | 托管进程；从本仓库自动部署；保存环境变量 |
| UptimeRobot | 每 5 分钟请求保活页，防止免费实例休眠 |

```
Discord 服务器 ──► Render 上的 bot.py ──► Discord 网关
                      ├─ discord.py：/print、弹窗、排队卡片
                      └─ Flask：GET / 保活页
UptimeRobot ──每 5 分钟 HTTP 请求──► 保活页
GitHub 仓库 ──自动部署──► Render
```

仓库中不保存任何密钥。机器人 token 与归档频道 ID 在运行时从环境变量读取（见「部署」）。

## 部署

### 1. 创建 Discord 应用

1. 在 [Discord Developer Portal](https://discord.com/developers/applications) 创建应用并添加机器人，复制 bot token。
2. 启用 **Message Content** 特权网关意图（privileged gateway intent），无需其他特权意图。
3. 以 `bot` 与 `applications.commands` 两个 scope 将机器人邀请至目标服务器，权限仅需：View Channel、Send Messages、Embed Links。
4. 创建归档频道（如 `#print-history`）；在 Discord 设置中开启开发者模式后，复制该频道 ID。

### 2. 环境变量

| 变量 | 说明 |
|---|---|
| `DISCORD_TOKEN` | Developer Portal 中的 bot token。切勿提交至仓库。 |
| `ARCHIVE_CHANNEL_ID` | 接收完成卡片的归档频道 ID。 |
| `PORT` | 保活页端口。Render 自动设置；本地默认 `8080`。 |

### 3. 本地运行

```bash
pip install -r requirements.txt
DISCORD_TOKEN=... ARCHIVE_CHANNEL_ID=... python bot.py
```

### 4. 部署到 Render

1. 从本仓库创建新的 **Web Service**（Python 3 运行时，免费实例）。
2. Build command：`pip install -r requirements.txt`
3. Start command：`python bot.py`
4. 添加上表中的环境变量。
5. 验证服务 URL 返回 `3D Print Bot is running smoothly!`，且机器人在 Discord 中显示在线。

### 5. 保活监控

Render 免费档在约 15 分钟无网页访问后会将实例休眠，机器人随之离线。需在 UptimeRobot 中为服务 URL 配置 HTTP(S) 监控：

- **检查间隔：5 分钟**
- **超时：60 秒**

运维说明：早期配置为 14 分钟间隔、30 秒超时。14 分钟与 15 分钟休眠阈值之间仅 1 分钟余量，无法吸收调度抖动；实例一旦休眠，约 50 秒的冷启动时间超过 30 秒检查超时，监控持续报告 503 数月之久，而服务本身并无故障。调整为 5 分钟 / 60 秒后，两个参数均留有充足余量，机器人此后保持在线。

## 已知限制

- **状态存于消息而非数据库。** 服务重启后，已有卡片的按钮可能失效，内存中记录的提交人信息（用于完成提醒）也可能丢失；重启后新提交的任务不受影响。
- **模型文件链接会过期。** 卡片链接指向 Discord 附件 URL，该链接为有时效的签名链接。应在任务提交时下载文件，不应依赖卡片（含归档卡片）长期保存。
- **单一归档频道。** 每次部署仅配置一个 `ARCHIVE_CHANNEL_ID`；若机器人服务多个服务器，所有完成卡片均归档至同一频道。
- **无权限门控与取消功能。** 能看到队列频道的成员均可点击按钮；目前无取消操作与打印时长估算，以上为后续可扩展项，非现有功能。
- **免费档冷启动。** 若保活请求中断，实例将休眠，机器人离线直至下一次请求唤醒（约 1 分钟）。

## 技术栈

Python · discord.py 2.3.2 · Flask 3.0.0 · Render · UptimeRobot

## 关于

本项目于 2026 年 4 月开发，用于管理学生社团共享打印机的排队队列。2026 年 12 月对部署进行了端到端复验（提交、状态更新、完成提醒与归档），修正了上述保活配置，并将代码与文档整理为公开版本。
