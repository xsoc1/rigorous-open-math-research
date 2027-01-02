# 从一份证明交付独立成果

在 [命题记录](result-record.md#verification-note) 旁写 `verification.md`，登记核验状态、范围和 Lean 编译情况。没有源码也可提交。用 `mathdesk result P --bind ID` 绑定新版本，再选择提交或分享。只交实际列出的 `.lean` 源码。以下命令也可用 `MathDesk.exe --cli` 或可信安装的 `python -I -B -X utf8 cli/mathdesk.py`。

成果包的 `commit` 是打包时工作树的基线，可能不含未提交的稿件。以包中实际原件和登记版本为准；`pack` 的 `versions` 与接收预览的 `source.versions` 可逐项对照。

## 先看实际缺口

```sh
mathdesk flow plan --project P --base origin/main
mathdesk result P --evidence T
mathdesk flow impact --project P --base origin/main
```

- `P` 是研究目录. `origin/main` 应换成已获取的目标主线或提交. 不给 `--base` 时按本机全部登记列出, 不推断哪些成果已合入.
- `candidate` 表示可进入分支预检，`portable` 表示可本地分享。`claims` 列出本批登记，`required` 列出主线已有的同版前提。`verification` 是随稿说明，不产生独审结论。`delivery` 将登记齐全的新稿列作 `recorded`。
- `state: survey` 表示登记已齐，组装分支前还有章节需处理。`survey` 中列出章节和原因。`review` 要复看内容或补齐同批引用，`conflict` 要先处理双改或冻结原件。`add/edit/sync` 分别指新增、修订、同步依据；`deferred` 表示新节另行交付。可以单独导出成果包。若有 `includedIn`，按里面的入口选整批即可，单篇的 `survey` 只说明拆开提交时还差什么。若出现 `upstream: true`，指出的是主线已有而本机尚缺的相关章节；先合入该节，读过再同步。
- 若共用一节综述的新稿须同时提交，查看 `joint`。每组 `roots` 是需要一起选择的入口，`claims` 还包括随稿带入的前提。`ready` 计入这些组合；逐篇分享仍看 `groups`。组合有冲突时看 `jointIssues`，其它批次不受牵连。未处理的章节冲突不会因组合而消失。
- 如需查询旧记录，用 `flow coverage` 读取已登记的声明、报告和定位；它不扫描正文寻找额外断言。`returnNote.findings` 保留逐条意见。先核对受影响的文件与版本。
- `impact` 比较前后两个版本中的直接前提、来源、假设和受影响的下游. `display` 仅涉及显示, `compare` 提示对照改稿与旧版, `recheck` 需重核受影响目标, `hold` 暂停复用, `inspect` 需核对变更范围. 变更提示不是数学裁决.

例如，推论 `Left` 和 `Right` 共同引用 `Lemma`。给这两步传入同样的两个入口，先看 `selection`，再预检独立分支：

~~~sh
mathdesk flow plan --project P --base origin/main --claim Left --claim Right
mathdesk flow stage --project P --base origin/main --claim Left --claim Right --branch codex/two-bounds
~~~

### 先看引用，再决定如何合稿

`references` 列出未能带入的引用。`sync` 先核对本地和主线的差异，`joint` 可按 `include` 与另一篇一同交付，`context` 需要同版路线目标、条件或实例。`path` 和 `line` 指向使用处。一条阅读链接不会自动变成证明前提。`ready` 统计候选方案，不是独立论文数；正式预检仍会检查隔离候选。

`appendix` 列出随稿带入的文献、专题与记号。单篇包、合稿均按作者指定的范围和原件引用解析，记号可有多个 `owners`。`known` 是已有归属，`optional` 表示可以不新增，`required` 是原稿直接引用。可在面板勾选，或按 `options` 向 `flow --input -` 提交选择。`stage`、`publish`、`pack` 和 `share` 均识别 `owners`。确认时复用原预览的请求和确认值。

~~~json
{"schema":"mathdesk/flow-v1","operation":"stage","base":"origin/main","branch":"codex/pair","claims":["Left","Right"],"owners":{"sym-radius":["Right"]}}
~~~

**问题正文也要一致。** 对路线引用的问题，`pageStatus: pinned` 表示已记录题面版本；`registration` 表示只有登记陈述可向原作者追溯。独立题面按登记原件核对；共享 Markdown 中的 `L3-L12` 指明行区间，`L3` 指向标题时包含该节及其子节。旧包接收后保持本地题面基准。原文冲突见 `routeDifference`，同名附录冲突见 `appendixDifference`；先解决差异再重新预览。

## 从封装到接收

普通稿件可直接使用以下 `pack`、`receive`。只有要接入旧式独审包时，才需要先用 `register`。接收时核对来源、原件和前提。作者登记保持为作者登记。文献、记号、专题在模块与共享索引间迁移不必重签证明。缺少的附录列入 `supplements`；`linkOnly` 表示本机已有定义，仅补到 `owners` 列出的命题。确认后可再次转交，原证明和前提版本保持不变。同键异义、同一文献的依赖范围改变须先对照。

```sh
mathdesk flow register --project P --claim T --from sealed/registration.json --as TChecked
mathdesk flow register --project P --claim T --from sealed/registration.json --as TChecked --confirm TOKEN
mathdesk flow pack --project P --claim TChecked --output ../T.mathdesk.zip
mathdesk flow receive --project Q --from ../T.mathdesk.zip
mathdesk flow receive --project Q --from ../T.mathdesk.zip --confirm TOKEN
```

每次把 `TOKEN` 换成本次预览返回的 `token`. 确认材料来源、完整陈述、修改处、外引公理和文件范围. 只在授权后执行第二步. 核验资料和命题另存新版本, 旧稿不会被改写. 若核对的是另一版正文, 展开 `records[].edits` 查看首个不同的行. 文件冲突先核对本地变更, 不覆盖.

<a id="joint-section"></a>
**需要合稿时**，双方使用 0.9.15 或更新版本。发送方确认该稿已有单独撰写、已同步且指向本稿的综述节，接收方在预览和确认时选同一范围：

~~~sh
mathdesk flow pack --project P --claim T --with-survey --output ../T.zip
mathdesk flow receive --project Q --from ../T.zip --with-survey
mathdesk flow receive --project Q --from ../T.zip --with-survey --confirm TOKEN
~~~

`flow share` 也支持该选项。只复用成果时省略它。可先接收证明，再用同一个包补收综述。对方不接收全仓综述或作者的同步记录，只在本机按实际原件重算。遇到不同版本时请先核对，不覆盖原稿。

`Q` 是接收方的同一项目. 两人在同一 GitHub 仓库的不同分支工作时, 不必先合入私有草稿. 若原稿未在接收方登记, 程序用审定版所附的正文、定位、署名、源码和目标清单校验原稿版本, 相符才保留为同版历史. 本地已有不同原稿、正文经另行修订、问题版本不同或缺少真正的证明前提时, 请先核对差异. 不要删除原稿来跳过检查. `mathdesk/result-bundle-v1` 含登记、正式原件、实际前提和两类报告. 不发送会话、工作区配置、凭据和编译缓存. 受信协调者保留原始派发及完成回执. 版本摘要只能核对文件内容, 不能证明发送人身份. 不确定来源时保持预览, 要求核对原始见证. 单份审稿报告或普通 ZIP 不会授予正式等级.

接收预览中，`questions` 来自新增稿已有的所属问题和反例关系，`sections` 指出要复看的章节。`missingReferences` 提示包内和接收目录都没有的链接目标。若其中有证明前提，请作者用 `needs` 补录；不要自动收集链接所指材料。反例的目标已绑定前提时，两端还要核对这些前提的版本。旧包未记录目标的前提版本时，应从原项目用新版重新打包，不必改写原稿或重做独审。

发包、接收、跨项目复用和合入前会比较 `route` 引用的目标、条件和实例。新版成果包只附所引条目的陈述和版本，不自动带入其证明。若同编号的文字不同，先看 `routeDifference` 里的本地和来件陈述。若提示旧包缺少路线版本，在原工作区核对后重新打包。缺少对应问题时先同步同版原文；同编号异文不合并。原有作者复核和证明前提保持各自的版本。

## 在另一篇文章或项目中复用

```sh
mathdesk flow assets --project P --query "计零"
mathdesk flow assets --project P --claim TChecked
mathdesk flow part --project P --claim TChecked --root Auxiliary --title "求导不增加链长上界"
mathdesk flow borrow --project Q --from P --claim TChecked
mathdesk flow pins --project Q --from P
mathdesk flow sources --project Q --claim TChecked --output ../proof-inputs
mathdesk flow trace --project Q --from evidence/run-manifest.json
```

- 资产页按明确的修订关系折叠版本. 每一版保留自己的原件和等级. 同名、文字相似或所属问题相同, 都不能替代前提核对. `reading` 仅供查阅, `conditional` 含外引公理, `verified` 仍须检查假设是否适用. 方法与失败经验仍可用 [原有工具库](reuse-protocol.md) 查找.
- `part` 只接受 `coverage.offers` 中已有完整陈述、证明位置和独审依据的声明. 题名不改动原陈述. 若编号已占用加 `--as`, 按需重复 `--need` 列出该分项在封装中逐条核对过的直接前提; 同篇的其他引理不会自动成为前提. 仅辅助结论使用的旧定理随整篇交付, 主结论的直接前提仍只列它实际调用的项. 确认后仅为原依据增加引用入口.
- 新封装逐条保留 `premises`, 包括核对后的空集. `premisesChecked` 为真且在 `offers` 中时才可单列. 如果 `needs` 为 `["P","Q"]`, 在预览和确认时都附加 `--need P --need Q`. 缺项、多项、版本不一致均不能登记. 旧稿继续按原范围使用; 没有逐项依据时按原材料重新准备核验及独审, 不修改历史回执.
- 已审过的引理未必能用当前检出复现. `result P --evidence ID` 的 `localSources` 按已有的逐项记录核对项目源码. `problems` 给出缺失或改版的文件; 能从同版源码头读到导入路径时, 在复核附录展开“查看源码导入链”. 这条路径帮助找回原件, 不代表证明项直接使用了某条定理. 如果缺的只是同篇其他声明的源码, 可单独导出来源完整、可独立核对的一条引理. 整篇交付、多项导出及错版仍须先恢复原件. 旧稿没有该字段时, 沿用原版本的证据范围.
- `borrow` 和 `part` 都先预览, 加 `--confirm TOKEN` 才写入. 跨项目引入保留原标识和版本, 不会把两个项目的同名问题当成同一个对象. 同一工作区有来源项目时, 使用现有本机检出查已知撤回与异议. 离线副本只能反映所见版本; 用 `pins` 对照更新后的确切来源, 按 `downstream` 查影响. 不自动升级或替换已引用的命题.
- 即使本篇未附 Lean，`assets --claim ID` 的 `premiseSources` 也可显示前提中登记的源码数。`sources` 从所选声明出发, 在项目外的新目录准备同版 Lean 源码及所需导入. 有确切绑定时使用对应原件; 同名源码不同版、缺件或来源不明时先解决差异. 整篇原文和其他声明仍留在 `pack` 与 `stage` 的交付范围. `toolchains` 按原稿列出已记录的 Lean 版本. 多个版本并存时 `toolchain` 为空, 仍可导出纯源码; 结合外部模块和 `imports` 在目标版本复编. 不复制旧的编译产物. 旧稿若依赖未单列的本地定义, 只取原核验所在 Git 版本中, 属于该稿核验目录或同版复现清单明确列出的源码. 只读旧版清单的模块名, 不运行项目脚本. 所有同名副本须与其一致, `legacyImports` 列出须另行复查的模块. 普通工作稿不能补缺. 接口不相容时先证明适配步骤. 新证明和整篇覆盖仍须另验.
- 作者核验检测到已有原件时返回 `premise_hint`. `trace` 也可单独分析成功的真实核验清单, 从主声明追到第一个已登记的证明调用. `offers` 指出可独立登记的分项. 没有完全匹配的调用保留待核, 不因导入模块就自动改写 `needs`. 实际使用和完整性由封装器及独审者复核.

`assets --claim ID` 和 `sources` 中的 `sourceDetails` 给每个已登记源文件一条最短引用路径。`self`、`direct`、`indirect` 分别表示本篇、直接和间接前提。`paper` 是同稿其他声明的前提，`part` 经由整稿与分项关系带入。仅因模块导入而带入的文件另列在 `supportFiles`。这些路径反映登记关系，不代替 Lean 对实际调用的核查。

## 只送出本次完成的成果

```sh
mathdesk flow stage --project P --base origin/main --branch codex/bound --claim TChecked
mathdesk flow stage --project P --base origin/main --branch codex/bound --claim TChecked --output ../bound --confirm TOKEN
```

<a id="confirmed-plan"></a>
预览和确认使用同一台机器的可信工作区时，`stage` 和 `publish` 可复用已准备的派生文本。已关联的项目自动识别工作区，命令行也可在两次调用中指定同一个 `--workspace W`。每个项目只留最近一份计划，不复制附件、Git 检出和编译缓存。没有工作区或计划不可用时，在隔离目录重新组装。确认前照常检查输入；基线、原件、参与的章节、账号或选项变化时，重新预览。

预演从固定基线隔离检出. 读取原件、导入模块、复核附录与已核对的相关综述节, 生成复现入口及研究地图增量. 核对 `checks`、`diff`、`selection` 和 PR 正文. 预演不运行候选代码, 不重新编译数学证明.

对已有 `lakefile.toml` 和相同 Lean 版本的简单根工程, `reading.lake` 列出随本批增加的库和根目录的 `lake build` 命令. 只在候选分支追加与核验源码对应的独立模块, 不改默认目标、原依赖或工作分支配置. 自定义布局、嵌套模块、重名、前提未接入或工具链不同, 会给出人工核对原因. 使用 Python 3.10 的精简 CLI 时, 此项可选用 tomli; Windows 应用自带解析器. 在可信环境实际复现后再据此判断构建是否通过.

出现人写的链接或综述冲突时回到研究分支修订. 本地输出只准备独立目录和已暂存的差异, 可以用普通 Git 工具继续. 不在本命令提交或推送.

如需 GitHub, 用本机已获授权的 `gh` 和项目的 `origin`:

```sh
mathdesk flow publish --project P --base origin/main --repository OWNER/REPO --branch codex/bound --claim TChecked
mathdesk flow share --project P --repository OWNER/REPO --branch codex/bound-package --claim TChecked
mathdesk flow receive --project Q --link URL
```

三行分别是建草稿 PR、回传附件、接收固定提交链接的预览. 前两行会联机核对账号和仓库, 同意后再对所选命令追加 `--confirm TOKEN`. 审定稿若与未发布原稿的数学陈述、前提、作者及证明定位和字节均一致, 保留原登记版本号而不上传重复稿. 另引不同正文时, 须先确认所引的固定历史版本可以访问. 发布使用已经检查的主线, 不接管其他分支或自动合并. 附件分支与 PR 分支分开, 仓库的所有读者都能看到上传的内容. 操作中断先回读原分支; 相同提交树和父版本可以接续. 密钥、审阅裁决和第三方身份不能放进参数.

## 接入任意宿主

`mathdesk flow capabilities` 列出支持的操作及字段. 同一个请求可由命令行参数构造, 也可用 UTF-8 JSON 文件或标准输入传入:

```json
{"schema":"mathdesk/flow-v1","operation":"plan","base":"origin/main","claims":["TChecked"]}
```

```sh
mathdesk flow --project P --input request.json
mathdesk flow --project P --input -
```

`claims`、`needs` 是字符串数组, 分别对应重复的 `--claim`、`--need`. 项目目录、来源路径、输出位置和确认码只能由宿主在请求体之外提供. 返回同一 `schema` 和 `operation`. 先查 `status`: `blocked` 以非零退出并给出错误或待补项, `ok` 是查询成功, `preview` 还未执行, `unchanged` 是已有同版原件. 写入完成分别返回 `applied`、`saved`、`staged`、`shared` 或 `published`. 收到新版本、账号或范围变化时重新预览. 不能凭一次成功查询推断审阅通过或已经合入.
