# Math Research Workflow

按委托开题、接续或核验数学工作. 新项目从调研开始, 旧项目从有证据的进度继续.

> 用 $math-research-workflow 在指定工作区新开一个独立项目, 研究给定图族的谱隙.
> 先开题, 找出最接近的定理, 画出依赖和缺口, 先不求解.

**新项目**会建立本地 Git 仓库, 写入首页、调研、地图和接续入口. 短开题先读材料, 用
`--survey`、`--finding`、`--gap` 和 `--next` 一次成稿. 原文精确回答时, 以 `--answered`
替代 `--gap`. 长调研先建仓以便中断恢复. **已有项目**沿用原目录和问题编号, 不重复初始化.
**一次性提问**直接处理. 不自动提交、推送或创建远端.

| 需要 | 入口 |
| --- | --- |
| 选目录、初始化、选择调研渠道 | [开题](skills/math-research-workflow/references/project-start.md) · [建仓脚本](scripts/start_project.py) |
| 写读者首页、画研究地图 | [页面分工与实例](skills/math-research-workflow/references/project-pages.md) |
| 交付简报、独立正文、地图和复现材料 | [交付](skills/math-research-workflow/references/delivery.md) · [格式](skills/math-research-workflow/references/delivery-format.md) |
| 分配独立子问题、将结果用于证明 | [协作与核对](skills/math-research-workflow/references/collaboration.md) |
| 中断恢复、保存进度和任务 | [续接](skills/math-research-workflow/references/v2-continuity.md) · [工具](scripts/research_state.py) |
| 处理审查、形式化对照和纠错 | [核验](skills/math-research-workflow/references/v2-verification-loop.md) |
| 解读旧任务包、checkpoint、跨根交接 | [1.x 兼容](skills/math-research-workflow/references/v1-compatibility.md) |

## 交给另一位研究者

研究稿可以保留缺口. 正式提交数学成果时, 用 Lean 插件逐项核验并封装:
每项结论对应一个定理, 地图单列引用公理, 分别派新代理盲读与核对成稿.
只有外部已确认且无现成库证明可用的结果才可作公理.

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

以上安装市场已发布版本. 本地开发版以加载的插件路径和版本为准.
建仓工具需要 Python 3.10+ 和支持 `git init --initial-branch` 的 Git.
`validate_pipeline.py --project <目录>` 检查当前续接数据, 不证明数学正确性.
`doctor.py` 可诊断安装与组件来源, 不作为日常研究的强制前置.

`$rigorous-open-math-research` 负责数学论证, `$manage-math-research-program`
负责知识库, `$lean-verify` 负责形式化. 按问题使用, 不要求固定三阶段.
若项目已配置 Blueprint, 正式操作只用当前 manage 插件的 `runtime/blueprintctl.py`,
每个项目和运行时组合先 `ensure` 一次, 不执行项目内旧工具.
