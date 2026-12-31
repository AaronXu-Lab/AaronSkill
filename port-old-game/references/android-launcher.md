# 原名与桌面图标

完整 Android 移植默认处理。桌面图标、启动画面、游戏标题和游戏内 HUD 是四个独立对象。任务只涉及桌面时，尽量保持 DEX、原生库和游戏资源内容不变。

## 先确定原名与素材

1. 用 `aapt2 dump badging "$APK"` 找默认标签、各语言标签和 LAUNCHER 组件。再用 `aapt2 dump xmltree --file AndroidManifest.xml "$APK"` 核对 application、activity、activity-alias 上的 label、icon、roundIcon。别名可能覆盖应用级值。使用真实游戏内包的原名，保留各语种原有值和用户指定的更名。原名存在歧义时再询问。
2. 独立安装通常要换 applicationId，应用显示名仍保留原名。别在名称后加「64」「修复版」「离线版」或「QA」。在 APK 文件名、版本号与说明中区分分支。换标也需递增 versionCode、保持本更新链的签名。
3. 先看原图各密度和游戏内封面。多个目录可能放着同一张 90 px 图。已有合格分层就复用。仅有旧平面图时，优先从用户提供的素材恢复可辨认的主体。确需重绘时按当前环境的图像工具流程，以实际原图为参考，保留标志性轮廓、配色与表情。不要只把低清图放大，也不要给角色另加无关装饰。
4. 移除旧白框、旧圆角、圆形底板和边缘阴影，前景透明，背景不透明铺到底。图案本身的必要白色或边框保留。先对比深底和浅底，再看小尺寸。高分辨率前景、背景与单色原稿要独立留存。

## 资源接入

按 [Android 自适应图标设计](https://developer.android.com/develop/ui/compose/system/icon_design_adaptive) 处理 108 × 108 dp 的图层。主体关键轮廓优先落在中心直径 66 dp 的圆内，外侧每边 18 dp 是蒙版和动态效果余量。检查圆形下的对角细节。不要把 66 dp 和四边各 18 dp 当成同一个区域，也不要对已留白的素材再次缩小。

- 将不同密度的旧版位图放在 `res/mipmap-mdpi` 至 `mipmap-xxxhdpi`。常用尺寸为 48、72、96、144、192 px。最低系统已到 API 26 时可按需保留位图回退。自适应层如用位图，同五档对应 108、162、216、324、432 px。矢量使用 108 的 viewport 或等效尺寸。
- 使用同一个资源名。下面两个文件分别放在 `res/mipmap-anydpi-v26/ic_launcher.xml` 与 `res/mipmap-anydpi-v33/ic_launcher.xml`，工程要能解析 API 33 资源。引用的三个 drawable 需由该游戏提供。可使用不透明色值资源作为背景。优先沿用工程现有资源名，避免与原资源 ID、别名或覆盖层冲突。

```xml
<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">
    <background android:drawable="@drawable/launcher_bg"/>
    <foreground android:drawable="@drawable/launcher_fg"/>
</adaptive-icon>
```

```xml
<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">
    <background android:drawable="@drawable/launcher_bg"/>
    <foreground android:drawable="@drawable/launcher_fg"/>
    <monochrome android:drawable="@drawable/launcher_mono"/>
</adaptive-icon>
```

- 单色层靠透明度和负形表达主体，去掉大底色，保留五官、镜框等关键负空间。整张不透明灰度 PNG 被系统着色后容易只剩一块实心形状。主题颜色由系统与启动器决定。
- 清单使用 `android:icon="@mipmap/ic_launcher"`。保留或修正 `android:roundIcon` 以及启动别名引用，必要时同指已经通过圆形检查的同一资源。确认没有旧配置抢先命中。不要为换图标而改变 targetSdk、游戏初始化或存档结构。
- 检查打包后 APK，而非只看工作目录。`apk_probe.py` 报告的是 badging 选中图标及该 XML 的元素线索，未解析所有资源引用与限定符。再列出 res 内实际路径，分别执行 `aapt2 dump xmltree --file "$ICON_PATH" "$FINAL_APK"`。资源优化改变路径时通过资源表或安装后的 PackageManager 核对。

## 通过条件

- 桌面与系统应用信息页的名称正确，圆形、圆角方形及浅深主题下主体不被裁切，边缘无白底和双边框。图标在小尺寸可认。主题不可用时，检查系统加载的单色层并注明预览方式。
- 先给上一版建一笔可复核进度，再覆盖安装并重开。若图标被缓存，先通过 PackageManager 和设置页区分旧资源与桌面缓存，不要清用户数据。
- 《宫爆老奶奶》圆形预览曾裁到发簪，单色要留眼镜和笑嘴。《死亡巨石》要去掉四周白框。《地下城英雄》将桌面标与 40 个职业技能图分开迭代。前两者是裁切检查的例子，后者只有用户另提 HUD 时才做。

## 用户另行要求时

- **中文**。先检查 locale、语言表、选项和旧档，再查字库、字形图集、位图文字、动态渲染与行宽。保留占位符和换行，验证数字、重音、回退字体及高低两档资源。《悟空蹦蹦蹦》已有简繁资源，旧档的英文选项仍会盖过新默认。只有用户明确需要时才迁移历史选择，并确保手动改回后重启仍有效。不要因用户用中文沟通而改写游戏语言。
- **HUD 与操作**。保留按钮 ID、禁用状态、按下反馈和教学指示。按图集索引逐个核对图标和命中框，评估解码后内存，原资源作回退。相对摇杆需要起点、死区、松手、回中、双指与失焦测试。
- **游戏内高清化**。用户点名素材或全游戏重绘时，按[素材盘点与回填](hd-assets.md)核对原始图块、矢量控件、透明边缘和真实命中框。桌面图标更新不代表游戏界面已高清化。
- **精简与引导**。先梳理资源引用和状态事件，包含动态路径、不同分辨率、共用音频与许可。仅隐藏引导可能留下触控拦截和未完成标记。验证新档、旧档、第二局、解锁及取消流程。按资源内容和实测包体说明收益。
