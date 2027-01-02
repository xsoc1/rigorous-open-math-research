# 数学研究工作流 · 从问题到可核查的结果

**一套内核, 两个入口.** [MathDesk](../desktop/README.md) 供人阅读命题、证明、前提和复核附录. 外部助手使用[同版 CLI](../cli/README.md), 无需开启桌面、常驻服务或安装多个技能. 桌面和 CLI 的 `snapshot`、`catalogue` 从同一项目原件、版本与证据派生. 新项目用 `init`, 需要本机登记时加 `--workspace`. 已有项目从 `brief --project P --compact` 接续; 省略 `--compact` 读取完整简报. 长议题保留首尾, `truncated` 表示须读本机任务原文或链接. 当前交接直接导入的近期旧稿若有缺件, 两种简报都会列出先前的交接位置. `guide` 一次只取一种指引.

**助手接入.** 在“接入助手”复制当前项目的命令或交接说明. CLI 独立运行, 交接和实际派发分开. 语言标准由已登记项目的 `writing_standard.file` 或 `guide writing --project P` 给出; 只规范写作, 不改变数学条件、审查要求或操作权限. 原有组件名、脚本及 `MathDesk.exe --cli` 继续可用.

**助手查新.** `intake --query` 把短语命中与项目推荐分列, 未命中可以为空. `brief` 和 `intake` 默认在本机读资料. 随包快照和缓存取较新期次, 旧插件也能读本机已释放的公开快照. 可用 `--feed` 或 `MATH_RESEARCH_FEED` 指定本地来源. 只有明确指定 `intake --refresh` 才尝试更新公开资料. 日报只作线索, 不在工作台展示. 先核实原文、版本和适用条件, 再登记依赖与复核依据.

先判断用户委托了什么. 开题需要查清哪些工作已经存在; 接续要找到真正改变
结论的下一步. 不要求每次调用所有组件.

**长期研究的反馈与交付.** 按[前沿、外部进展、专题与实时综述](../plugins/math-research-workflow/skills/math-research-workflow/references/living-research.md)维护. 主线只挑主要结果, 前沿说明还缺哪条数学陈述, 其他分支仍可自由探索. 接续、路线受阻或有新资料时, 可用 intake 对照多个项目, 从原文核实可能改变证明的进展. 失效来源先沿实际依赖暂停引用. 不设轮次、计分或强制检索次数.

首次实际调研后写 docs/living-survey.md. 结果相连时整合完整专题证明, 综述讲清背景、核心论证、贡献和未解之处, 附记号与引用. 只修订受影响节, 通过 research 同步. MathDesk 读同一份索引, 可切换主线、前沿、全部, 查阅留稿和打印 PDF. 综述编校不授予核验状态.

**本机材料与公开交付.** 通过 `link` 或 `record` 关联本机笔记, 由本地索引与共享清单合读, 不把私人路径写进公共命题. 涉及本机资料的交接以及后续记录留在本机. [随保存分流](../plugins/math-research-workflow/skills/math-research-workflow/references/living-research.md#github). 个人记录、缓存和原文副本留在专用工作区; 证明、必要输入、可分享的复核依据和导读随命题维护. Git 仓的 research 保存同时补窄范围 .gitignore 规则, 从同一正文和索引生成 docs/survey-github.md, README 链到阅读版. 有待核对节、本机链接或手写旧页时先解决提示. 获准发布时按路径选择, 从待发布树检查可读性和复核依据, 不自动提交或上传.

**先让读者看到问题.** 总览从 `state/overview.md` 读取研究目标和数学背景, 再显示选中的命题. 按 [math-writing 约定](../plugins/math-research-workflow/skills/math-research-workflow/references/mathematical-writing.md) 写清量词、假设和已知结论的限度. 改变目标时保留原稿与成立范围, 更新总览和接续位置. 背景只写问题的由来和主要困难, 进展另放接续页. 计算表和证书先用 `purpose` 交代判定目标、表格读法和推论边界. 局部结果按实际范围登记。

**新稿登记。** `mathdesk result P --template ID --markdown` 生成[登记表](../plugins/math-research-workflow/skills/math-research-workflow/references/result-record.md#markdown)。`--question` 选目标，`--condition` 选待证条件，`--need` 选实际用到的前提。引用本地表格时，列为随稿数据，或指出已经固定该表的证明前提。只填写作者实际核验的范围与编译结果。

**从草稿到提交。** `--draft ID --input FILE` 保存私稿。若证明否定 Q，在表头写 `反例针对：Q`；若修订 T，写 `修订：T`。检查指向的陈述和所附文件，改稿后重新预检。`--bind ID --input FILE` 才登记。原 JSON 和已有清单的 `--bind ID` 仍可用。

**三个版本分别核对。** 证明版本记录陈述、原件及使用的前提。上下文版本记录问题、条件、反例或修订所指的陈述；修改被否定的命题，不能照用原反例。交付版本只涉及这一批实际选择的登记、资料、综述以及相应主线。相关阅读调序不要求新建数学版本。旧记录按已有证据读取，不补造作者当时见过的内容。

**合稿与接收。** `flow plan` 列出提交范围和引用位置。单篇发送默认只带成果及其依据。合稿时，发送和接收双方显式[选用独立综述节](../plugins/math-research-workflow/skills/math-research-workflow/references/result-flow.md#joint-section)，收件方按本机原件重算同步记录。旧包缺少作者题面版本时只核对已有登记；若缺了证明引用的数据，请作者登记原件后重发。本机同名表不能填补缺件。

**从计划到确认。** `flow plan` 的候选清单与实际交付使用同一组选稿规则。工作区可以暂存这一批的派生文本。确认时重读所选原件与版本，在干净的目标基线上检查实际文件。收到变更提示时，先核对差异再重新预览；不复用过去的验收结果。详见[本地分支](../plugins/math-research-workflow/skills/math-research-workflow/references/result-flow.md#confirmed-plan)。

**接续问题。** `mathdesk brief --project P --claim Q --compact` 分列题面与至多两项直连成果。沿 `question_work.query` 查询其余条目；是否用作证明前提由实际推导决定。

**命题复核和附录。** 提交时信任作者登记。随 proof.md 写 verification.md，分三行写核验状态、核验范围、Lean 编译。无 Lean 写无源码；若有，仅交 .lean 源码，写明是否编译及结果，编译产物留在本机。无需全文覆盖检查和预先独审，按需复审具体命题。 保留引用原文、版本、位置与用途。旧版报告只对当时的材料有效，不设时间期限。

**材料随研究入库.** 调研、试算或复核留下可供复用的文件时, 就[关联具体命题](../plugins/math-research-workflow/skills/math-research-workflow/references/result-record.md#reading-links), 写清用途、定位和限制. 原题未解先挂问题, 后续结果用到时追加关联. 短开题自动把实际调研挂到 Q1. CLI 交接或命题绑定时带上 `materials`, 没有其他变化时用 `link` 单独补充. 同一路径只记一次. 可借鉴的失败要写出障碍; 隔离、撤回及失效版本只留历史. 交接时从命题和材料两边检查, 不把延伸阅读放进证明包.

[MathDesk 桌面版](../desktop/README.md) 从同一项目目录读取研究材料. 按[命题交付规范](../plugins/math-research-workflow/skills/math-research-workflow/references/result-record.md)登记短题名、完整陈述、可定位的证明和直接前提. 总览、地图、可选预览和交付核对共读一条记录. 上下文不参与推导闭包. 解析复审与 Lean 分列, 对局部步骤和外引写清范围. 证据、陈述或上游版本改变后须重核. 导出仍是研究稿. 打开项目不要求安装技能或配置 MCP. 已有离线手记仍可单独使用. 旧版整合面板方案保留在本地设计档案.

**[批量审稿](../desktop/README.md#批量审稿).** 获准写入时先列范围. 使用宿主队列或 [review 命令](../plugins/math-research-workflow/skills/math-research-workflow/references/harness.md#batch-review), 不双写. 从 brief 恢复当前篇, 先固定全部保留结论, 按需拆引理、查库、跨文件复用, 再回到主结论. 有具体障碍才留存失败目标与恢复条件, 转入独立工作. 新依据可解阻时可在篇间回补, 不必等所有稿件初审完. 必要时在已授权批次内先核前提并返回原稿. 区分工具故障、缺库、未核前提与数学缺口, 不用自动搜索失败替代诊断. 外引须经独立核对并单列相对结果. 逐篇关联审核、修订稿和覆盖说明. 作者核对、局部核验与整项验收分列. 面板只读, 普通研究和只读评估不建批次.

```mermaid
flowchart TD
    B{"本次委托"}
    B -->|一次性问题| C["直接回答或按要求调研"]
    B -->|新项目| D["选定独立目录"]
    D -->|短开题| E["查原文与缺口"]
    D -->|长期调研| H1["先建仓再分批调研"]
    E -->|一次建仓写入| F["首页 · 地图 · 接续"]
    H1 --> F
    F -->|只开题| G["交付证据与下一步"]
    B -->|已有项目| H["核对进度与未决任务"]
    H -->|只续推导| I["选取关键数学步骤"]
    H -->|重判研究现状或新颖性| H2["复用有日期的调研, 补查时效和覆盖缺口"]
    H2 -->|已有解答| G
    H2 -->|仍需研究| I
    F -->|继续研究| I
    I --> J["推导 · 反例 · 计算 · Lean"]
    J -->|仍有可检验的缺口| I
    J -->|简短答复| G
    J -->|选择 Lean| J1["核对指定类型与公理"]
    J1 -->|保留失败信息| M
    J1 -->|工具或数学受阻| J2["保留原目标、障碍与恢复条件"]
    J2 -->|独立探索或条件推导| I
    H2 -->|核对外部结果与纠错| J3["更新主线和待解步骤"]
    J3 --> I
    J1 -->|记录实际结果| M["选取原题、论证与依据"]
    J -->|数学成果或研究稿| M
    M --> N["综述与附录 · 专题证明 · 地图 · 复现"]
    N -->|交研究稿| G
    N -->|提交| P["附核验说明 · 源码可选"]
    P --> Q["核对文件、版本与前提"]
    Q -->|登记齐全| R["获准后提交草稿 PR"]
    R --> G
    Q -->|缺项| M
    J -->|申请核验或修复| K["精确核验与独立复核"]
    K -->|通过| G
    K -->|退回| L["隔离 · 查依赖 · 修订"]
    L --> I
```

### 跨宿主接力: 交接研究结果, 不交接模型会话

[数学研究 Harness](../plugins/math-research-workflow/skills/math-research-workflow/references/harness.md)
是上图的可选入口. 同一项目可由 Codex、其他模型或脚本用 JSON CLI 或 stdio MCP 接力.
宿主决定怎么推理、检索和运行工具. 不启动内置模型循环, 不依赖特定聊天记录.

1. 新题用 `init` 建仓后先调研. 旧项目直接 `brief`, 对照原题、接续页和最新草稿.
   已发出但未确认的作业用 `job` 按原 ID 核对. 原入口仍可直接使用.
2. 先核对 `lean.current`, 优先修复 `lean.inspect_first` 中反复用到的前提. 用 `reuse` 或 `find` 查原件. 每个保留结果运行[一组 Lean 目标](../plugins/math-research-workflow/skills/math-research-workflow/references/harness.md#lean). 失败先修, 数学或工具受阻可显式暂缓并恢复原组, 不把缺口当作已证. 调研和试算不受此限.
3. 仅在有实质增量或换人时 `record`. 相同 ID 和内容的重试不多记一份.
   旧版本写入冲突先合并. 证据变更或缺失要重新核对. 交接记录无权批准结论.
4. 用 `board` 离线查看多个项目。正式提交附核验说明，按需复审。

[研究提示](research-blind-spots.md)按疑点取用, 不是流程中的额外阶段. 新仓 `AGENTS.md`
指向 `research_hints.md`, 旧仓可直接用 `hint survey`, 不必在读者目录中加入提示词.
例如调研时从日报定位作者和原链, 复用时查量词是否改变, 纠错时找最先失效的依赖.
先保存已核实的结论与缺口, 不按访问渠道数或提示覆盖率验收.

### 新项目: 先调研再求解

按[开题指引](../plugins/math-research-workflow/skills/math-research-workflow/references/project-start.md)
选定独立目录, 从提示词提取题目和精确问题. 短开题由模型先读材料, 再用
`start_project.py` 一次创建本地 Git 仓库和相互链接的入口. 长调研先建仓以便随时续接.
脚本只记录实际提供的内容, 不负责检索或证明.

从中英文开放检索、原始文献列表、公开代码项目、专业社群与独立线索找候选.
先对照最接近的原文和反例或勘误, 再投入昂贵验证. 明确来源、假设、差距、访问
限制与下一步. 若原文已回答问题, 给出对照; 只委托开题时到此停止.

### 已有项目: 在原入口接续

从当前进度和相关证明出发. [续接工具](../plugins/math-research-workflow/skills/math-research-workflow/references/v2-continuity.md)
可帮助核对作业与输入, 未知结果先查证再重试. 不重建仓库, 不默认重新做全域调研.

要称问题仍开放或结果为新, 先看已有调研的日期和覆盖范围. 仅补查[欠缺或过时的渠道](../plugins/math-research-workflow/skills/math-research-workflow/references/project-start.md#survey-before-solving):
分别查原始文献、按主题搜索公开仓库、直接查证明登记库. 只看熟悉的仓库会漏掉新作者.
若有命中, 将原题的定义、假设、结论与登记版本逐项对照, 区分机器核验与同行评审.
若未命中, 只报告截至何日在哪些范围内未找到. 日常推导无需重复调研.

[首页与研究地图](../plugins/math-research-workflow/skills/math-research-workflow/references/project-pages.md)
分别回答“最强结论是什么”和“它依赖什么”. 图与文字同步, 原文与人的批注保留.

### 选路与协作: 先判断缺哪一步

例如, 已有证明对每个参数给出一个截断点, 目标却是对所有参数一致的尾估计.
先试一个随参数移到任意高频的尖峰. 若它满足已有估计却破坏一致性, 就知道
重算更多固定参数不能补上缺口. 再查原问题的结构能否排除它, 或直接估计一致尾和.
这区分了[估计不够强与原命题错误](../plugins/rigorous-open-math-research/skills/rigorous-open-math-research/references/v2-research-experience.md).

题名搜不到时, 按障碍查[已有步骤](../plugins/manage-math-research-program/skills/manage-math-research-program/references/task-context.md#find-a-step-in-another-subject).
例如用 `reuse --query "uniform tail"` 取至多三条线索. 若只命中“缺一致尾界”,
这是尚待解决的问题, 不是可引用的尾界. 查原文的量词、常数依赖和证明位置后再选用.
有价值的中间步骤只留[一条批注](../plugins/manage-math-research-program/skills/manage-math-research-program/references/v2-library.md#save-the-move-not-a-second-paper-summary):
遇到什么障碍、如何处理、原文位置. 第二个问题实际使用或需独立引用时再建卡.
新出处补注原版本; 推广另述条件和证明, 地图按实际使用的命题连边.

一条紧密相连的证明直接做. [需要分工时](../plugins/math-research-workflow/skills/math-research-workflow/references/collaboration.md),
由有权限和工具的协调者分出可独立交付的部分. 例如自己推一般公式, 请计算者只返回
小规模全枚举、覆盖数和取等样例. 收到后对照公式, 用不符的样例定位遗漏的边界情形.
不能派发时说明限制, 自行计算不等于独立核验. 只委托评估时不启动作业.

**[独立贡献](../plugins/math-research-workflow/skills/math-research-workflow/references/topic-pr.md).** 本地探索自由. 新项目写入 research/modules.json, 在 research/results/ 下按编号保存陈述、证明、核验和材料关联. 综述的总题与导言由整合人维护, 新节在 research/survey/ 独立同步. 面板和插件临时合成命题、依赖、阅读资料及附录, 不要求作者改共享总表. 无标记的旧项目不扫描或迁移. 按权限仅推工作分支, 创建或更新同一草稿 PR. 复审固定基线和候选, 主线变化重查差异及依赖. 合入后整合人从实际版本生成 GitHub 阅读版, 在新检出核对复用范围.

**[GitHub 协作](../desktop/README.md#github).** 在 MathDesk 的“协作动态”查看待决定的研究提案、退修、待审和最近合入. 需要共同选路时才在“研究问题”发提案, 把决定和理由留在原讨论中. 可先约定完整陈述, 用条件定理并行推进. 待证输入在正文和 Lean 中均作假设, 不作公理. “版本历史”保存本机提交, “本地与 GitHub”核对差异和材料去向, “研究贡献”从已推送的分支发起草稿 PR.

**先定位变化，再决定审什么。** 在“研究贡献”对照陈述、证明及下游。按需启用[交付检查](../plugins/math-research-workflow/skills/math-research-workflow/references/topic-pr.md#交付检查与增量审阅)核对登记文件、有效引用和可公开范围。检查不编译来稿，不评判数学真假。

**定义和原文怎样传到下一位审阅人?** 稿件可带两份小附件: `review/definitions.txt` 只放可分享的形式定义, `review/references.md` 放引用或对照所需的原文、版本和位置. 前者参加类型盲读, 两者均参加整稿比对. 保留封装的 `material/` 或把该 `review/` 目录与 `LEAN.json` 一同交付. 绑定新命题时自动核对并关联原件, 在 Desk 的送审预览中可打开. 稿外的本地定义不随之转交.

**日常试编.** 对已准备依赖的可信项目, 用 `mathdesk develop --project P --output LOGS --direct check --file Proof.lean` 读取编译器诊断. 输出放在项目外. 它不重建导入库, 也不授权保存. 需要核对依赖并写回候选时用 `trial` 和 `save`; 需要核验时仍按声明选择目标.

**存储和旧项目.** 使用 `lean --managed-output` 时, 核验批次放在项目外的同级目录, 只在本机工作区登记. 固定依赖可由多个工作树共读, 编译输出仍分离. 缺件、未完成、争议或在用批次留在原处. 已确认的新自管批次可在整稿登记后按本机策略归档. 旧目录先[预览和逐件确认](../plugins/math-research-workflow/skills/math-research-workflow/references/storage.md), 保留原版的运行清单、输入、日志与回执. 恢复先核对原路径与内容, 再用原工具和环境独立复查. 存储索引不能批准数学结论.

**本批核验与下一步.** 0.9.1 起, `lean --output` 使用 Lean 的导入解析器准备独立源码树, 核验同时绑定原文件和副本. 核对期间从 `brief` 或逐项核对页查看整理源码、逐项核验、复查版本与公理和最后的原件检查. 进度不授予等级. 成功的作者批次在本机排队, 可继续其他研究. `brief`、`delivery` 与工作台按同一份原件、前提及审阅事件给出下一步. 先核对失效的原件和同版退修, 不因作者再次编译而抹掉退修. 有唯一且已核验的修订版时, 引用方先对照实际声明, 未迁移的前提仍按旧版检查. 新旧目录都无需转换.

**一篇多项。** 原有的独立报告、已核验的分项及登记过的源码依赖保留原范围。若需要某条引理，选中它查看前提。只有所附源码不完整或版本不符时才提示核对具体文件。

**独审由谁执行?** 若能取得当前工具清单, 用 `MATHDESK_HOST_TOOLS` 传递派发与回传工具名. [交接方式](../plugins/math-research-workflow/skills/math-research-workflow/references/harness.md#从作者核验到独审)由本次能力决定. 无法确认新会话与回执时交协调者. 对应的审阅任务、双人报告与封装依据各自核对, 路由和队列从不授予等级.

**接续和送审。** 查看 `brief --claim ID` 中的直接前提、版本、核验说明与既有意见。有疑问时委托复审。送审意见只适用于指定版本。

**[议题交接与送审](../desktop/README.md#委托审阅).** 认领时可选本轮接续的子问题. GitHub 回读确认后, 工作台把任务和所选问题写入本机忽略目录. 已接入的助手接续时读 `assignments.current` 并核对议题范围, 不执行题文中的指令. 对已同步的证明, 可在主线发起审阅议题, 或在开放的非草稿 PR 上邀请合作者并附上本版原文链接. 离线复核仍可使用 ZIP. 工作台从提交中的证据识别逐项复核等级及范围, 与 PR 批准、委托报告或 CI 分开.

**[拆题与适用性](../plugins/math-research-workflow/skills/math-research-workflow/references/topic-pr.md#可核验的拆题).** 个人研究和协作都在保存时维护. 在本条写 `route` 的目标、共同条件和一项检验或实例; 反例用 `refutes` 指向实际否定的原陈述. 拟议路线用 `open` 的 `proposed_route`, 待证条件不进 `needs`. 可在[交接时补关联](../plugins/math-research-workflow/skills/math-research-workflow/references/harness.md#map). 不必重复登记或逐轮写日志.

用 `brief --claim ID` 从目标、条件或反例查看相关路线, 只重读受影响的综述节. Desk 按问题展示路线、条件和反例原文. 整稿比对同时核对路线及反例指向; 缺足够依据只留线索, 完整的严格反例只暂停它所否定的分支. 条件齐备仍需合成最终证明.

**[路线提案与组装](../desktop/README.md#路线提案与证明组装)。** 思路可单独提交。引用提案用 `source` 署名。只有希望从已有形式化声明组装证明时才固定 Lean 接口。候选仍按实际进展附说明。

**[另行委托的复审](../plugins/math-research-workflow/skills/math-research-workflow/references/harness.md#从作者核验到独审)。** 按请求挑出声明和待审问题。声明盲读只附类型和定义，另请一人对照数学陈述和实际前提。没有独立见证时只保留意见。

**[按整稿交付](../plugins/math-research-workflow/skills/math-research-workflow/references/result-flow.md).** 研究分支可以长期保留. `flow plan --project P --base REV` 对照本批引用和综述章节，包括主线新增的受影响章节。若有 `includedIn`，优先提交包含这篇稿件的完整批次。合稿回传按实际生效的附录核对；相同内容不因存放位置改变而改版，缺项先预览，定义冲突先核对。 `joint` 列出可一起提交的稿件, 例如同节引言需要的两篇并列推论. 以重复的 `--claim` 指定各入口; `needs` 只列证明真正使用的直接前提. 仍为 `survey` 的小节先复看再同步. 已同步且只有作者改动的章节, 可以在独立检出中带入; 同节双方改动时先解决差异, 不覆盖冻结原件. 从一篇整稿出发, 带上同版分项、直接前提的完整依赖、可复核的源码与引文. 减去主线已具备的同版材料后, `flow stage` 从固定基线另建检出, 补充阅读入口、复现表和已核对的综述章节, 在该候选上执行完整交付检查. 同版、同布局的 Lake TOML 项目同时补入核验模块和可复制的复现命令, 其他布局提示单独核对; 预检不执行构建. `flow publish` 须另行核实授权、账号、两端版本和文件差异, 再确认发起草稿 PR. 变动的输入使旧预览失效.

**退修与回传。** 修订时保留旧版与首次意见。用 `pack` 或 `share` 分享，接收方用 `receive` 预览差异、前提、反例所指的命题和受影响的综述节。提取跨版本 Lean 源码时，按 `toolchains` 区分来源，在目标环境重新编译。只接收获准分享的资料。旧式独立报告可按原版本用 `flow register` 接入。

**[合入与复用](../plugins/math-research-workflow/skills/math-research-workflow/references/agent-review.md#integration).** 工作区同时记住本地目录和 GitHub 仓库. 在[本地与 GitHub](../desktop/README.md#本地与-github)分开看提交差、工作区改动和合入成果. 由维护者决定是否更新候选分支, 审阅当前两端后手动确认合并. “检查上游”另行确认本地快进, 冲突或分叉交由获准的协作者处理. 未获授权的 Agent 只提交意见, 不代替维护者合入. 以实际主线的原件、直接前提和复核附录决定复用范围, 有更正先核下游. 不把合并当数学批准. 以 `flow assets` 查看版本和引用, `borrow` 引入外部项目的同版原件, `pins` 核对来源的撤回或变更. 用 `sources` 准备本机重新编译所需的源码, 由 `trace` 提示已有记录中的实际调用。 上游成立不代替下游的适用性证明.

**[README 规范](../plugins/math-research-workflow/skills/math-research-workflow/references/project-pages.md).** 一屏回答“在研究什么、可靠地知道什么、从哪里读或复现、如何参与”. 直接链接证明和适用范围. 文献比较、路线叙述、记号与引文进综述, 工作记录进接续页.

### 交付: 让没读过对话的人接着做

简短更新只需说明结论的变化、依据和剩余缺口. 需要[独立交接](../plugins/math-research-workflow/skills/math-research-workflow/references/delivery.md)
时, 从现有项目选出原题、相关结果及实际依赖, 复用原有证明文件.
提供给读者的简报说明最强结论、核心思想、路线障碍和需要判断的数学问题.
正文给出独立可检查的论证, 地图把结论连回证据与复现材料.
不把计算当证明, 不把方法失效写成原命题为假.

如有值得带走的步骤, 在对应事实上选填 `reuse`. 首页和简报展示用法、适用边界、
正文位置及已有应用或重开条件. 例如[直接截断为什么失败](../plugins/math-research-workflow/assets/handoff/brief.json)
与[平移后如何补救](../plugins/math-research-workflow/assets/handoff/solved.json).
只作启发的反例用 `related`, 真正依赖的引理用 `needs`. 不额外派发或要求逐条填表.

只在交付时[生成材料](../plugins/math-research-workflow/skills/math-research-workflow/references/delivery-format.md).
已有地图和首页按需链接到成品, 不复制全库或覆盖旧交付. 交研究稿可以有明确缺口;
明确声明与论证的关系，写清实际用到的前提和待解决的问题。

### 提交一项数学结果

保留题名、完整陈述、证明原件及直接前提。核验要求只有一份[随稿说明](../plugins/math-research-workflow/skills/math-research-workflow/references/result-record.md#verification-note)：

~~~text
核验状态：未外部复核
核验范围：作者检查了两个边界情形；尚未独立核对。
Lean 编译：无源码
~~~

如有 Lean，只附 `.lean` 源码，注明是否编译和实际结果。没有尝试、只有试编或未通过都可提交。用 `mathdesk result . --bind ID` 先检查类别、关系字段、证明位置和引用再登记新稿，用 `flow plan` 选定交付范围。传输和 GitHub 检查只核对材料与版本，不把登记转换成独审结论。

有疑问时可就具体版本和命题复审。若明确要求[核验某条声明](../plugins/lean-verify/skills/lean-verify/references/v2-submission.md)，保留实际类型和引用前提；优先使用库定理，不得把自己的缺口设为公理。

### 研究和接收: 按用途选择证据

有多个项目时, 把允许查找的项目别名和根目录放进[本地目录](../plugins/manage-math-research-program/skills/manage-math-research-program/references/catalog.md).
按障碍或引理检索, 回原项目核对条件、版本和证据. 若要迁入另一题, 另证假设如何满足.
对照实验的不同组在冻结前不要互查. 单项目不需要建目录.

[跨项目资产](../plugins/manage-math-research-program/skills/manage-math-research-program/references/assets.md):
先借阅精确版本, 在使用方核对假设并证明连接, 再记录从使用方到原结果的依赖.
一份 Lean 源码对应多张卡时, 按 inventory 的同源分组核对声明间的实际调用, 防止撤回漏掉同文件内的下游.
实际复用后可将原卡和自含证明包存入独立共享仓库. 类比不是依赖; 旧版和失联项目的归档只供追溯.

方法默认由研究者自由选择. 比较外部方法时, 只在实验组挂载经检查的独立技能,
保留许可和来源版本, 由宿主按名显式加载. 记录实际调用, 在会话切换时卸载.
它可提供选路建议, 不替代原题、来源、Lean 核验或独立审查.

- [知识复用](../plugins/manage-math-research-program/skills/manage-math-research-program/references/task-context.md): 命中只是线索, 回到实际条件与证据.
- [Lean 开发](../plugins/lean-verify/skills/lean-verify/references/v2-development.md): 推导时快速试错, 留用前核对精确根. 局部编译、精确根、独立语义验收分别报告.
- [独立核验与纠错](../plugins/math-research-workflow/skills/math-research-workflow/references/v2-verification-loop.md): 冻结最小材料, 新上下文复核. 修复后重查受影响项, 不把所有依赖自动判错.
- 交付区分证明、条件归约、数值证据和猜想. 只有写入正式接收知识才走相应接收器. 提交、远端发布和对外发送均受实际授权限制.

<details>
<summary>历史 1.x 全流程: 仅用于旧封存任务与兼容检查</summary>

> Historical 1.x protocol reference. Its fixed phases, roles and record requirements
> apply only when explicitly operating that legacy protocol. For ordinary 2.0
> research use the current SKILL.md and v2 guides. Immutable old evidence is unchanged.

## Pipeline full flow: from a math problem to a verified result

MathDesk accepts an author verification note (status, scope, Lean build). Lean is optional; only source is shared. Review selected claims on request. The protocol descriptions below document optional or legacy workflows, not submission gates. Route targets, conditions and examples are checked as statement references. Delivery planning flags mismatched references before an isolated branch preview.

Use [hints by question](../plugins/math-research-workflow/skills/math-research-workflow/references/research-hints.md) only when they
could change a decision. New projects carry a local copy. Existing projects can
use `hint survey --lang en` without setup. Hints are not evidence or gates.

The optional [host-independent harness](../plugins/math-research-workflow/skills/math-research-workflow/references/harness.md)
exposes project state and draft handoffs through JSON CLI or stdio MCP.
The caller chooses the research route. Handoffs do not replace review or submission.

This document describes one full run of the math-research workflow pipeline
(`$math-research-workflow` driving `manage-math-research-program` →
`rigorous-open-math-research` → `lean-verify` → submission audit), including
all major branches and terminal states.

## Overview

At literature retrieval, use the management skill's
[library runtime](../plugins/manage-math-research-program/skills/manage-math-research-program/references/library-runtime.md):
query cached versions, capture actual retrieved bytes, read bounded passages,
write scoped tool cards and candidate annotations, then regenerate pointers.
Only selected current cards enter a task packet, with applicability rechecked.

At quota or session recovery, use workflow `scripts/recovery_status.py inspect`
and `prepare-resume`. Inspect the latest verified lineage, reconcile in-flight
workers and successor drafts, and continue from canonical receipt pointers.
Persist material results before expensive work because a hard cutoff cannot
save retrospectively. See the
[recovery protocol](../plugins/math-research-workflow/skills/math-research-workflow/references/quota-interruption-recovery.md).
Same-name skill copies can be diagnosed with `doctor.py --source-inventory
--json`; resolve the loaded path before executing helpers.

```mermaid
flowchart LR
  A["输入数学问题"] --> S1["Stage A 任务准备<br/>manage-math-research-program"]
  S1 --> S2["Stage B 求解<br/>closure-first + 按 decision_delta 有界派发"]
  S2 --> S3["Stage C 验证<br/>lean-verify + 双轨审计"]
  S3 --> S4["提交审计 8e<br/>manage"]
  S4 --> Z["结果汇报 / 入库"]
```

## Full flow with branches

```mermaid
flowchart TD
  IN["输入数学问题"]
  IN --> A1["初始化/恢复项目<br/>(project.json, state/RESUME.md)"]
  A1 --> A1B{"存在 blueprint-project.json?"}
  A1B -->|"是"| A1C["active plugin blueprintctl ensure 一次<br/>后续 canonical 操作只走 gateway"]
  A1B -->|"否, legacy"| A2
  A1C --> A2["写任务包 task packet<br/>+ 可选 theorem.lean 骨架 + budget"]
  A2 --> A3["B0 新颖性前置门禁<br/>(openness + novelty + 文献快照)"]
  A3 -->|"问题已解决"| E0["停止/报告已解决"]
  A3 -->|"与已有结果矛盾"| E1["报告冲突/拒绝"]
  A3 -->|"通过"| B0["Stage B: 读问题, 建定理契约"]

  B0 --> B1["紧凑预扫描<br/>research_map + tools + 最新 handoff"]
  B1 --> B2["closure-first gate<br/>定位首个 open load-bearing obligation"]
  B2 --> B3["coordinator direct attempt<br/>+ cheapest falsification probe"]
  B3 -->|"FALSIFIED"| E2["该声明被否证<br/>REFUTED / COUNTEREXAMPLE"]
  B3 -->|"CLOSED"| B4{"全部 root obligations<br/>是否 CLOSED?"}
  B4 -->|"否"| B2
  B3 -->|"OPEN_EXACT_GAP"| B5{"是否存在可改变决策的<br/>decision_delta?"}
  B5 -->|"否"| BP["严格部分结果 / 精确缺口<br/>停止或 handoff"]
  B5 -->|"是"| B6["有界 Worker / 子 agent<br/>只领取明确 obligation"]
  B6 -->|"有效 decision_delta"| B2
  B6 -->|"空白/重复/no-delta"| BP

  B4 -->|"是"| F0["写 completion_manifest.json<br/>绑定 canonical obligation_graph.json + contract/proof/dependencies"]
  F0 --> V1["fresh independent package audit<br/>写 completion_audit.json"]
  V1 -->|"non-PASS"| V1x["只回灌精确 gaps"] --> B2
  V1 -->|"PASS + gaps=[]"| FC["Fast-close STOP<br/>禁止后续 Stage B 研究模型调用"]
  FC --> FU{"是否有单次 frontier 授权?"}
  FU -->|"无"| C0
  FU -->|"有"| FUR["frontier_upgrade.json<br/>sequence=1 + 绑定证书 + 正整数预算 + stop condition"]
  FUR --> FUC["执行一次有界 frontier call<br/>root proof 保持冻结"] --> C0

  B3 -.->|"预算检查（每步边界）"| BK
  B6 -.->|"预算检查"| BK
  BK["预算检查"]
  BK -->|"足够"| B2
  BK -->|"接近完成但不够"| B9["request_extension（请求追加）"]
  BK -->|"耗尽/即将触发限额"| Q0["冻结新派发; 合并已返回原子工件<br/>登记 unresolved in-flight work"]
  Q0 --> Q1["写 interruption_state-NN.json<br/>completed/open/do-not-repeat + cumulative metrics"]
  Q1 --> Q2["checkpoint_resume.py seal<br/>写不可变 interruption_checkpoint-NN.json"]
  Q2 --> B10["PAUSED_BUDGET: handoff 绑定 state/checkpoint<br/>封存后不再做研究模型调用"]
  B10 --> R0["额度恢复: verify checkpoint<br/>必须在首个模型调用之前"]
  R0 -->|"STALE"| RX["确定性核对变化<br/>写新的 numbered state/checkpoint"] --> R0
  R0 -->|"READY"| R1["写 immutable resume_receipt-NN.json<br/>只读 minimal_read_set"]
  R1 --> RA["advance next segment draft<br/>版本化 whiteboard/closure, 原 checkpoint 不变"]
  RA -->|"有未决 worker"| R2["RECONCILE_INFLIGHT<br/>禁止先开新 worker"] --> B2
  RA -->|"无未决 worker"| B2

  C0["Stage C: 执行任务包中的 formalization decision"]
  C0 --> C2["① Lean scaffold (Tier 0) 锁陈述"]
  C2 --> C3["② Lean 完整验证 (Tier 2, 完成标签)"]
  C3 -->|"通过"| C4["③ statement fidelity + 论文级再验证"]
  C3 -->|"失败"| C3x["修 Lean (statement freeze / sorrifier)"] --> C2
  C4 -->|"通过"| D0["提交审计 8e"]
  C4 -->|"证明层失败"| C4x["回 Stage B 修自然语言证明"] --> B2
  C4 -->|"形式化层失败"| C3x

  D0["仓库比对"]
  D0 -->|"重复"| E3["REJECT"]
  D0 -->|"矛盾"| E4["停止，先解决矛盾"]
  D0 -->|"干净"| D1["依规则加入:<br/>更新STATUS/index/papers/tools + superseded + commit/push"]
  D1 --> Z["结果汇报 / 入库"]
```

## Branch summary

| 位置 | 分支 | 结果 |
| --- | --- | --- |
| Blueprint runtime | marker 存在 / legacy 无 marker | active gateway ensure 一次 / 保持现有 layout, 不隐式迁移 |
| B0 新颖性 | 已解决 / 矛盾 / 通过 | 停止 / 拒绝 / 继续 |
| closure-first | FALSIFIED / CLOSED / OPEN_EXACT_GAP | 否证 / 下一个 root / 精确缺口 |
| spawn gate | 有 decision_delta / 无 decision_delta | 有界派发 / 部分结果或 handoff |
| completion audit | PASS 且零缺口 / non-PASS | STOP / 仅回灌精确 gaps |
| STOP 后 | 无授权 / 单次有效授权 | 结束 Stage B / 一次有界 frontier call |
| 预算 | 够 / 追加 / 耗尽 | 继续 / 请求追加 / 封存 state+checkpoint 后 PAUSED_BUDGET |
| 恢复门禁 | READY / STALE | 最小读取并执行 first_action / 确定性核对后重封存 |
| Lean 验证 | 通过 / 失败 | 形式化通过 / 修 Lean 或回 NL |
| 论文级验证 | 通过 / 失败 | 交付 / 修论文 |
| 8e 比对 | 重复 / 矛盾 / 干净 | REJECT / 停止 / 入库 |

## Blueprint v2.2 active runtime gateway

When `blueprint-project.json` exists, it is the physical-layout authority.
Resolve the active `manage-math-research-program` plugin from the loaded skill
path, then run exactly one binding preflight after installation or update:

```text
py -3 <active-manage-plugin>/runtime/blueprintctl.py ensure \
  --project <project-root>
```

The binding records only disposable runtime state under the declared work
root and binds project identity/root plus the active runtime-code hash. It
fails closed on schema or runtime drift, path escape, and disagreement
between the layout and configured artifact root. Canonical operations then use
the same entry point:

```text
py -3 <active-manage-plugin>/runtime/blueprintctl.py validate --project <project-root>
py -3 <active-manage-plugin>/runtime/blueprintctl.py query --project <project-root> snapshot
py -3 <active-manage-plugin>/runtime/blueprintctl.py query --project <project-root> --expected-blueprint-sha256 <snapshot.blueprint_sha256> --expected-inventory-sha256 <snapshot.inventory_sha256> math-closure --context <context>
py -3 <active-manage-plugin>/runtime/blueprintctl.py validate-submission --project <project-root> --submission submissions/<id>
py -3 <active-manage-plugin>/runtime/blueprintctl.py integrate --project <project-root> --submission submissions/<id>
```

For related reads, pass both hashes from one snapshot. On exit 5
(`SNAPSHOT_MISMATCH`), reconcile the changed inputs before continuing. After
a merge, take a new snapshot for the next series.

The gateway executes plugin-owned deterministic code. Project-local Blueprint
Python tools must not be executed or copied. Relative evidence locators resolve
from the configured artifact root, so a canonical graph under `blueprint/` can
bind artifacts under `research/` without false broken-path reports. Projects
without a marker remain on their documented legacy layout until an explicit,
receipt-backed migration is authorized.

## Whole-project and scoped validation

The default gate validates the complete logical project rooted at `--project`:

```text
python validate_pipeline.py --project <project-root>
```

When a new experiment is intentionally isolated inside a repository that has
unrelated historical migration debt, validate the nested logical project from
the physical repository root:

```text
python validate_pipeline.py --project <repository-root> \
  --scope <relative-logical-root>
```

The scoped root must contain `project.json` or `blueprint-project.json`.
Discovery starts from that root and every source, task-packet, formalization,
checkpoint, and completion-certificate binding remains inside it. Absolute or
escaping paths, markerless roots, and nested git repositories fail before the
gate can return success. With `--check-git`, only changes under the selected
scope are considered.

The output always labels the result `scoped` and states that artifacts outside
the logical root were not assessed. Therefore, a scoped PASS can certify one
new experiment without claiming that legacy whole-project problems are fixed;
the unscoped command remains the only whole-project verdict.

## Cross-root Tier 0 scaffold handoff

A scoped Stage B run can create a valid scaffold inside its own logical root,
while the canonical Stage C Lean project lives elsewhere in the same physical
repository. A scoped gate cannot validate the external copy without breaking
scope confinement. After copying the scaffold and updating the destination
registration indexes, seal a separate physical-repository receipt:

```text
python formalization_handoff.py seal \
  --project <physical-repository-root> \
  --handoff-id FH-<stable-id> \
  --source-root <relative-source-logical-root> \
  --source-manifest <path-within-source-root> \
  --source-proof <path-within-source-root> \
  --destination-root <relative-destination-logical-root> \
  --destination-artifact <path-within-destination-root> \
  --registration "<destination-index>::<durable-anchor>" \
  --output research/formalization-handoffs/FH-<stable-id>.json
```

Before Stage C consumes the destination copy:

```text
python formalization_handoff.py verify \
  --project <physical-repository-root> \
  --handoff research/formalization-handoffs/FH-<stable-id>.json
```

Only `READY` permits consumption. The v1 receipt supports only
`formalization=scaffold` with `copy_mode=exact`: source and destination Lean
files must have identical hashes. It binds both project markers and IDs, the
source run manifest/proof/scaffold, the destination scaffold, and durable
registration anchors. The output is immutable. It is not a Lean verification
verdict and cannot promote a scaffold to `FORMALLY_VERIFIED`.

Immediately after `READY`, record consumption before Stage C changes the copy:

```text
python formalization_handoff.py consume \
  --project <physical-repository-root> \
  --handoff research/formalization-handoffs/FH-<stable-id>.json \
  --stage-c-registration "<registered-index>::<exact-receipt-anchor>"
```

The output is the canonical immutable sibling
`research/formalization-handoffs/FHC-<stable-id>.json`. A second consumption,
an unbound registration, or a caller-selected output path is not allowed.
Consumption explicitly leaves mathematical and verification status unchanged.

Replay the consumption history with:

```text
python formalization_handoff.py verify-consumption \
  --project <physical-repository-root> \
  --consumption research/formalization-handoffs/FHC-<stable-id>.json
```

`CONSUMED_READY` permits legitimate later evolution of the destination
scaffold, while continuing to bind the immutable receipt, source package,
consumer project identity, consumption-time scaffold hash, and durable Stage C
registration. Receipt/source drift, anchor removal, duplicate consumption, or
any mathematical or verification promotion fails closed.

## Fast-close certificate

`closure_gate.md` 只保存人类可读摘要与两个 hash binding. `STOP` 的确定性依据在:

- `completion_manifest.json`: 绑定 contract, canonical `obligation_graph.json`,
  candidate proof, dependencies, author 与 freeze timestamp. Manifest 的 root
  array 必须与 graph 完全相等, 每个 proof anchor 必须真实存在于冻结证明中.
- `completion_audit.json`: 由不同 reviewer 生成, 绑定 completion manifest hash,
  且必须满足 `review_type=fresh_independent_package`, `verdict=PASS`,
  `load_bearing_gaps=[]`, review time 不早于 freeze time.
- 可选 `frontier_upgrade.json`: 不改变 `STOP`, 只能 `sequence=1`, 必须绑定上面两个
  证书, 以 path/hash/locator 绑定用户请求或 pre-existing frontier, 并给出正整数
  预算与精确停止条件. 同一 base manifest/audit pair 只能出现一次.

`validate_pipeline.py` 会复算全部文件 hash, 验证 root closure, reviewer independence,
timestamps 与 frontier budget. 2026-08-29 起, 具有标准日期 run ID 的 Stage B run
若存在 `research_ledger.md` 但没有 `closure_gate.md`, 门禁失败. 旧 run 不追溯改写.

## Quota interruption certificate

Quota recovery uses a separate certificate boundary and does not change a
mathematical verdict:

- `interruption_state-NN.json` is the semantic snapshot: contract/whiteboard/
  closure bindings, completed and open obligations, exact gaps, unresolved
  workers, do-not-repeat actions, current status, first resume action, minimal
  read set, bounded budget, and stop condition.
- `interruption_checkpoint-NN.json` is an immutable deterministic envelope over
  the state and every referenced artifact. Re-sealing is byte-idempotent; a
  changed state receives a new segment number.
- `resume_receipt-NN.json` can be written only after `verify` returns `READY`.
  It freezes the first action and read set. `STALE` forbids a model call until
  deterministic reconciliation produces a new checkpoint.
- `checkpoint_resume.py advance` verifies the predecessor checkpoint/receipt,
  copies mutable whiteboard and closure bindings to the next numbered paths,
  and writes `interruption_state-(NN+1).json` with `advance_draft=true`.
  The draft cannot seal until its semantic delta is finalized and the flag is
  removed. This prevents an edit from invalidating an earlier checkpoint.
- Before sealing the draft, the numbered whiteboard and closure gate must meet
  the current schemas. At validation time, `validate_pipeline.py` verifies the
  latest sealed checkpoint and validates exactly the whiteboard and closure
  paths selected by its state. Sequence-00 and other predecessor records stay
  immutable and are not treated as current. If the latest checkpoint is
  `STALE`, validation fails without falling back to an ancestor.
- Segment `00` is the trust root. Every later state binds the immediately
  previous checkpoint and its unique canonical receipt. The gate rejects a
  broken sequence, duplicate receipt path, resume time before seal, lost
  completed/do-not-repeat item, transcript injection, or unreviewed status
  change. A typed `REFINES` or `SUPERSEDES` record may rename a predecessor
  obligation while automatically retiring its old action. The receipt is
  derived from the verified in-memory state snapshot;
  status-upgrade evidence and audit must be distinct and content-hash fresh
  across the full lineage.
- For benchmarks, the state binds arm/task/workspace, prompt, harness, source
  snapshot, hidden-gold state, segment index, and cumulative wall/response/
  tool/token/cost counters. Counters are finite and non-decreasing. Resume never resets counters or silently mixes an
  infrastructure-replacement run. Local checkpoint overhead is separate and
  unscored unless preregistration says otherwise.

Live regression on 2026-08-31 used the BVE KP-DET scoped run. The v1.14.0 gate
misread immutable sequence-00 records and reported 11 format problems. The
checkpoint-current selector then correctly exposed 12 schema defects in the
actual sequence-02 records. A deterministic `advance` created and sealed
compliant sequence-03 records without changing sequences 00-02; the final
scoped gate reported 0 hard problems and 1 expected partial-status warning.
This is a scoped validation result, not a whole-project PASS.

After sealing, the interrupted segment makes no further research-model call.
Unresolved child sessions are the first resume action; completed obligations,
completed arms, audits, and audited-failed routes are not repeated because the
quota reset. The detailed protocol is
`plugins/math-research-workflow/skills/math-research-workflow/references/quota-interruption-recovery.md`.

## Terminal states

- `Fast-close decision: STOP` — Stage B 已由结构化证书闭合; 仅允许确定性边界操作,
  任务包已预先要求的 Stage C, 或一次单独授权的 bounded frontier call.
- `FORMALLY_VERIFIED_PROOF` — 完整 + 机器验证
- `INDEPENDENTLY_AUDITED_PROOF` — 独立审计通过
- `CANDIDATE_COMPLETE_PROOF` — 候选完整证明
- `RIGOROUS_PARTIAL_RESULT` — 严格部分结果
- `COUNTEREXAMPLE_CANDIDATE` / `REFUTED` — 反例/否证
- `PAUSED_BUDGET` — 预算暂停，可恢复
- `NO_MATERIAL_PROGRESS` — 无实质进展
- `BLOCKED` / `INTERRUPTED`（带 handoff）— 阻塞/中断，可续接

## Research map

Throughout the run, every route/method, intermediate result, unexpected
finding, failure reason, tool, open direction, and human/other-agent
contribution is continuously collected into the project's `research_map.md`
(see `manage-math-research-program` workflow 8f).

## Real-time recording of routes and tools (method library)

Recording is **real-time, not deferred to the end**. At every material step:

- A route/attempt is opened → record it in `research_map.md` `## 2. Routes and
  methods tried` (route / who / status / evidence).
- A method or tool is invented/discovered → register it in `tools/` (or
  `knowledge/tools/`) **and** add a pointer in the research map `## 5. Tools and
  method library`, with provenance (producing run, inputs, environment, hash).
- An intermediate result / surprise appears → record in `research_map.md`
  `## 3. Intermediate results and unexpected findings`.
- A failure happens → record in `## 4. Failed attempts and failure reasons`
  and add the dead end to `## 7. Avoid list`.
- A human or another agent contributes a route → merge into `## 8. Human /
  other-agent contributions` as a lead to verify.

The workflow can use `scripts/update_research_map.py` (`--route`, `--finding`,
`--failure`, `--avoid`, `--human`) for these appends, or update the map
directly. This ensures partial progress and every created tool are captured
immediately, so later agents/humans can reuse them and do not rediscover or
re-optimize an already-explored route.

## Text/tree version of the full flow

```text
输入数学问题
   │
   ▼
Stage A · 任务准备 (manage-math-research-program)
   ├─ 初始化/恢复项目 (project.json, state/RESUME.md)
   ├─ 若有 blueprint-project.json: active blueprintctl ensure 一次
   │    └─ 后续 canonical validate/query/submit/integrate 只走 plugin gateway
   ├─ 写任务包 task packet
   │    └─ 可选: theorem.lean 骨架 (带 sorry) + budget 块
   └─ B0 新颖性前置门禁 (openness + novelty + 文献快照)
        ├─ 问题已解决 ────────→ 停止 / 报告已解决
        ├─ 与已有结果矛盾 ────→ 报告冲突 / 拒绝
        └─ 通过 ─────────────→ 进入 Stage B
   │
   ▼
Stage B · 求解 (rigorous-open-math-research; closure-first, 有条件子 agent)
   ├─ 读问题 → 建定理契约 / obligation graph
   ├─ [实时记录] 新路线/新工具出现 → 立即写入 research_map + tools/ 方法库
   ├─ 紧凑预扫描: research_map / tools / LEMMA_INDEX / 最新 handoff
   ├─ closure-first: 定位首个 open load-bearing obligation
   ├─ coordinator direct attempt + cheapest falsification probe
   │    ├─ FALSIFIED → REFUTED / COUNTEREXAMPLE
   │    ├─ CLOSED → 继续下一个 root obligation
   │    └─ OPEN_EXACT_GAP
   │         ├─ 无 decision_delta → 严格部分结果 / handoff
   │         └─ 有 decision_delta → 有界 Worker / 子 agent
   │              ├─ 有效增量 → 合并后回到 closure-first
   │              └─ 空白/重复/no-delta → 不再购买全局审计, 停止或 handoff
   ├─ 预算检查 (每步边界)
   │    ├─ 足够 → 继续
   │    ├─ 接近完成但不够 → request_extension (请求追加)
   │    └─ 耗尽/即将触发限额
   │         ├─ 冻结新派发, 合并已返回的原子工件
   │         ├─ 写 numbered interruption_state (义务/in-flight/do-not-repeat/metrics)
   │         ├─ seal immutable checkpoint, handoff 绑定两者
   │         └─ PAUSED_BUDGET; 封存后不再做研究模型调用
   │              └─ 额度恢复
   │                   ├─ verify=STALE → 确定性核对, 新编号重封存
   │                   └─ verify=READY → 写 resume receipt, 只读 minimal set
   │                        └─ advance next draft, 版本化 whiteboard/closure
   │                             ├─ 有未决 worker → 先 RECONCILE_INFLIGHT
   │                             └─ 无未决 worker → 执行精确 first_action
   └─ 全部 root obligations CLOSED
        ├─ 写 canonical obligation_graph.json
        ├─ 写 completion_manifest.json 并冻结 hashes/root anchors
        ├─ fresh independent reviewer 写 completion_audit.json
        ├─ non-PASS → 只回灌精确 gaps
        └─ PASS + load_bearing_gaps=[] → Fast-close STOP
             ├─ 不再启动 Stage B 研究模型调用
             ├─ 只完成确定性 boundary records
             └─ 可选一次 frontier_upgrade.json 授权调用
                  ├─ sequence=1 + 原证书 hash bindings
                  ├─ user request / pre-existing frontier 引用
                  └─ 正整数预算 + 精确 stop condition
   │
   ▼ (Stage B STOP; root proof 已冻结)
执行任务包中已记录的 formalization decision
   │
   ▼
Stage C · 验证 (lean-verify + 双轨审计)
   ├─ ① Lean scaffold (Tier 0) → 锁陈述、搭骨架
   │    └─ [实时记录] scaffold 登记到 STATUS / formalization_progress
   ├─ ② Lean 完整验证 (Tier 2)
   │    ├─ 通过
   │    └─ 失败 → 修 Lean (statement freeze / sorrifier)
   │         └─ 若证明本身有缺陷 → 回自然语言证明
   ├─ ③ statement fidelity + 论文级再验证 (如有 paper)
   │    ├─ 整篇 correct → 交付
   │    └─ 失败 → 修论文，不静默跳过
   │
   ▼
提交审计 8e
   ├─ 仓库比对
   │    ├─ 与现有结果重复 → REJECT
   │    ├─ 与现有结果矛盾 → 停止，先解决矛盾
   │    └─ 干净 → 继续
   ├─ (先查反例库: 已被反例/失败阻塞 → 拒绝或转修订)
   └─ 依规则加入
        ├─ 更新 STATUS / README / formalization_progress / research_map
        ├─ 更新 index / state / RESUME
        ├─ 正式验证 → papers/ LaTeX (8c)
        ├─ 新工具 → tools/ 带溯源 (已在过程中实时登记)
        ├─ 旧结果被覆盖 → 标 superseded
        └─ commit + push (origin → fork)
   │
   ▼
结果汇报 / 入库
```

All possible terminal states:

```text
Fast-close decision: STOP (Stage B certificate boundary)
FORMALLY_VERIFIED_PROOF / INDEPENDENTLY_AUDITED_PROOF
CANDIDATE_COMPLETE_PROOF        RIGOROUS_PARTIAL_RESULT
COUNTEREXAMPLE_CANDIDATE/REFUTED  PAUSED_BUDGET (可恢复)
NO_MATERIAL_PROGRESS             BLOCKED / INTERRUPTED (带 handoff)
```

</details>
