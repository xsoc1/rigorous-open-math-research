# 在本地完成, 用 PR 交付

个人试算、查资料和选择路线不需要报表. 只在准备交付时看对应一段. 本地提交不等于授权推送.

## 先约定要交付的命题

只在需要共同决策、改变主线或投入较大资源时, 用研究提案讨论目标、做法、待证命题、已有依据、障碍和重访条件. 用 `pr --lang zh` 取 `proposal` 模板, 作为普通 Issue 提交. 保留标题前缀“研究提案：”. 反例、路线选择及理由、后继 PR 直接回到该讨论. 作出决定后关闭提案, 仍需研究的问题另行保留. 个人探索不必先开题.

一方在证明上界, 另一方可先写条件定理. 例如对 $f:\mathbb N\to\mathbb N$, 后者需要 $\exists C\,\forall n, f(n)\le C$, 就在正文和 Lean 定理中把它写成假设. 逐点有界 $\forall n\,\exists C, f(n)\le C$ 不够, 取 $f(n)=n$ 即知. 未证条件不放进 `needs`, 不作公理. 获得上游结果后, 另证其满足所需条件并组成新结论, 登记实际使用的直接前提.

为便于协作, 可以在下文的 Pair 记录中增加 `"interface":{"inputs":["a, b, N 为自然数","a ≤ N","b ≤ N"],"output":"a + b ≤ 2N"}`. 每项逐字摘自同一完整陈述, 量词和范围不能丢. 可以没有额外假设. 旧稿没有这个字段也可比较. 所有权在原命题, 不另维护接口表.

等价命题把共同条件列为假设, 把含两个方向的等价关系整段列为结论. 复用旧稿时回到完整陈述和证明核对所需方向, 不能从一条单向摘录推断逆命题.

## 贡献一项成果

先读项目 AGENTS.md、CONTRIBUTING.md 和已有 PR. 选定一个可独立核对的结论. 两人可能改同一证明时, 先在议题里划清各自的改动. 文档小改直接提 PR, 不强制开题. 保留已有工作区, 从核准的最新基线开工作分支, 例如 `codex/signed-sum`. 空仓由维护者先建不含研究结论的基线.

新项目由 `init` 写入 `research/modules.json`. **只有出现该标记时**才接入独立目录. 无标记的项目沿用原来的 state/claims.json、state/materials.json 和 state/research.json, 无需迁移. 旧项目若决定逐步使用, 先在独立 PR 加入 `{"schema":"mathdesk/modules-v1"}` 标记, 核对当前编号与旧证据, 之后只为新增结果建目录. 不搬旧稿, 不把汇总视图写回旧清单.

```text
research/results/Pair/
    claim.json         一项命题, 编号与目录名相同
    proof.md           完整命题开篇, 按逻辑展开证明
    verification/      实际声明、核验及独立复核原件, 按已有规则登记
research/survey/
    20-pair.md         一节综述, 从 ## 节标题 开始
    20-pair.sync.json  读过本节后由工具生成的版本依据
```

`claim.json` 与旧清单的一条记录同形. 路径从项目根开始, 先保存原件再绑定. 例如以下是一份尚未完成复核的研究稿:

```json
{
  "id":"Pair","kind":"lemma","title":"两组的总数至多为两倍单组上界",
  "text":"设 a, b, N 为自然数. 若 a ≤ N 且 b ≤ N, 则 a + b ≤ 2N.",
  "needs":[],
  "files":[{"role":"proof","path":"research/results/Pair/proof.md","locator":"证明"}]
}
```

`needs` 只放真正使用的命题编号. 例示、归属和修订放 `links`. 可在同一记录放 `materials` (path、group、title、usage, 隐含本命题) 和 `research` (同旧索引中的 topics、sources、symbols). 跨项使用已定义记号直接引用其键. 同一文献的阅读关联可以合并, 同编号异文、同一键重复定义或同路径用途冲突须先核实. 仅补一项的阅读关联可用 `link`, 不重绑证明. 交付正式结果前按现有 [Lean 与复核规则](research-standards.md)取得完整证据; 草稿、编译通过或合并都不提升等级. 改变已绑定的结论、证明或复核证据须另立版本.

## 只改受影响的综述节

整合人维护 `docs/living-survey.md` 的总题和导言、共享主线及前沿. 既有小节保留. 新小节放 `research/survey/`, 以短前缀控制排序, 标题不得重复. 仍用 [原有链接写法](living-research.md), 如 `[两组的估计](#claim-Pair)`. 先核对正文和实际前提, 对本节提交 `{"sync":["两组的计数"]}`. 不使用全书 `*` 代替阅读. 在已安装工作流目录运行:

```sh
python scripts/result_record.py P --bind Pair
python scripts/math_harness.py research --project P --input section.json
python scripts/math_harness.py modules --project P
python scripts/math_harness.py brief --project P --claim Pair
```

复核依据随本节提交. 更改一条前提会提示所有受影响的章节, 只同步一节不会消除其余提示. `modules --show` 只输出合成索引, Desk、审阅包和合入复用读相同的原件. 元数据检查不代替对证明的核验. 研究者不并行改总清单、总图或 GitHub 导出稿.

## 交付检查与增量审阅

有基线时在拟交付的干净检出执行 `python scripts/math_harness.py ci --project P --base origin/main` (替换为实际目标提交). 它读当前文件和本地 Git 对象, 不推送. 不加 `--base` 为整库检查, 不要求旧项目先补齐历史回执才能开始协作. 不对未受信任的检出运行其中的脚本.

- 先核对目录、编号、直接引用和环路, 再对变化的成果、受影响下游及其前提检查原件、证明位置、Lean 绑定、独审记录与涉及的综述节. 阅读关联不算推导. 新增私有路径、相对链接失效或依据不齐时按提示回到原件. 仍须人工检查隐私、转载权限与引文原意.
- PR 的数学差异并列原陈述和新陈述. 量词提示来自文本顺序, 既不能判断蕴含, 也不会捕捉所有等价改写. 独立审阅人要确认假设未暗中加强、结论未减弱、证明无漏步、引文适用、Lean 忠实以及下游仍可用. 回传具体命题、证明位置与理由. 文件检查不执行 Lean 或判定数学真伪. 运行 Lean 和核实独立回执仍是交付责任.
- 只在授权后启用 GitHub Actions. 从已信任的工作流运行 `ci --project P --install reader` 写入标准库检查器, 单独审查合入. 再从含它的主线另开分支, 用 `ci --project P --install workflow` 添加工作流. 均只写本地缺少的文件. 既有脚本不一致时人工比较升级, 不覆盖. 不支持 Actions 的项目仍可本地检查.
- PR 工作流从目标提交加载检查器, 读取 GitHub 的试合并结果, 不执行候选项目代码. 它与主线检查器本身同样需要有人审阅, 特别是修改工作流时. 在 Desk 查看当前两端版本的检查详情, 不沿用旧提交的绿灯. 目标变动或无法试合并时, 更新工作分支后再检查.

## 推送和复用

1. 只提交准备交付的路径. 在干净检出里检查原件、依赖、回执和可复现性. 先确认目标远端名和真实默认分支, 取得当前基线后用 `python scripts/math_harness.py pr --project P --remote upstream --base trunk`. 该命令只读本地跟踪引用, 显示未提交项、基线变化和历史中的私有路径, 不检查内容中的密钥或版权. 有 hold 先解决. 仅取模板用 `pr --lang zh` 或 `--lang en`.
2. 明确获准才推工作分支, 不直推默认分支. 核实来源仓、分支和目标, 复用同一 PR 或开草稿. 按模板说明变化、证明位置、实测与待审点. 未完全解决的问题只关联, 不自动关闭. 发送状态不明先回读. 不让作者自批.
3. [独立复核](agent-review.md)必须针对实际基线和候选. 新提交或主线前进后, 重查差异和受影响前提. 合入需另获授权. 从实际合入的版本复查引用、受影响的下游和复核附录. 旧清单的并行追加才考虑 `--combine`, 模块直接由 Git 合并.
4. 各小节无待核对后, 整合人运行 `research --project P --github` 统一生成公开阅读版, 检查链接, 随最后一个整合 PR 一并提交. 从新检出用 `merged_results.py --project P --claim Pair` 确认能复用到什么范围. 运行进度 `state/lean-progress.json`、批注和凭据留在本机; 交付的是绑定的原件和核验报告.
