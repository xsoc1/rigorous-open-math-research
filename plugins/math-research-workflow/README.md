# Math Research Workflow

按委托开题、接续或核验数学工作. 新项目从调研开始, 旧项目从有证据的进度继续.

[维护研究地图](skills/math-research-workflow/references/topic-pr.md#可核验的拆题). 有值得保留的路线时, 在命题上写一次目标、条件及检验. 反例指向被否定的原陈述. [交接时也能补关联](skills/math-research-workflow/references/harness.md#map). 用 `brief --claim ID` 从反例反查受影响的路线.

[路线提案](skills/math-research-workflow/references/harness.md#proposal)可单独提交, 后续成果可登记思路来源. [证明组装](skills/math-research-workflow/references/harness.md#assemble)从已核验声明生成候选, 可按实际状态登记，独立复审按需进行.

**MathDesk 0.10.0** 内置本工作流 `2.46.0`. 认领议题后, 已接入的助手可通过 [brief 接手](skills/math-research-workflow/references/harness.md). 在“接入助手 → 语言标准”检查 math-writing 更新或导入个人规范. 送审前核对只登记网址的引文. 有退修时先看摘要中的具体位置和理由. 从“接入助手”复制当前项目的接入说明交给外部助手. [写作约定](skills/math-research-workflow/references/research-standards.md)仅供按需查阅. [协作时](skills/math-research-workflow/references/topic-pr.md)在本地做完再提交草稿 PR, 不直接推送默认分支. 用研究提案讨论共同选择, 用 `ci --project P --base origin/main` 核对变化及受影响的证明.

长期项目以[研究综述和专题证明](skills/math-research-workflow/references/living-research.md)交付. 用 `research` 同步前沿与受影响的小节. [查找外部进展](skills/math-research-workflow/references/living-research.md#外部进展)时, 助手用 `intake` 从本地资料找线索. 单文件版附带数学日报公开副本, 仅在获准调研时用 `--refresh` 按需更新. 独立插件可用 `--feed` 指定资料. 候选不进入读者页面.

> 用 $math-research-workflow 在指定工作区新开一个独立项目, 研究给定图族的谱隙.
> 先开题, 找出最接近的定理, 画出依赖和缺口, 先不求解.

**新项目**会建立本地 Git 仓库, 写入首页、调研、地图和接续入口. 短开题先读材料, 用
`--survey`、`--finding`、`--gap` 和 `--next` 一次成稿. 原文精确回答时, 以 `--answered`
替代 `--gap`. 长调研先建仓以便中断恢复. **已有项目**沿用原目录和问题编号, 不重复初始化.
**一次性提问**直接处理. 不自动提交、推送或创建远端.

有用的材料随研究进展[关联到具体问题或命题](skills/math-research-workflow/references/result-record.md#reading-links).
短开题自动关联已有调研. 在阶段交接或新命题里写一次 `materials`, 插件负责合并与去重.
补录用 `math_harness.py link`. 证明原件、直接前提与 Lean 复核范围仍单独登记.

**[批量审稿](skills/math-research-workflow/references/harness.md#batch-review)** 由 agent 先列范围, 每篇随保存登记审核、修订稿和覆盖说明. `math_harness.py review` 接收新增路径, 自动关联并接续下一篇. 用 `brief` 恢复, 在 MathDesk 查看进度与未补齐的缺口. 普通研究不建清单.

| 需要 | 入口 |
| --- | --- |
| 查原件、判断能否复用、定位缺口或中断接续 | [按疑点选提示](skills/math-research-workflow/references/research-hints.zh.md) · 助手运行 `hint reuse` |
| 在 Codex、其他宿主和脚本间接力, 或打开离线研究手记 | [Harness: JSON CLI 与可选 MCP](skills/math-research-workflow/references/harness.md) · [程序](scripts/math_harness.py) |
| 选目录、初始化、选择调研渠道 | [开题](skills/math-research-workflow/references/project-start.md) · [建仓脚本](scripts/start_project.py) |
| 写读者首页、画研究地图 | [页面分工与实例](skills/math-research-workflow/references/project-pages.md) |
| 按命题交付给 MathDesk | [题名、陈述、证明、关联与核验范围](skills/math-research-workflow/references/result-record.md) |
| 交付简报、独立正文、地图和复现材料 | [交付](skills/math-research-workflow/references/delivery.md) · [格式](skills/math-research-workflow/references/delivery-format.md) |
| 分配独立子问题、将结果用于证明 | [协作与核对](skills/math-research-workflow/references/collaboration.md) |
| 中断恢复、保存进度和任务 | [续接](skills/math-research-workflow/references/v2-continuity.md) · [工具](scripts/research_state.py) |
| 处理审查、形式化对照和纠错 | [核验](skills/math-research-workflow/references/v2-verification-loop.md) |
| 解读旧任务包、checkpoint、跨根交接 | [1.x 兼容](skills/math-research-workflow/references/v1-compatibility.md) |

## 多人分题

[共享条件命题](skills/math-research-workflow/references/topic-pr.md#可核验的拆题)时, 把目标、全部必要输入和适用实例或待检问题随稿登记. 反例指向它真正否定的条件. 查看 `brief` 或研究地图, 不从子题数量推断是否解决母题.

## 随稿登记，按需复审

在 `proof.md` 旁写[核验说明](skills/math-research-workflow/references/result-record.md#verification-note)。写明核验状态、核验范围和 Lean 编译情况。提交无需 Lean 或独审；有 Lean 时只提交源文件，未编译也可登记。

用 `mathdesk result P --template ID --markdown` 填写[中文登记表](skills/math-research-workflow/references/result-record.md#markdown)。逐行注明随稿数据。用 `反例针对：Q` 指明否定对象，用 `修订：T` 指明原成果。`--draft ID --input FILE` 保存可修改的私稿；若题面、条件或直接前提变动，核对后重新预检。`--bind ID --input FILE` 固定原件，原 JSON 仍可用。只复用证明时直接收发，合稿时双方可选择[随附综述小节](skills/math-research-workflow/references/result-flow.md#joint-section)。

Git 项目保存研究索引时自动维护本机忽略规则和 [GitHub 版综述](skills/math-research-workflow/references/living-research.md#github). 只改一份正文, 不自动上传.

需要协作时, 从[实际合入版本](skills/math-research-workflow/references/agent-review.md#integration)核对整合和复用范围. README 只作[仓库入口](skills/math-research-workflow/references/project-pages.md). 调研、试算和普通手记不加手续. CLI 配套 lean-verify 2.46.0, 无需 MCP 或后台服务.

命题绑定时自动显示[复核分级与附录](skills/math-research-workflow/references/result-record.md#review-appendix).
用 `python scripts/result_record.py PROJECT --evidence ID` 查看外引原文、核验范围和公理, 不重新启动 Lean.

## 交给另一位研究者

数学稿件附核验说明即可交付。需要专项复审时再提供原文位置、适用前提和已有报告。若选择 Lean 核验，只有外部已确认且无现成库证明的引用才可作具名公理。

> 把本轮进展整理成中文交付包. 告诉我已经证明什么, 哪个环节仍有缺口, 哪些判断需要我参与. 保留可以复核的原始材料.

模型只在交付时整理一份[选材清单](assets/handoff/brief.json), 用 `@文件名` 引用已有 TeX 段落.
从本插件目录试用内置例子:

```bash
python scripts/deliver.py --project assets/handoff --brief brief.json --out hardy-demo --pdf
```

在新目录打开 `README.md`. “可复用成果”从事实的可选 `reuse` 字段生成.
对照[补完后的选材](assets/handoff/solved.json): 先看直接截断为何失效, 再看平移怎样修复末端损失.
中文 PDF 需 XeLaTeX、ctex 和 Fandol, 只编译已检查的可信输入.
去掉 `--pdf` 只生成源文件、地图与证据, 不需要 TeX. 生成器不修改项目, 不替代整稿复核.

## 安装

```bash
codex plugin marketplace add xsoc1/rigorous-open-math-research
codex plugin add math-research-workflow@math-research
```

以上安装市场已发布版本. 在 Codex 中使用 Lean 保存和续接时, 同时安装 `lean-verify@math-research` 2.31.0. 本地开发版以加载路径和版本为准.
建仓工具需要 Python 3.10+ 和支持 `git init --initial-branch` 的 Git.
`validate_pipeline.py --project <目录>` 检查当前续接数据, 不证明数学正确性.
`doctor.py` 可诊断安装与组件来源, 不作为日常研究的强制前置.

`$rigorous-open-math-research` 负责数学论证, `$manage-math-research-program`
负责知识库, `$lean-verify` 负责形式化. 按问题使用, 不要求固定三阶段.
若项目已配置 Blueprint, 正式操作只用当前 manage 插件的 `runtime/blueprintctl.py`,
每个项目和运行时组合先 `ensure` 一次, 不执行项目内旧工具.
