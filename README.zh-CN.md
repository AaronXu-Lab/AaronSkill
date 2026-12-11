<p align="center">
  <strong>中文</strong> · <a href="./README.md">English README</a>
</p>

<p align="center">
  <img src="./assets/readme/hero.svg" width="100%" alt="AaronSkill：一组可直接安装的实用 Agent Skills">
</p>

<p align="center">
  <strong>把真实工作流封装成可发现、可验证、可复用的 Agent Skills。</strong>
</p>

<p align="center">
  设计系统 · UI/UX · 品牌资产 · Figma 工具 · Skill 工程 · 内容工作流
</p>

## 一条命令安装

```bash
npx skills@latest add AaronXu-Lab/AaronSkill
```

安装器会发现仓库中所有包含 `SKILL.md` 的技能，并让你选择需要安装的项目。只查看可用技能：

```bash
npx skills@latest add AaronXu-Lab/AaronSkill --list
```

安装单个技能：

```bash
npx skills@latest add AaronXu-Lab/AaronSkill \
  --skill aw-design-md-author
```

全局安装到 Codex：

```bash
npx skills@latest add AaronXu-Lab/AaronSkill \
  --skill aw-design-md-author \
  --agent codex \
  --global
```

> `skills` CLI 默认在项目范围安装；添加 `--global` 可供所有项目使用。交互式安装默认推荐软链，使用 `--copy` 才会创建独立副本。

## Skills

### 本地仓库软链安装

在本地仓库执行以下命令，检查所有一级 Skill 目录并补齐到 `~/.agents/skills` 的软链（包含 Working On 和不再维护的 Skill）：

macOS 用户也可以直接双击根目录的 `link-skills.command`，运行完成后按回车关闭结果窗口。

```bash
python3 link-skills.py
```

脚本按自身位置定位仓库，可从任意工作目录运行；重复运行会跳过正确的软链。同名实体目录、文件或指向其他位置的软链会保留并报告冲突，退出码为 `1`。

添加 `--prune` 可清理解析后指向本仓库一级目录、名称相同且已无 `SKILL.md` 的失效软链；其他仓库的软链及普通文件、目录会保留。

预览变更、清理失效软链，或指定其他全局目录：

```bash
python3 link-skills.py --dry-run
python3 link-skills.py --prune --dry-run
python3 link-skills.py --prune
python3 link-skills.py --target ~/.codex/skills
```

目前共收录 **15 个 Skill**，按主要用途分为元 Skill、工具类、资源获取和设计支撑；另设 Working On 分组，并单独标记不再维护的 Skill。

### 元 Skill

用于创建、升级和规范化其他 Skill 的元能力。

| Skill | 版本 | 它解决什么问题 | 关键边界 |
| --- | --- | --- | --- |
| [`aw-meta-skill`](./aw-meta-skill/) | `1.9.1` | 创建或更新任何 Skill，完整替代 `skill-creator` 作为统一入口 | 按变更范围读取与验证；Markdown 为执行事实源，SVG 细则按需加载 |

### 工具类

面向明确输入与结果的实用工作流，帮助完成资产加工、内容处理或专项工程任务。

| Skill | 版本 | 它解决什么问题 | 关键边界 |
| --- | --- | --- | --- |
| [`aw-clash-network-doctor`](./aw-clash-network-doctor/) | `1.12.0` | 独立清理 Claude；macOS 持续提升目标网站分数；Android 沿用四块诊断 | 多配置先明确目标；将已授权目标的缺失应用规则补入持久 overlay 与更新入口，验收优先级、核心加载及新应用连接；IPKK、Net.Coffee、CLIS 三站分数分别前后对照 |
| [`aw-logo-asset-cook`](./aw-logo-asset-cook/) | `1.4.0` | 整理 SVG 资源组或经评估重绘的图片，生成基础资源与经验证的平台图标，同一场景保持统一构图 | 仅使用明确输入；留白和补色分别授权；临时生成验证后才替换受管文件 |
| [`aw-mail-read-later`](./aw-mail-read-later/) | `1.1.1` | 从 Outlook 的 `Read Later` 文件夹推荐、阅读、总结或翻译一项内容 | 手动一次处理一项；归档或移除邮件前必须得到用户确认 |
| [`aw-tiered-task-dispatch`](./aw-tiered-task-dispatch/) | `1.9.0` | 主会话直接完成只读研究，在 Codex 或 Claude 按剩余不确定性、影响范围与协调复杂度派发实施任务 | 已定局部执行低档，实质设计或协调中档；关键方案先澄清，历史只加权；模型按系列最新可用解析，用户指定优先；执行会话独立校验且互不通信；三档使用独立分支/worktree 与端口，完整需求 rebase 后持仓库锁一次本地合入；主会话派发即结束，执行会话自行验证、整合与回报 |
| [`convert-swf-to-h5`](./convert-swf-to-h5/) | `1.0.0` | 将有权移植的旧 SWF 游戏转成可在浏览器运行的 HTML5，或用 Ruffle 封装 | 保留原始输入，对照 SWF 验证玩法和浏览器交付 |
| [`rewrite-like-aaron`](./rewrite-like-aaron/) | `1.1.1` | 将 AI 中文草稿改写为 Aaron 当前的博客文风 | 保留事实与立场；限制口头禅、反问和中英混写的表面模仿 |

### 资源获取

负责从外部来源检索、验证、筛选并整理可用资源。

| Skill | 版本 | 它解决什么问题 | 关键边界 |
| --- | --- | --- | --- |
| [`aw-comic-dossier-packer`](./aw-comic-dossier-packer/) | `1.1.0` | 收集漫画封面、整理来源介绍、生成小红书封面与最终档案 | 高清化需确认费用；社媒图使用原创视觉而非复刻封面 |
| [`aw-logo-finder`](./aw-logo-finder/) | `1.2.0` | 查找并核验品牌或产品 Logo，匹配参考图并导出 WebP | 导出前审图，用户要求先审阅时暂停 |

### 设计 · 支撑

为设计系统、组件实现和设计交付提供基础设施、规范与工程支撑。

| Skill | 版本 | 它解决什么问题 | 关键边界 |
| --- | --- | --- | --- |
| [`aw-design-md-author`](./aw-design-md-author/) | `1.7.0` | 按 Google Labs 规范创建、审查和维护完整的 `DESIGN.md` 视觉契约 | 保护所有权与纯注释边界；官方验证不可用时如实报告；不代替代码或 Figma |
| [`aw-design-token-consistency-auditor`](./aw-design-token-consistency-auditor/) | `0.9.0` | 比较 Figma Variables、`DESIGN.md` 和 CSS/Less Token | 只生成审计证据，不自动改写 Token |
| [`mg-import-fix`](./mg-import-fix/) | `1.9.0` | 准备 MasterGo/Figma 对比测试页，修复 MG 和 ZIP 导入还原问题 | 依赖 MasterGo2Figma 项目及其测试流程，最终效果由用户验收 |

### Working On

正在持续完善的 Skill，保留独立目录，可按需安装和使用。

| Skill | 版本 | 它解决什么问题 | 关键边界 |
| --- | --- | --- | --- |
| [`temp-local-service-doctor`](./temp-local-service-doctor/) | `1.1.1` | 启动本地多服务并定位端口、接口与页面加载故障 | 优先复用现有入口；确认进程归属；以调用链和目标页面验证结果 |
| [`temp-small-improves`](./temp-small-improves/) | `1.2.0` | 按顺序检测 66 项界面、动效、排版、颜色、无障碍、布局与文案的小型优化 | 仅用户主动点名时调用；合并重合检查，只处理有证据支持的最小改动 |

Working On 也跟踪 `temp-prd-verifier`，它在本仓库暂无可安装目录。

### 不再维护

以下 Skill 保留在仓库中供已有使用者参考，但不再主动演进或纳入新能力建设。

| Skill | 版本 | 状态 |
| --- | --- | --- |
| [`aw-figma-component-governance`](./aw-figma-component-governance/) | `0.10.0` | 不再维护 |

## 这些 Skill 如何工作

```text
真实需求
   │
   ├─ 读取项目、来源与环境约束
   │
   ├─ 执行窄范围、可追溯的工作流
   │
   ├─ 在高风险或高成本动作前停下确认
   │
   └─ 用 lint、结构化报告或结果回读完成验证
```

仓库里的 Skill 倾向于把脆弱、重复的步骤放进 `scripts/`，把规则和 schema 放进 `references/`，并让 `SKILL.md` 保持为清晰的执行入口。

## 仓库结构

```text
<skill-name>/
├── SKILL.md              # 触发说明与完整工作流
├── scripts/              # 可重复执行的确定性工具（按需）
├── references/           # schema、规范与运行手册（按需）
└── fixtures / graders    # 评测资产（按需）
```

`skills` CLI 会递归发现仓库中的 `SKILL.md`，因此每个一级目录都可以作为独立技能安装。

## 使用前先看依赖

设计主流程和独立设计工具在 [Design-Agent](https://github.com/AaronXu-Lab/Design-Agent) 中维护，需要单独安装。主流程入口为 `aw-design-orchestrator`；`aw-component-advisor` 通过手动启动的 [AaronUI-Web 知识 MCP](https://github.com/AaronXu-Lab/AaronUI-Web/tree/main/mcp) 提供 guidance/audit。本轮仅覆盖 `component/dialog`，Gallery 展示范围更广。旧 `aw-component-checker` 仅为弃用转发入口，无组件规则兜底；其余设计支撑 Skill 与 `aw-meta-skill` 仍在本仓库。

每个 Skill 的依赖不同。调用前请阅读对应 `SKILL.md`：

- Figma 等外部工具流程需要对应应用、权限或授权状态。
- 图片高清化需要 Gemini API Key，并可能产生 API 费用。
- 网页检索、GitHub 源码验证和远程发布需要网络访问。
- 标注为 optional 的 Skill 缺失时应降级执行，而不是伪造能力。

## 开发与验证

修改 Skill 后，至少检查 frontmatter 与目录结构：

```bash
python /path/to/skill-creator/scripts/quick_validate.py ./<skill-name>
```

如果 Skill 自带脚本、测试或 grader，还应运行对应验证。不要把成功加载 `SKILL.md` 当作工作流已经通过验证。

## 更新

通过 `skills` CLI 安装后，可以更新全部或指定 Skill：

```bash
npx skills@latest update
npx skills@latest update aw-design-md-author
```

更多安装选项参见 [`skills` CLI](https://github.com/vercel-labs/skills)。
