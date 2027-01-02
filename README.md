# MathDesk

[English](README_EN.md) | [使用与迁移](docs/v2.0-guide.md) | [实施与验证](docs/v2.0-implementation-status.md)

**[下载 MathDesk 0.10.0 · Windows x64 单文件版](https://github.com/xsoc1/rigorous-open-math-research/releases/download/mathdesk-v0.10.0/MathDesk.exe)** · [纯命令行版](https://github.com/xsoc1/rigorous-open-math-research/releases/download/mathdesk-v0.10.0/MathDesk-CLI.zip) · [版本说明](https://github.com/xsoc1/rigorous-open-math-research/releases/tag/mathdesk-v0.10.0) · 仅供个人研究学习使用.

研究者在工作台上读证明、判断路线和协作. 助手通过同一套内核建仓、调研、记录进展和核验. 关闭窗口或完全退出后, 助手仍能工作; Git 仓库保留可独立读取的原件.

**只需一个入口**. Windows 单文件版包含全部命令. 无图形环境可选 [MathDesk CLI](cli/README.md) (Python 3.10+), 不依赖 Codex、MCP、常驻进程或另装技能. Lean 核验使用项目指定的 Lean/Lake 环境.

```powershell
.\MathDesk.exe brief --project "D:\Research\Cycle" --compact | Out-Host
```

把路径换成要接续的项目. 参数 `--compact` 只缩短简报, 不减少核验. 新课题用 `init`, 原项目不必迁移. 双击 EXE 打开工作台.

- **读一篇证明**: 双击 `MathDesk.exe`, 试读“环图的谱隙”, 或点“打开文件夹”选择已有项目. 从 0.8.5 或更早版本迁移, 须先退出托盘并替换一次 EXE. 此后可从左上角“检查更新 → 更新并重启”, 原工作区继续使用. [快速开始](desktop/README.md#开始阅读)
- **还缺哪一步**: 点“研究地图 → 追踪主问题”, 切换不同问题, 悬停一条路线查看它需要的条件. 用“反例对照”核对原断言与反例. [把一条归约交给合作者](plugins/math-research-workflow/skills/math-research-workflow/references/topic-pr.md#可核验的拆题)
- **只贡献思路**：在[路线提案](desktop/README.md#路线提案与证明组装)写清目标、思路、条件和检验点。合作者可以接着证明。
- **提交一篇成果**：写好 `proof.md`，在 [Markdown 登记表](plugins/math-research-workflow/skills/math-research-workflow/references/result-record.md#markdown)中写明陈述和核验范围。用“反例针对”指向被否定的陈述，用“直接前提”列出证明实际使用的结果。预检后若目标改变，核对原文再登记。
- **没有 Lean 也能提交**。有 Lean 时只附 `.lean` 源码，写明编译与否。未编译、部分通过、编译失败均可如实登记。工作台按作者说明接收，不检查全文覆盖。
- **查看与复审**：在[交付核对](desktop/README.md#按整稿交付)或 PR 查看这版的核验说明。在“审阅与讨论”按需复审所选命题。记录不会因时间失效；改稿后旧记录仍指向当时的版本。
- **复用资料**：从“资产检索 → 命题与复用”查看每份源码来自本篇、直接前提还是间接前提，沿路径回到引用它的命题。本篇无源码时也可导出前提的 Lean 源码。用[同版 CLI](plugins/math-research-workflow/skills/math-research-workflow/references/result-flow.md)也可在项目间传递原件。
- **协作**: [在本地完成, 通过草稿 PR 提议合入](plugins/math-research-workflow/skills/math-research-workflow/references/topic-pr.md). 在“协作动态”处理提案、退修和待审成果. 从变动的假设追到受影响的证明, 按需开启 GitHub 交付检查. 认领后把任务留给本机助手. 可通过 GitHub 邀请合作者审阅, 在 PR 上逐项核对外部复核等级和依据. 维护者可手动合并并快进本地主线. [比较与审阅](desktop/README.md#github)
- **交给助手**: 点“接入助手 → 复制接入说明”, 或直接给出命令和任务. 在同一处更新 [math-writing](https://github.com/xsoc1/math-writing) 或导入个人标准. [数学日报](https://github.com/xsoc1/math-frontier-digest)只供助手找线索, 工作台展示经核对的文献.

**两篇推论共用一节综述时**，在[交付批次](desktop/README.md#按整稿交付)选择合稿，核对每个记号随哪些文章提交。引用的主线文件有变动时，可先定位到引用者和行号。批次列出共同前提，已包含的单篇不再重复列为待办。原件不变时，文献或记号改存位置不需要另发修订版。同一节双方都改过，先看差异再合稿。本机笔记关联仍可查阅，不会随成果包发出。只想试编一份 Lean 源码时，用 [develop check](plugins/lean-verify/skills/lean-verify/references/v2-development.md#quick-compiler-feedback)。

**什么算同一版？** 证明、所针对的陈述、实际发出的文件分别核对。重新排列相关阅读不必重发数学成果。合稿时只选需要的章节；确认前，工作台会再核对本次交付的输入和实际文件。

**与人合稿**：导出时可附本篇的综述小节。对方勾选“同时接收综述”后，工作台在对方项目中重算同步记录。只引用证明时，不必接收综述。协作双方请使用 0.9.15 或更新版本来传递综述。

## 从一个问题开始

> 用 MathDesk 在工作区新开独立项目, 研究一个给定图族能否有统一的谱隙下界. 先调研并画出依赖, 暂不求解.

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

独立审阅针对指定的版本和问题。较早版本的类型盲读、正式复核和公理附录仍可在“复核附录”阅读。作者登记、独立复核与仓库合并分开显示。

**整理旧项目.** 点击项目名 → 存储管理 → 分析旧目录. 先预览可归档的批次和必须保留的材料. 恢复按原路径逐件核对, 不覆盖新文件. 新项目可[复用固定的 Lean 依赖](plugins/math-research-workflow/skills/math-research-workflow/references/storage.md), 不共用编译输出.

## 选择组件

一般使用不必选择组件. 输入 `mathdesk guide` 读取简短入口, 需要具体方法时再指定 `workflow`、`methods`、`assets`、`lean` 或 `writing`. 兼容入口仍可按原名调用.

| 插件 / Skill | 适合的工作 |
| --- | --- |
| `$math-research-workflow` | 独立建仓、调研、研究地图、选路分工与跨会话续接 |
| `$rigorous-open-math-research` | 证明, 反例, 构造和数学论证审查 |
| `$manage-math-research-program` | 文献, 可批注工具库, 研究经验和项目理解 |
| `$lean-verify` | Lean 反馈, 形式化目标核对和可复现验证 |

例如:

> 使用 $manage-math-research-program, 找出这些证明与失败路线中值得复用的工具, 保留适用条件和证据指针, 更新我们对问题的理解.

> 使用 $rigorous-open-math-research 继续这个问题. 根据当前数学进展选择方法, 有必要时使用文献或 Lean, 并保留能够帮助下一次研究的信息.

## Codex 可选入口

已有可信的 MathDesk 后, 可选装一个短引导. 它不再复制一套研究运行环境. 若命令不在 PATH, 告知助手入口的绝对路径.

```bash
codex plugin marketplace add xsoc1/rigorous-open-math-research
codex plugin add mathdesk@math-research
```

**从旧版升级**. 旧的 `MathDesk.exe --cli`、`--plugin-root`、四个组件 ID 及现有项目格式继续可用. 正式发行只需更新 MathDesk. 仍使用独立 Codex 缓存时, 用 `codex plugin marketplace upgrade math-research` 后按原 ID 重新安装所需组件, 新会话生效. 独立的工作流和 Lean 兼容入口应来自同一版, 正式封装还要配套 manage. 兼容版本见 [发行清单](mathdesk.json). [DSH 适配](https://github.com/xsoc1/math-research-dsh)独立维护.

## 成果仓库

[Sturm-Liouville theory research](https://github.com/Zhongshan-Big-Jun/Sturm-Liouville-theory-research) 是使用本工具开展长期人机协作研究的成果仓库, 包含谱理论证明, 开放问题, 失败路线, 工具卡, 计算证书与部分 Lean 工程.

MathDesk 协助研究的组织、探索和核验. 数学成果的具体贡献, 严格性和适用范围以该仓库的证明与审计记录为准; 使用工作台不等于所有结论已经形式化验证.

## 验证与已知范围

[交接实测与可运行样例](docs/reader-handoff-20261212.md) 展示新读者如何只凭阶段材料补出匹配下界, 以及如何独立复核成稿.

[GPT-6.3 Astra 开题实测](docs/workflow-opening-astra-20261212.md) 对照同一委托的建仓、调研、地图、命令次数和耗时.

[GPT-6.3 Astra 证明与协作实测](docs/astra-research-decisions-20261212.md) 对照基线和三次修订的解题与选路表现, 并给出一次用独立枚举检查一般公式的完整例子.

[Lean 开发与知识复用](docs/v2.1-joint-development.md) 和[独立核验与纠错](docs/v2.0.1-verification-corrections.md) 记录对应版本的能力与验证范围.

[实施记录](docs/v2.0-implementation-status.md) 区分实际完成的功能, 行为测试, 迁移回放和实验范围. [迁移指南](docs/v2.0-guide.md) 说明旧卡片, 批注, 检查点和验证结果如何继续使用.

旧版 / 新版 / 空白对照原件保留在 [L1](benchmarks/codex-20260906-l1/CONCLUSIONS.md) 与 [Q9](benchmarks/codex-20260908-q9/CONCLUSIONS.md). 这些是 1.x 的既有实验, 不作为 2.0 的加速或新发现证据. Q9 三组都通过证明外审, 空白组最快. 2.0 的价值需要通过实际复用, 范围正确性和长期研究进展来衡量.

Fuse / Prove2Me 的方法调研见 [报告](docs/lean-verification-platform-research-2026-09-09.md). 本地实现不意味着已经接入其生产服务, 也不意味着本仓库独立重放了完整 Kakeya 或 FLT 形式化.

## 开发与维护

[研究内核](docs/research-kernel.md)：如何区分证明、适用范围和交付计划，以及怎样用成对的测试检查新关系。

Windows 使用 Git 克隆本仓库时, 深层归档检验包需要启用长路径: `git -c core.longpaths=true clone https://github.com/xsoc1/rigorous-open-math-research.git`. CI 通过 Git 进程环境设置同一选项.

```bash
python3 -X utf8 scripts/release_version.py
python3 -X utf8 scripts/validate_all.py
python3 -X utf8 tests/test_mathdesk.py
python3 -X utf8 tests/test_project_start.py
python3 -X utf8 tests/test_delivery.py
python3 -X utf8 tests/test_research_state.py
```

其余行为检查由 [CI](.github/workflows/validate.yml) 统一运行. 验证结果不能只依赖提示词中出现某个关键词. 旧协议的兼容检查显式使用 `validate_pipeline.py --legacy-v1`.

| 路径 | 内容 |
| --- | --- |
| `core/`、[`cli/`](cli/README.md) | 跨入口的项目视图、证据与目录, 无界面命令 |
| [`agent/mathdesk/`](agent/mathdesk/skills/mathdesk/SKILL.md) | 可选的轻量助手入口 |
| [`desktop/`](desktop/README.md) | Windows 界面、工作区、内置示例和单文件打包 |
| `plugins/` | 四个可安装组件, 简短入口及按需工具与参考 |
| `tests/`, `scripts/` | 行为验证, 维护工具和独立实验装置 |
| `docs/` | 2.0 指南, 实施结果, 方法调研和历史设计 |
| `benchmarks/` | 冻结的题目, 运行记录, 证明, 审计与成本证据 |
| `AGENTS.md` | 维护方法与当前会话摘要 |

[重构设计](docs/v2.0-refactor-plan.md) | [清理记录](docs/v2.0-cleanup.json) | [维护历史](AGENTS_HISTORY.md)

## 许可与来源

[MITNC-1.0](LICENSE) 仅适用于 xsoc1 有权单独许可的原创代码和文档。不适用于权属未单独确认的贡献、第三方材料，或带有独立许可证的组件。此前发放的 [MIT 许可](LICENSE-LEGACY-MIT) 不受影响。第三方许可、引用和归属保持不变。
