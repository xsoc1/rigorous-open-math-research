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
    verification.md    核验状态、范围、Lean 编译情况
    verification/      可选：源文件 *.lean
research/survey/
    20-pair.md         一节综述, 从 ## 节标题 开始
    20-pair.sync.json  读过本节后由工具生成的版本依据
```

用 `mathdesk result P --template Pair` 取单条样例，填好后从清单以外的 UTF-8 文件运行 `mathdesk result P --bind Pair --input FILE`。也可以先写 `claim.json` 再用 `--bind Pair`。二者任选其一。单篇与旧清单中的一条记录同形，不含外层的 `schema` 和 `claims`。先保存原件，路径从项目根开始。例如：

```json
{
  "id":"Pair","kind":"lemma","title":"两组的总数至多为两倍单组上界",
  "text":"设 a, b, N 为自然数. 若 a ≤ N 且 b ≤ N, 则 a + b ≤ 2N.",
  "needs":[],
  "files":[{"role":"proof","path":"research/results/Pair/proof.md","locator":"证明"}]
}
```

`needs` 只放真正使用的命题编号. 例示、归属和修订放 `links`. 可在同一记录放 `materials` (path、group、title、usage, 隐含本命题) 和 `research` (同旧索引中的 topics、sources、symbols). 跨项使用已定义记号直接引用其键. 同一文献的阅读关联可以合并, 同编号异文、同一键重复定义或同路径用途冲突须先核实. 仅补一项的阅读关联可用 `link`, 不重绑证明. 随稿附[核验说明](result-record.md#verification-note)，编译与独立复核分别表述。 改变已绑定的结论、证明或复核证据须另立版本.

### 记录这次核验

在 `proof.md` 旁写 `verification.md`。例如：

~~~text
核验状态：作者自查，未外部复核
核验范围：检查了主命题的推导与端点。推广到无界区间的情形未验证。
Lean 编译：无源码
~~~

按实际情况填写前两项，另附参考原文、限制和复现方法。Lean 可选。附有源码时，登记 `.lean` 文件，编译情况写“未编译”“已编译”“编译通过”“部分通过”或“编译失败”。只交源码，编译产物、缓存和运行目录留在本机。

用 `mathdesk result . --bind 编号` 绑定新稿时自动收录同目录的说明。旧布局可在 `files` 中用 `"role":"note","locator":"核验说明"` 指定文件。按作者登记接收，不要求逐句形式化或独审。以后可在“审阅与讨论”中选择命题复审。核验记录没有到期日，引用旧报告时要对照它当时的版本。

指定所属问题时，用 `mathdesk result P --template Pair --question Q1` 生成 `"links":[{"type":"question","id":"Q1"}]`。用 [write_note](result-record.md#verification-note) 可按单个编译状态生成核验说明。陈述、依据和核验范围由作者填写。

## 只改受影响的综述节

整合人维护 `docs/living-survey.md` 的总题和导言、共享主线及前沿. 已有小节按原题名修订, 不覆盖已有证明原件. 新小节放 `research/survey/`, 以短前缀控制排序, 标题不得重复. 仍用 [原有链接写法](living-research.md), 如 `[两组的估计](#claim-Pair)`. 先核对正文和实际前提, 对本节提交 `{"sync":["两组的计数"]}`. 不使用全书 `*` 代替阅读. 在已安装工作流目录运行:

```sh
python scripts/result_record.py P --bind Pair
python scripts/math_harness.py research --project P --input section.json
python scripts/math_harness.py modules --project P
python scripts/math_harness.py brief --project P --claim Pair
```

先看 `flow plan --project P --base origin/main` 列出的受影响节。若 `joint` 中有共同批次，用各入口的 `--claim` 一同预检，不在推论之间添加虚假的 `needs`。修订和同步后，`flow stage` 在独立检出中按小节合并：主线未改这一节时带入作者修订，其他小节保留主线内容。双方都改过同一节且内容不同时，先与主线合稿，再重新同步。预览确认以前不要改动发布分支。

复核依据随本节提交. 更改一条前提会提示所有受影响的章节, 只同步一节不会消除其余提示. `modules --show` 只输出合成索引, Desk、审阅包和合入复用读相同的原件. 元数据检查不代替对证明的核验. 研究者不并行改总清单、总图或 GitHub 导出稿.

若出现 `references`，先按文件和行号检查引用。另一篇尚未合入时，使用 `joint` 给出的合稿入口。主线缺少新问题时，先把对应问题的原文与登记同步给合作者，保留 `kind: "question"`。路线目标、条件、实例由系统按登记版本比较，无需为此增加 `needs` 或重复写阅读链接。

## 交付检查与增量审阅

作者用 `mathdesk result . --bind Pair` 登记示例，再用 `mathdesk flow plan --project . --base origin/main` 核对交付范围。按需[发起复审](agent-review.md)。

有基线时在拟交付的干净检出执行 `python scripts/math_harness.py ci --project P --base origin/main` (替换为实际目标提交). 它读当前文件和本地 Git 对象, 不推送. 不加 `--base` 为整库检查, 不要求旧项目先补齐历史回执才能开始协作. 不对未受信任的检出运行其中的脚本.

- 检查目录、编号、引用、核验说明、受影响的下游与综述节。登记不要求 Lean 或独审。既有报告按其原版核对。构建产物与私有文件留在本机。
- PR 页面并列新旧陈述。对假设、结论或引文有疑问时，可就该版本另请复审。
- 只在授权后启用 GitHub Actions. 从已信任的工作流运行 `ci --project P --install reader` 写入标准库检查器, 单独审查合入. 再从含它的主线另开分支, 用 `ci --project P --install workflow` 添加工作流. 均只写本地缺少的文件. 既有脚本不一致时人工比较升级, 不覆盖. 不支持 Actions 的项目仍可本地检查.
- PR 工作流从目标提交加载检查器, 读取 GitHub 的试合并结果, 不执行候选项目代码. 它与主线检查器本身同样需要有人审阅, 特别是修改工作流时. 在 Desk 查看当前两端版本的检查详情, 不沿用旧提交的绿灯. 目标变动或无法试合并时, 更新工作分支后再检查.

## 推送和复用

1. 只提交准备交付的路径. 在干净检出里检查原件、依赖、回执和可复现性. 先确认目标远端名和真实默认分支, 取得当前基线后用 `python scripts/math_harness.py pr --project P --remote upstream --base trunk`. 该命令只读本地跟踪引用, 显示未提交项、基线变化和历史中的私有路径, 不检查内容中的密钥或版权. 有 hold 先解决. 仅取模板用 `pr --lang zh` 或 `--lang en`.
2. 明确获准才推工作分支, 不直推默认分支. 核实来源仓、分支和目标, 复用同一 PR 或开草稿. 按模板说明变化、证明位置、实测与待审点. 未完全解决的问题只关联, 不自动关闭. 发送状态不明先回读. 不让作者自批.
3. [独立复核](agent-review.md)必须针对实际基线和候选. 新提交或主线前进后, 重查差异和受影响前提. 合入需另获授权. 从实际合入的版本复查引用、受影响的下游和复核附录. 旧清单的并行追加才考虑 `--combine`, 模块直接由 Git 合并.
4. 各小节无待核对后, 整合人运行 `research --project P --github` 统一生成公开阅读版, 检查链接, 随最后一个整合 PR 一并提交. 从新检出用 `merged_results.py --project P --claim Pair` 确认能复用到什么范围. 运行进度 `state/lean-progress.json`、批注和凭据留在本机; 交付的是绑定的原件和核验报告.

## 可核验的拆题

一条路线只写一次, 就在提出它的命题中. 例如要证明函数族中的每个 $f$ 在 $[0,1]$ 上恰有一个零点 (T), 可分别检验每个 $f$ 连续且两端异号 (A)、每个 $f$ 严格递增 (B). 给每个条件单独登记完整陈述. 把下面的字段写在“若 A 和 B 成立, 则 T 成立”这一项 R 上:

```json
{"route":{"goal":"T","conditions":["A","B"],"test":"函数在端点附近也严格递增吗?"}}
```

- 纯思路可单独提 PR: 用 `kind: open` 把思路写进 `text`, 将同一组字段放在 `proposed_route` 下. 有原稿可附 `note`. 详见[署名与采纳](harness.md#proposal). 旧版按开放问题读取. 交接中的 `map.route` 按条目类型自动选择写入位置. 同一路线的条件要**同时成立**. 另一种充分方案另写一项, 沿用同一目标. 再拆 A 时, 直接让新路线指向 A. 多个独立问题各自作目标, 不强接成一条推理. 方向总览优先显示主问题 Q1 和 `frontier` 中的目标.
- 方法自由. 只记录会影响下一次判断的变化. 有具体实例时, 用 `"example":"E"` 代替 `test`; 单个实例不能代替全称证明. 成稿用独立的条件命题, 明写假设, 只把证明实际使用的结果列在 `needs` 中. 已绑定的稿件另立版本.
- 如果反例 C 表明 B 不成立, 在 C 上用 `kind: counterexample` 和 `links: [{"type":"refutes","id":"B"}]`. 例如族中若有 $f(x)=1/2-x$, 它不是递增函数, 却仍恰有一个零点. 此时不能把 C 指向 T. 某次尝试失败、数值异常或暂未找到证明, 只记缺口和重访条件.
- 新项目用 `research/results/<ID>/claim.json`, 旧项目沿用 `state/claims.json`. 保存即派生反向关联. 也可在[交接时补上关系](harness.md#map), 两种写法选一种. 不在第二处复制陈述或手写复核等级.

**接续与校正.** `brief --project P --claim C` 从反例回看目标和受影响的方案. 换成条件或路线编号也可查. 查清 `unlinked_counterexamples` 的反驳对象, 别靠题名猜测. 旧条件的文本或范围变了, 核对实际使用它的分支和 `revisit` 里的综述节. 手写地图仅改相关段落, 不覆盖绑定旧版的图.

独立整稿比对使用 `catalog` 同时核对归约及反例指向, 不另派人. 即使只用于说明适用范围, 也把关键对照定义和出处放入可分享的 `review/references.md`. 只有严格核验且指向本版陈述的反例才暂停相应路线; 旧版或不完整证据显示为待核线索. 改变所指陈述会使旧对应关系失效, 不改原证明等级. 一条路线受阻不关闭母题. 条件齐备可[准备组装稿](harness.md#assemble), 仍须核验完整结论. 协作仓在受信任的主线单独更新检查器, 比较与送审使用同版阅读器.
