---
name: convert-swf-to-h5
description: "移植用户提供的旧游戏。将 Flash SWF 或 Android APK 转成可验证的 HTML5 游戏，封装 Ruffle，或把老安卓游戏适配现代 Android／ARM64。也用于恢复游戏素材、高清重绘和排查移植后的玩法、输入、画面、帧率或存档差异。"
metadata:
  version: "1.1.0"
  author: "aaron_xu"
  creation_context: "源于 Anti-SWF 的 Flash 游戏移植与旧 Android 游戏适配实践。两类游戏共享原版对照、网页实现、素材高清化与交付验证。"
---

# 旧游戏移植 · Flash 与 Android

按[移植工作流](references/workflow.md)确定原件、目标和验收范围。沿用 `convert-swf-to-h5` 安装名，Android 移植能力已合并在这里。普通网站调试、新游戏开发和通用图片放大不属于本技能。

| 当前需求 | 按需查阅 |
| --- | --- |
| 不确定文件类型、主包或资源包 | [原件清单与复核](references/intake.md) |
| Flash 时间轴、ActionScript、原生 H5 或 Ruffle | [Flash 处理流程](references/pipeline.md) · [常见错误](references/pitfalls.md) |
| Android 包、引擎、ARM64、升级安装 | [接包分流](references/android-triage.md) · [引擎适配](references/android-porting.md) · [长屏和触控](references/android-display.md) · [原名与图标](references/android-launcher.md) · [签名与旧档](references/android-release.md) |
| 两类游戏的网页移植、修复、离线或发布 | [内核、输入与界面](references/h5-port.md) · [浏览器和交付](references/h5-delivery.md) |
| 高清化、图块错位、独立动作卡顿或闪烁 | [素材与图集](references/hd-assets.md) · [动作与呈现](references/motion.md) |
| 核对原版、复现差异或交付 | [规则来源与验收](references/verification.md) · [逐步回放](references/replay.md) · [《悟空蹦蹦蹦》案例](references/escape-the-ape.md) |

下文 `SKILL_DIR` 为此文件所在目录。Python 工具需要 3.10+，只有图集检查另需 Pillow。按实际分支准备 Android SDK、Flash 工具或浏览器，案例中的数值和设备设置只适用于对应构建。

![从 Flash 或 Android 原件选择交付方式，共用原版对照和画面验收流程](docs/workflow.svg)
