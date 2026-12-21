# Math Research

[English](README_EN.md) | [使用与迁移](docs/v2.0-guide.md) | [实施与验证](docs/v2.0-implementation-status.md)

**[下载 MathDesk 0.8.12 · Windows x64 单文件版](https://github.com/xsoc1/rigorous-open-math-research/releases/download/mathdesk-v0.8.12/MathDesk.exe)** · [版本说明](https://github.com/xsoc1/rigorous-open-math-research/releases/tag/mathdesk-v0.8.12) · 仅供个人研究学习使用.

用 MathDesk 阅读数学项目, 从命题追到证明、直接前提和复核依据. 也可以让 Codex 或其他助手在同一项目中调研、写作和核验.

- **读一篇证明**: 双击 `MathDesk.exe`, 试读“环图的谱隙”, 或点“打开文件夹”选择已有项目. 从 0.8.5 或更早版本迁移, 须先退出托盘并替换一次 EXE. 此后可从左上角“检查更新 → 更新并重启”, 原工作区继续使用. [快速开始](desktop/README.md#开始阅读)
- **还缺哪一步**: 点“研究地图 → 追踪主问题”, 切换不同问题, 悬停一条路线查看它需要的条件. 用“反例对照”核对原断言与反例. [把一条归约交给合作者](plugins/math-research-workflow/skills/math-research-workflow/references/topic-pr.md#可核验的拆题)
- **只贡献思路**: 在[研究贡献 → 路线提案](desktop/README.md#路线提案与证明组装)写明目标、办法、条件和检验点. 有人接着证明时可回溯提出者. 条件齐备后可在交付核对准备组装稿, 再经 Lean 和独审验收.
- **查一条结论的依据**: 打开“复核附录 → 核验对照”, 按数学陈述跳到本版证明. 同一篇文章补证时只单独核验新增目标, 整稿仍需独立复核.
- **准备独审**: 在草稿 PR 查看哪些证明可先审、哪些还缺补充目标. 点[本机准备独审](desktop/README.md#委托审阅)把清单交给协调者, 再分别盲读和比对.
- **协作**: [在本地完成, 通过草稿 PR 提议合入](plugins/math-research-workflow/skills/math-research-workflow/references/topic-pr.md). 在“协作动态”处理提案、退修和待审成果. 从变动的假设追到受影响的证明, 按需开启 GitHub 交付检查. 认领后把任务留给本机助手. 可通过 GitHub 邀请合作者审阅, 在 PR 上逐项核对外部复核等级和依据. 维护者可手动合并并快进本地主线. [比较与审阅](desktop/README.md#github)
- **交给助手**: EXE 内置四个插件. 在“插件 → 语言标准”检查 [math-writing](https://github.com/xsoc1/math-writing) 更新或导入个人 Markdown / TXT, 再点“复制项目接入说明”, 交给能读本机文件的助手, 无需另装技能或配置 MCP. [数学日报](https://github.com/xsoc1/math-frontier-digest)只供助手查线索, 工作台展示经核对并登记的文献.

## 从一个问题开始

> 用 $math-research-workflow 在工作区新开独立项目, 研究一个给定图族能否有统一的谱隙下界. 先调研并画出依赖, 暂不求解.

**新项目先调研, 再求解.** 短开题先读材料, 一次创建本地 Git 仓库和文档. 长调研先建仓, 随查随记. 从 `README.md` 了解结论及范围, 从 `research_map.md` 看依赖图, 从 `literature/survey.md` 找原文, 从 `state/RESUME.md` 接手. 不自动创建远端、提交或发布.

**接续已有项目**沿用原结构和当前进度, 直接处理能改变判断的下一步. **临时提问**不建仓.

**有疑点时**查[研究提示](docs/research-blind-spots.md). 新仓自带 `research_hints.md`, 旧仓可从离线手记打开, 无须安装技能或改动项目.

**从外部调用**: [轻量数学研究 Harness](plugins/math-research-workflow/skills/math-research-workflow/references/harness.md) 直接读取项目. Codex、其他模型或普通脚本可以通过 JSON 命令行或可选 MCP 接手, 查证据、记缺口、导出离线手记. 不需要特定模型、聊天记录或后台服务.

**交给人接手**时, 说“整理本轮研究, 给我简报、证明正文和可复核材料”. [按需交付](plugins/math-research-workflow/README.md#交给另一位研究者)从同一组材料生成简报、独立正文、依赖图和证据包. 日常解题不启动生成器.

[当前流程图](docs/pipeline-full-flow.md) · [开题与检索](plugins/math-research-workflow/skills/math-research-workflow/references/project-start.md) · [地图与首页实例](plugins/math-research-workflow/skills/math-research-workflow/references/project-pages.md)

## 能做什么

| 研究中的需要 | 支持 |
| --- | --- |
| 论文读过以后还能找到并用上 | 保存原文, 版本和定位, 按段读取, 建立工具卡及可重建指针 |
| agent 能留下自己的理解和疑问 | 可检索的自由批注, 关联具体卡片版本, 保留来源与适用范围 |
| 后续审计发现旧结论有误 | 隔离出错版本及依赖, 修订活动卡, 经独立复核后逐卡恢复检索 |
| 成功和失败都能帮助后续研究 | 保存变换, 构造, 程序, 关键障碍和重试条件, 按需比较路线 |
| 人能参与整理与判断 | 可编辑的项目理解页, 区分已有解释, 候选想法, 直觉与待讨论问题 |
| 会话或额度中断后继续 | 读取当前进展, 保存原子快照, 找回实际任务与日志, 防止重复执行及旧状态覆盖 |
| 在研究中使用 Lean | 编译反馈, 精确声明及传递公理检查, 分开报告执行, 语义, 根目标与证据身份 |

一段证明里的技巧, 先在原卡批注障碍、操作和位置. 后续研究可[按障碍找回](plugins/manage-math-research-program/skills/manage-math-research-program/references/task-context.md)至多三条线索, 核对原文后再单独建卡或选入交付简报. [示例](plugins/math-research-workflow/assets/handoff/brief.json)说明一种失败的截断方法何时值得再试.

送审时展开原件清单, 可先核对随附的术语定义和所引原文. [整理可分享的附件](plugins/lean-verify/skills/lean-verify/references/v2-submission.md#carry-definitions-into-pr-review)后, 登记新命题即可一并绑定, 无需重复选取.

## 选择组件

四个组件可以分别安装和调用, 无须强制串联.

| 插件 / Skill | 适合的工作 |
| --- | --- |
| `$math-research-workflow` | 独立建仓、调研、研究地图、选路分工与跨会话续接 |
| `$rigorous-open-math-research` | 证明, 反例, 构造和数学论证审查 |
| `$manage-math-research-program` | 文献, 可批注工具库, 研究经验和项目理解 |
| `$lean-verify` | Lean 反馈, 形式化目标核对和可复现验证 |

例如:

> 使用 $manage-math-research-program, 找出这些证明与失败路线中值得复用的工具, 保留适用条件和证据指针, 更新我们对问题的理解.

> 使用 $rigorous-open-math-research 继续这个问题. 根据当前数学进展选择方法, 有必要时使用文献或 Lean, 并保留能够帮助下一次研究的信息.

## 在 Codex 中单独安装插件

MathDesk 0.8.12 内置工作流 `2.30.0`、数学论证 `2.1.3`、项目管理 `2.5.0` 和 [Lean 核验](plugins/lean-verify/skills/lean-verify/references/v2-submission.md) `2.10.0`. 使用 Lean 保存证明或接续任务时, 请将工作流和 Lean 插件一起升级.

```bash
codex plugin marketplace add xsoc1/rigorous-open-math-research
codex plugin add math-research-workflow@math-research
codex plugin add rigorous-open-math-research@math-research
codex plugin add manage-math-research-program@math-research
codex plugin add lean-verify@math-research
```

平时可只安装需要的组件. 正式提交数学成果还需安装 Lean 和 manage, 以便独立审查. 已安装时先运行 `codex plugin marketplace upgrade math-research`, 再重新安装目标组件. 安装后新开任务以加载新版技能与工具, 参见 [OpenAI 插件说明](https://learn.chatgpt.com/docs/plugins). 工具需要 Python 3.10+; 建仓需要支持 `git init --initial-branch` 的 Git; 文献索引使用 PyYAML; Lean 功能使用项目固定的 Lean/Lake 环境.

安装完整插件, 不单独复制 `SKILL.md`: 部分可执行工具位于插件的 `scripts/` 和 `runtime/` 下. DSH 用户使用单向适配仓库 [math-research-dsh](https://github.com/xsoc1/math-research-dsh).

## 成果仓库

[Sturm-Liouville theory research](https://github.com/Zhongshan-Big-Jun/Sturm-Liouville-theory-research) 是使用本插件开展长期人机协作研究的成果仓库, 包含谱理论证明, 开放问题, 失败路线, 工具卡, 计算证书与部分 Lean 工程.

插件协助研究的组织, 探索和核验. 数学成果的具体贡献, 严格性和适用范围以该仓库的证明与审计记录为准; 使用插件不等于所有结论已经形式化验证.

## 验证与已知范围

[交接实测与可运行样例](docs/reader-handoff-20261212.md) 展示新读者如何只凭阶段材料补出匹配下界, 以及如何独立复核成稿.

[GPT-6.3 Astra 开题实测](docs/workflow-opening-astra-20261212.md) 对照同一委托的建仓、调研、地图、命令次数和耗时.

[GPT-6.3 Astra 证明与协作实测](docs/astra-research-decisions-20261212.md) 对照基线和三次修订的解题与选路表现, 并给出一次用独立枚举检查一般公式的完整例子.

[Lean 开发与知识复用](docs/v2.1-joint-development.md) 和[独立核验与纠错](docs/v2.0.1-verification-corrections.md) 记录对应版本的能力与验证范围.

[实施记录](docs/v2.0-implementation-status.md) 区分实际完成的功能, 行为测试, 迁移回放和实验范围. [迁移指南](docs/v2.0-guide.md) 说明旧卡片, 批注, 检查点和验证结果如何继续使用.

旧版 / 新版 / 空白对照原件保留在 [L1](benchmarks/codex-20260906-l1/CONCLUSIONS.md) 与 [Q9](benchmarks/codex-20260908-q9/CONCLUSIONS.md). 这些是 1.x 的既有实验, 不作为 2.0 的加速或新发现证据. Q9 三组都通过证明外审, 空白组最快. 2.0 的价值需要通过实际复用, 范围正确性和长期研究进展来衡量.

Fuse / Prove2Me 的方法调研见 [报告](docs/lean-verification-platform-research-2026-09-09.md). 本地实现不意味着已经接入其生产服务, 也不意味着本仓库独立重放了完整 Kakeya 或 FLT 形式化.

## 开发与维护

Windows 使用 Git 克隆本仓库时, 深层归档检验包需要启用长路径: `git -c core.longpaths=true clone https://github.com/xsoc1/rigorous-open-math-research.git`. CI 通过 Git 进程环境设置同一选项.

```bash
python3 -X utf8 scripts/validate_all.py
python3 -X utf8 tests/test_project_start.py
python3 -X utf8 tests/test_delivery.py
python3 -X utf8 tests/test_research_state.py
```

其余行为检查由 [CI](.github/workflows/validate.yml) 统一运行. 验证结果不能只依赖提示词中出现某个关键词. 旧协议的兼容检查显式使用 `validate_pipeline.py --legacy-v1`.

| 路径 | 内容 |
| --- | --- |
| [`desktop/`](desktop/README.md) | Windows 桌面端、命令行、内置示例和单文件打包 |
| `plugins/` | 四个可安装组件, 简短入口及按需工具与参考 |
| `tests/`, `scripts/` | 行为验证, 维护工具和独立实验装置 |
| `docs/` | 2.0 指南, 实施结果, 方法调研和历史设计 |
| `benchmarks/` | 冻结的题目, 运行记录, 证明, 审计与成本证据 |
| `AGENTS.md` | 维护方法与当前会话摘要 |

[重构设计](docs/v2.0-refactor-plan.md) | [清理记录](docs/v2.0-cleanup.json) | [维护历史](AGENTS_HISTORY.md)

## 许可与来源

[MITNC-1.0](LICENSE) 仅适用于 xsoc1 有权单独许可的原创代码和文档。不适用于权属未单独确认的贡献、第三方材料，或带有独立许可证的组件。此前发放的 [MIT 许可](LICENSE-LEGACY-MIT) 不受影响。第三方许可、引用和归属保持不变。
