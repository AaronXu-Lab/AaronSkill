# 接包、分流与常见错误

## 先看实际游戏在哪一层

不确定是否为 APK 时，先用[共用清单](intake.md)识别。存在 SWF、内包或引擎插件时，核实实际入口与启动加载顺序。需要确认 Android 身份、ELF 和签名时用 [apk_probe.py](../scripts/apk_probe.py)。

```sh
python3 "$SKILL_DIR/scripts/apk_probe.py" "$APK" --json
# 只有发现并确认条目名后，才用下列参数进一步检查
python3 "$SKILL_DIR/scripts/apk_probe.py" "$APK" --entry "$INNER_ENTRY"
```

工具使用 Python 3.10+ 标准库，默认在本机调用 Android SDK 的 `aapt2`、`apksigner` 与 `zipalign`。支持 `ANDROID_BUILD_TOOLS` 指定具体版本的目录，或 `ANDROID_HOME`、`ANDROID_SDK_ROOT` 和 PATH。macOS 可自动发现 Android Studio JBR。缺少 SDK 时 `--basic` 只读 ZIP 和 ELF，别把缺失字段当作检查通过。`--entry` 只把选定内包暂存在固定文件名下，最大 512 MiB，检查后即清理。原始外包与选中的内包各自保留摘要。运行工具应使用可信 SDK 环境，别将下载目录加入 PATH。

读结果时注意以下区别。

- `permissions` 和 `implied_permissions` 分列 AAPT2 报告的权限与它推导出的兼容权限，明确声明以原始清单为准。未显式指定 targetSdk 时，`effective_target_sdk` 按 [uses-sdk 默认规则](https://developer.android.com/guide/topics/manifest/uses-sdk-element) 用 minSdk 推算，两者都缺省时按 1 处理。字段缺失或解析报错时先核对清单。
- `engine_hints` 来自文件名和有限范围的符号字符串。每库最多读取前 4 MiB，累计最多 32 MiB。空结果不排除引擎。即便库叫 libgame.so，也可从原生导出和 Java 入口验证 Cocos2d-x 等归属。
- `zipalign_errors` 分列共享库与其他条目。PNG 等普通条目可能只缺 4 字节对齐。不能把 zipalign 失败直接归因为 ELF 页对齐，后者另查每个库的 `min_load_align`。原版错误不等于新构建也会出错。

| 观察到的情况 | 下一步 |
| --- | --- |
| 无根清单，但有 base、config、OBB | 当作容器清点，先还原同包名、版本、签名和设备配置的一套输入。保留 OBB 文件名、路径、压缩与加载约定。不要只改 base 后混装不同签名的 split。 |
| 外层有清单、有自己的入口，另含较大的 APK | 对照内外包的真实版本、证书、入口、资源、DEX 和 ELF。查外层入口是否仅负责释放/安装。确认游戏主体后只用必要输入。 |
| 主体自身有完整游戏数据，assets 还含短信或支付 APK | 分析调用链，避免把附属安装器当作游戏。应移除废弃服务时还要处理启动注册、回调与依赖，不要自动运行其安装器。 |
| 根目录没有标准原生库 | 查 `System.loadLibrary`、`System.load`、JNI 方法、assets 中的解包逻辑和 ABI split。确认游戏循环、渲染与存档都在 Java 后，再走 Java 路线。 |
| arm64-v8a 目录存在 | 核对 ELF 类型、实际被加载的库、递归依赖、动态加载与渲染入口。边缘 SDK 缺少 64 位版本不代表核心也要重写。 |

早期《悟空蹦蹦蹦》分发包的外层只有分发逻辑，游戏在 `assets/applications/package.apk`，版本 1.1.2。后续收到的 `APE-arm64.apk` 已是独立兼容版，检查没有内嵌 APK。先查当前文件，别照旧路径重复解包。文件名里的 mod/unlimited 和证书显示名均无法证明是否改过内容。《地下城英雄》的 `assets/huafubao.apk` 与《宫爆老奶奶》的支付宝内包则是附属组件。遇到多个可信候选且选错会改变游戏版本、语言或存档时，先问用户。

## 风险检查只报告可证实的结论

- 分清清单声明、可达代码与实际行为。检查导出组件、自动初始化、短信/电话、联系人、设备标识、下载与安装，以及相关原生接口。用 `aapt2 dump xmltree --file AndroidManifest.xml "$APK"` 看清单，用本机解码工具沿调用点确认用途。签名通过说明包可按该证书验证，原版身份另需可信证书指纹或同版本对照。
- 《宫爆老奶奶》原包有 Android Debug 证书、附带支付包与短信计费调用链。结论限于存在风险，不声称启动即扣费或已定位系统告警原因。优先构建隔离的离线候选，按白名单复用必要资源，核验最终包的组件、权限、依赖和运行日志。仅删权限可能留下会崩溃的初始化路径。
- 不自动上传样本、关闭平台保护、执行附件脚本或在用户实体机试装来路存疑的包。测试支付或余额时用受控本地测试数据，隔离于交付版。遇到强依赖账号、云端资产或正版授权的路径，说明缺失依赖与可保留的离线范围。

## 症状 → 首个检查点 → 复测

取同一时间段的安装结果、首个异常及其原因链、进程和画面。安装时和渲染时的错误分开记录。不要在共享设备清空全局 logcat。下面的错误名是排查入口，实际处理以目标环境为准。

| 症状 | 先查 | 修复后复测 |
| --- | --- | --- |
| `INSTALL_FAILED_DEPRECATED_SDK_VERSION` | 安装设备对旧 target 的下限。例如 Android 15 全新安装要求 target 至少 24。提高 target 同时核对导出组件、存储与系统行为变化。 | 不加绕过选项正常安装，冷启、正常保存和恢复。 |
| `INSTALL_FAILED_OLDER_SDK` | minSdk 是否比设备 API 高，代码和依赖是否真的需要该 API。 | 在承诺的最低环境运行相关路径。 |
| `INSTALL_FAILED_NO_MATCHING_ABIS` | 是否误拿 x86、缺少 ABI split 或仅有 ARMv7。查实际 ELF 及设备 abilist。 | 纯 ARM64 冷启并触发延迟加载库的关卡。 |
| `INSTALL_FAILED_MISSING_SPLIT`、资源缺失 | 版本配套、split 名、ABI、语言与资源大小写、OBB 位置。 | 同一套包安装，断网首次进关。 |
| `INSTALL_FAILED_UPDATE_INCOMPATIBLE`、`VERSION_DOWNGRADE` | 已装包的包名、签名证书、版本号与发布基线。 | 找正确签名或另设独立应用。不要用卸载或降级掩盖不匹配。 |
| `INSTALL_PARSE_FAILED_MANIFEST_MALFORMED`、`SecurityException` | 组件 exported、authority、Intent、旧的公开读写模式及运行时权限调用。 | 正常启动、调用所需组件、后台恢复。 |
| `UnsatisfiedLinkError`、`dlopen failed`、`SIGBUS` | 首个缺失依赖、ELF 类别、16 KB 对齐、JNI 名称/签名、压缩方式和 mmap 偏移。 | 在两种页大小设备实际加载所有必需库。 |
| `NoClassDefFoundError`、`VerifyError`、标识符为空 | 残留旧广告/网络引用、DEX 分包、类加载、Smali 参数宽度和空返回值处理。 | 从冷启动走到菜单，验证在线功能不可用时不会卡住。 |
| 有帧提交仍黑屏，或切后台后黑屏 | Surface 尺寸、EGL 上下文与纹理重建、FBO 完整性、可见输出和生命周期。 | 截取实际画面，操作一次并观察响应，再前后台切换两轮。 |
| 菜单能进，首局或首次技能崩溃 | 查首条损坏的资源引用、间接分支、回调或音频初始化失败。 | 复现同一动作，再跑第二局和另一个职业/地图。 |
| 看得到按钮，按下无效 | 可见位置与实际命中框、隐藏弹窗焦点、过场状态、上一手势的 pointer ID。 | 用物理屏幕坐标点击，测试按住转向后弹窗、取消、超时和再进入。 |

平台依据见 [Android 15 安装限制](https://developer.android.com/about/versions/15/behavior-changes-all)、[Android ABI](https://developer.android.com/ndk/guides/abis)、[AAPT2](https://developer.android.com/tools/aapt2)。按用户目标系统核对当代规则，不把案例 target 或工具版本写成统一门槛。
