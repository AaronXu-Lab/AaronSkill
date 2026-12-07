---
name: aw-design-system-gallery
description: "Use when reviewing, validating, creating, or modifying design-system Gallery pages, default or comparison examples, property axes and their applicability conditions, Captions, placeholder copy, or icons created or adjusted alongside component additions or changes, even without an explicit request for a Gallery review. Not for ordinary component implementation or product copy changes that do not involve the Gallery."
metadata:
  version: "4.38.0"
  author: "aaron_xu"
  creation_context: "为以可控成本优化设计系统组件的 Gallery 展示，使属性轴、示例结构与目标项目事实源保持一致，并支持从局部改进渐进扩展到获授权的批量审查而创建。"
---

# AW Design System Gallery

目标是让设计系统页面展示与组件内部代码清晰、一致。首次执行读取 [短工作流](references/workflow.md)，本会话已读且仍适用时复用；已有项目事实源和授权继续有效。

取证采用 [源码优先、必要时浏览器复核](references/verification.md#源码优先必要时浏览器复核)，复用已有测试与有效证据，不默认逐组件完整浏览器巡检。

**Playground 和 Properties 的正式设计属性名固定使用小写英文。** 完整组件审查逐项核对已存在的轴，见[展示名称](references/component-api-design.md#设计属性的展示名称)。示例内容的英文规则见[示例语言](references/gallery-examples.md#示例语言)。

审查或实现 Playground 交互时，按[交互归属](references/gallery-examples.md#交互归属)核对预览内的状态反馈。

## 按任务读取

最上层先判断本次对象，再进入对应标准：

| 对象／任务 | 读取入口 |
| --- | --- |
| 其他页面：Docs、Styles、Scenario、概览与导航等非组件详情页 | [其他页面标准](references/other-pages.md)，按页面职责和本次改动读取 |
| Components：组件页面及相关开发契约 | [Components 九项标准](references/components.md)，完整校验依次覆盖，局部任务只选对应项 |
| 设计系统校验、组件检查或批量审计的结果汇总 | [统一校验报告](references/audit-report.md)，组件名为首列，固定九项列，编号与表后列表对应 |

Docs 正文审阅与改写按[关联 Skill 检测与管理](references/related-skills.md)使用 technical-writing。

部件检查区分身份、职责与配置归属：Anatomy 说明部件本身的用途，组合 API 追踪实际职责所有者；分别归第 4 项和第 3 项，不另增检查列。父子组件的组合指引归属与完整案例的分工见 [Composition](references/component-sections.md#composition)；完整案例归独立 Example；案例正文集中维护，组件页通过 Relates 提供已知案例入口。

Usage 中的相似组件按 [场景比较](references/component-sections.md#相似组件的场景比较) 组织，并在参与页面共用正文与译文。

一项任务可涉及两类页面，分别应用其标准。专题按需展开，同一规则只在其事实源维护；不要为了填满报告扩大任务或将未验证项记为通过。

![Gallery 工作流程](docs/workflow.svg)
