# MathDesk 0.8.4 · Windows 数学研究台

**[下载 MathDesk 0.8.4 · Windows x64](https://github.com/xsoc1/rigorous-open-math-research/releases/download/mathdesk-v0.8.4/MathDesk.exe)** · [0.8.4 版本说明](https://github.com/xsoc1/rigorous-open-math-research/releases/tag/mathdesk-v0.8.4) · 仅供个人研究学习使用.

在 0.8.4 中点左上角 **检查更新**, 仅向官方 GitHub 仓库查询 MathDesk 的 Windows 正式版. 有新版本时可查看发布说明或下载 EXE.

直接运行这一个文件. 可离线阅读内置示例, 也可打开已有项目. 升级时, 先右键托盘图标选 **退出 MathDesk**, 再替换原来的 EXE. 已有工作区沿用原位置, 不必重新登记项目.

[开始阅读](#开始阅读) · [交给外部助手](#单文件版的命令行) · [GitHub 协作](#github) · [工作区与恢复](#工作区与恢复) · [源码构建](#命令行与源码)

- **研究地图**. 沿用[数学笔记](https://xsoc1.github.io/math-notes/#graph)的 Canvas 绘制、配色、分支布局与标签避让. 滚轮缩放, 拖动画布, 悬停预览. 点圆点追踪前提或下游, 点标题读证明. 实线箭头从前提指向使用者; 虚线只表示上下文.
- **分开写, 一起读**. 每个成果有自己的证明和复核原件, 每节综述可独立修订. 工作台合成一张研究地图和一篇综述. 老项目无需迁移. [写作约定](../plugins/math-research-workflow/skills/math-research-workflow/references/research-standards.md)随插件提供给外部助手.
- **大项目阅读**. 先读命题、证明依据与综述, 另行载入完整目录和延伸阅读. 批量审稿直接找每篇相应的原件, 不等全库扫描. 目录未就绪或路径读取失败会提示, 不以部分目录冒充全部材料.
- **继续审阅**. 在“审阅与讨论 → 审阅记录”选中一份报告, 刷新时同时核对列表和本版原件. 先读意见、理由和下一步, 展开后才显示 JSON. “交付核对”汇总本项及全部登记前提, 至多展开九项. 缺件先看受影响的命题和材料类型, 再展开原件路径. 助手用 `MathDesk.exe --cli brief --project P --claim T3` 换查指定命题, 不必扫描整库.
- **外部助手**. 点左侧“插件 → 复制项目接入说明”, 交给可访问本机文件的助手. 工作流、资产管理、开放问题研究和 Lean 复核插件都在包内. 不安装全局插件, 不自动启用模型或改写用户配置.

## 开始阅读

没有登记项目时显示“环图的谱隙”. 点 **阅读证明** 看原文和公式, 将鼠标停在“离散 Fourier 模态”上查看引理陈述, 点题名直接读证明, 按 Esc 返回. 进入 **交付核对**, 点标题旁的下拉箭头切换到“缩放后的谱隙极限”, 沿表格读它所用的谱隙公式与特征基. 示例是解析阅读稿, 没有 Lean 或独审回执.

**关闭与退出**: 点右上角 × 或按 Alt+F4, 窗口收进 Windows 系统托盘, 保留当前项目和阅读位置. 单击托盘图标或再次打开快捷方式即可恢复. 图标可能在任务栏的隐藏图标菜单里. 要完全关闭, 点击左上角项目名再点 **完全退出**, 或右键托盘图标选 **退出 MathDesk**. 托盘不可用时, 关闭窗口会直接退出.

## 单文件版的命令行

在放置 `MathDesk.exe` 的目录打开 PowerShell. 将示例中的项目路径换成实际目录. 管道让 PowerShell 等待命令完成并显示结果:

```powershell
.\MathDesk.exe --cli hint survey | Out-Host
.\MathDesk.exe --cli brief --project "D:\Research\Cycle" | Out-Host
.\MathDesk.exe --cli intake --project "D:\Research\Cycle" --query "谱隙" --refresh | Out-Host
.\MathDesk.exe --plugin-root | Out-Host
```

`--plugin-root` 返回随包市场根目录, 含 `plugins`、`.agents/plugins/marketplace.json`、`runtime/python.exe` 及 `mathdesk.cmd`. 使用命令脚本可直接获取退出码. 数学日报 [math-frontier-digest](https://github.com/xsoc1/math-frontier-digest) 仅供外部助手查找线索, 不在工作台展示报道或收件箱. `brief` 检索近三日, `intake` 可查全部, 默认只读本机副本. 加 `--refresh` 才按需更新公开资料 (无有效缓存或超过一天), 只请求固定的 stories.js, 不发送项目和查询词. 仅解析数据, 失败保留本机副本并返回提示. 指定 `--feed` 或 `MATH_RESEARCH_FEED` 时以该本地资料源为准. 仅 `--save` 写入候选; 核实原文并登记后, 文献和适用条件才进入研究综述与复核附录.

首次启动将版本文件释放到 `%LOCALAPPDATA%\MathDesk\bin`, 更新后的公开资料在同级 `public` 目录. 本地项目和独立工作区不会随 EXE 复制. 使用 Windows 10/11 x64 的 WebView2 和 .NET Framework 4.8. 自带隔离 Python、PyYAML 和备用 MinGit; 优先用现有 Git. GitHub 操作另需用户授权的 gh, 编译证明另需相应版本 Lean/Lake. 运行程序不需要安装 Node 或 Rust.

第三方组件保留原许可, 见随包 third-party.txt、runtime/LICENSE.txt 及 git/LICENSE.txt. [MinGit 上游和源码](https://github.com/git-for-windows/git/releases/tag/v2.56.1.windows.2)与[构建脚本](https://github.com/git-for-windows/build-extra). 研究地图移植自 [math-notes 的绘图实现](https://github.com/xsoc1/math-notes/blob/46e9960/.github/pages/graph.js), 只使用当前项目的命题与实际登记的关系.

## GitHub

先看 **协作动态**. “需要你决定”列出开放提案、需要退修或等候合入决定的研究贡献. 其余按等待审阅、正在研究、最近合入分列. 点题名回到原文. 这些记录取自 GitHub 与本地交接和审阅, 不用再填日报. 未连接 GitHub 时仍可查看本地进度.

- **研究问题**. 小疑点直接提议题. 需要共同选路时发“研究提案”, 讨论目标、待证命题、现有依据与重访条件. 决定和理由写在原讨论里, 再关闭提案.
- **研究贡献**. 在已推送的工作分支发起草稿 PR. 从“审阅任务”对照数学差异, 查看假设、结论、直接前提、证明和受影响的下游. 量词提示是文本比较, 蕴含关系仍要人判断.
- **交付检查**. 在打开的 PR 查看当前提交与目标版本的检查结果, 按位置回到缺件或需修改的段落. [启用方式](../plugins/math-research-workflow/skills/math-research-workflow/references/topic-pr.md#交付检查与增量审阅)由仓库维护者选择. 自动核对提交的 Lean 依据与独审记录, 不运行项目内的证明程序.
- **审阅与讨论**. 查看本机委托和回传, 核实原件与复核范围, 或继续 PR 讨论. **版本历史**保存本机提交. **本地与 GitHub**核对线上差异和材料去向.

在“协作动态”核对 GitHub 仓库、账号和默认分支, 再确认连接. 安装官方 GitHub CLI 后先用 `gh auth login` 登录, 可用 `gh auth status` 核对身份. Git 远端只作建议. 默认不连接, 连接只保存在独立工作区; 账号、仓库身份、可见性或权限变化后重新确认. 不受信的远端材料只作文本阅读.

- **跟进**. 当前页可见时约 30 秒刷新一次, 切页或隐藏后不发起新轮询. 等待网络恢复时本页保留已读快照, 限流暂停至手动重试. 议题和 PR 各取最近 25 条, 可展开至各 100 条. 讨论显示最近 25 条评论和 15 次审阅, 原件对照列前 60 个文件, 只按需取文本. 失败或无权限不表示没有内容.
- **讨论**. 可以插入当前命题发议题、认领给自己、评论、关闭或重开. 每次写入先看账号、可见性、目标和正文, 确认后提交并读回. 结果不明先在 GitHub 核对, 不自动重发.
- **贡献**. 先用 Git 把明确授权的本地提交推至候选分支. 在“发起草稿 PR”中填写该分支, 或直接同名 Fork 的 `owner:branch`. 接收分支为已确认的默认分支. 同一来源分支已有 PR 时面板会提示编号, 继续推原分支即可. 草稿就绪后点击“标记为可审阅”. 如果目标分支在预览后更新, 先核对新基线再确认. 工作台不代替作者推送本地提交.
- **更新 PR 分支**. 同仓库的候选分支落后时, 点“更新 PR 分支”, 核对两端后确认. GitHub 将目标分支合入候选, 主线保持原状. 等候新提交和检查结果, 再对照变更与审阅意见.
- **人工合入**. 有写权限的维护者在“研究贡献”打开非草稿 PR, 点“合并 PR”. 核对账号、仓库、候选、目标、检查和方式, 确认后才提交给 GitHub. 可按仓库设置保留原提交或压缩合并. 发现冲突、待解决的退修、必需检查未通过或版本变化时先处理再确认. GitHub 只为候选提交提供原子匹配; 若回读发现合入时的目标已变, 立即核对实际合入范围. 不代替审阅人批准, 不自动删除分支或改动本地目录.
- **复审**. 打开 PR → 委托审阅 → 读取命题与变动. 确认命题、要求和是否跟随新稿, 再生成任务. 远端只读文本有大小限制, 未登记命题的 PR 仍可讨论和对照. [外部宿主接入](../plugins/math-research-workflow/skills/math-research-workflow/references/agent-review.md#work). 报告是建议. 在对应提交的干净项目中核对本地原件和独立会话, 再决定 GitHub 审阅. 断开连接会停止后续委托, 原始证据保留在本机工作区.


<a id="工作区对照"></a>

## 本地与 GitHub

在本地完成并检查一项变动. “复制 PR 交接”只把版本范围与目标交给外部助手, 不推送. 获授权后用工作分支发起或更新草稿 PR, 不直推默认分支. “关联议题”只引用, 不关闭问题. 新项目按[独立成果和综述节](../plugins/math-research-workflow/skills/math-research-workflow/references/topic-pr.md)协作. 在 CLI 用 `pr --lang zh` 取模板, `modules --project P` 检查索引. 无标记的旧项目仍读原清单.

在 0.8.4 中, “检查上游”核对已连接仓库的默认分支. 仅当本地位于同名默认分支、origin 对应所连仓库、工作区干净且可以快进时, 才提供“确认更新本地”. 分支已分叉、存在冲突或有本地改动时, 请交由协作者单独整合.

打开本地项目, 在“协作动态”确认 GitHub 仓库后, 两者同时保存在工作区. “本地与 GitHub → 文件差异”按需比较本地提交、默认分支与未提交文件, 可按路径筛选并逐行查看. 本地与远端指针相同不表示没有未提交文件. 没有 Git 基线时只列远端目录, 按需查看同名文件. GitHub 目录不完整时停止, 隐藏文件、二进制和大文件不显示正文.

打开“本地与 GitHub → 材料去向”, 可按目录、题名和路径查找. 先看本机综述, 再按实际读取的 GitHub 版本核对. 仅在进入本页或点“重新对照”时做这次比较, 不改 .gitignore、综述、暂存区或远端.

- **GitHub** 列出已核实的默认分支版本, 私有仓库会标明. 文件名打开可读的本地原件, 右侧外链指向该次提交. 只看差异可进入逐行对照. “命中忽略规则”找出已跟踪却符合当前排除规则的路径; 加入 .gitignore 不会撤回已提交的文件.
- **仅本地保留** 列出 Git 忽略且该远端版本未收录的路径, 包括原始回执与缓存; 嵌套仓库按目录计. 未忽略的新文件为“待归类”. 已跟踪但默认分支没有的另列. 未关联或无法访问 GitHub 时只给出本机状态.
- **研究综述** 以 Desk 正文、命题、记号和实引文献为准, 分别对照本机 docs/survey-github.md 和线上阅读版. “正文与附录一致”允许导航及附录次序不同. 有节待核对时先读原文. 通过随附工作流的 research 保存变更; 仅修复导出时用 mathdesk.cmd research --project P --github. 该命令只生成本机阅读版, 不提交或上传.

从已合并的 PR 点“查看合入的结果”, 分别看当时的变动与今天的主线. 多提交压缩或变基的起点不明确时, 由 Agent 确认范围. 从“命题复用”选命题, 点“本地原文”读证明、前提和复核附录. 返回后点“核对复用范围”, 展开所用前提, 或点“复制复用依据”交给协作者. 本地与远端尚未对齐时先核对差异. “复制整合要求”只复制定位和核对要求, 不启动模型也不授权写入. [外部 Agent 如何整合](../plugins/math-research-workflow/skills/math-research-workflow/references/agent-review.md#integration).

<a id="协作审阅"></a>

## 委托审阅

选择命题和用途, 展开原件名单, 导出 ZIP 或复制任务给任意 Agent 的新会话. 在“核对报告”选 JSON, 历史记录按项目保存在本机工作区. 身份未核实只保留建议, 不改复核等级. 关联 PR 需要在相应提交上操作. 只有主动读取或提交时才连接 GitHub, 提交需已登录的 GitHub CLI 和逐次确认. [接口与限制](../plugins/math-research-workflow/skills/math-research-workflow/references/agent-review.md).

## 研究综述

从项目切换器选内置示例, 打开“研究综述”. 悬停紫色命题看完整陈述, 点击读原证;
绿色下划线链接可预览并定位记号和文献. “打印 / PDF”用系统打印窗口另存含附录的 PDF.
顶部可回看本地留稿. 可见页每 15 秒刷新, 或手动刷新. 不启动模型, 不代写数学正文.

编辑 docs/living-survey.md, 用 mathdesk.cmd research 更新主线、前沿、专题及来源.
见[完整格式](../plugins/math-research-workflow/skills/math-research-workflow/references/living-research.md).
原件变化时阅读页标明受影响小节.
旧项目无需迁移即可照常阅读, 没有正文时只提供调研入口, 不根据文件名推断综述.

“研究地图”在有标记时显示主线、前沿和全部. “交付核对”按直接引用次数列出待整项核验的结果,
区分受阻分支、受争议引文影响的结果与独立验收. 研究中可用 lean --suspend / --resume
保留原目标, 单文件版可从 `MathDesk.exe --cli lean --help` 查看核验参数, 实际编译使用项目的 Lean/Lake 工具链. intake 从指定本地资料中找线索, 不常驻抓取.

## 工作区与恢复

点击左上角的项目名, 在列表底部查看当前工作区路径. 用 **打开文件夹** 登记原仓, 再次启动会回到上次打开的研究项目. 登记没有最近 24 项的淘汰限制. 目录暂时离线时, 可切换其他项目, 不会删除登记.

- `%USERPROFILE%\.mathdesk\location.txt` 只存工作区的绝对路径, 与程序目录和 WebView 缓存分开. 无位置文件时使用 `%USERPROFILE%\.mathdesk\data`; 首次创建会读取旧版当前可见的 `%LOCALAPPDATA%\org.xsoc1.mathdesk\projects.json` 和 `observations.json`. 首次从常用桌面快捷方式启动, 核实旧清单和命题预览开关, 不要用隔离测试环境代替.
- 工作区的 `workspace.json` 保存登记路径、上次研究项目和命题预览开关. `observations.json` 是可选别名和观察记录. `library.sqlite3` 仅为按需重建的检索缓存. 证明、核验原件、交接和批注仍在各自项目内, 备份研究资料时请另存各项目.
- **迁移或重装**: 完全退出后复制整个工作区, 在位置文件中填入新目录的绝对路径 (单行 UTF-8, 不加引号), 再启动并核对列表. 只更新程序时不需要复制工作区. 工作区应放在可信且自己可写的位置.
- **恢复**: 软件自动备份清单和已读入的观察记录至 `backups`, 上一版在 `backups\previous`. 若工作区打不开, 先检查磁盘和位置文件. 确认清单损坏后, 退出软件, 保留损坏文件, 从备份中选取完整的同名文件复制回工作区根目录. 已指定的工作区不可用时, 软件会报错, 不另建空清单.

## 把自己的问题带进来

- **打开文件夹**: 选择已有项目根目录. 保留原布局, 不自动初始化、改稿或提交. 也可将项目目录的绝对路径作为第一个启动参数. 例如 `.\MathDesk.exe "D:\Research\Cycle"`.
- **研究记录**: 点击总览右上角的入口, 查看带时间的本机观察记录、打开接续页或记录交接. 它不探测进程, 不作为交接、证明或验收. 原文入口指向本仓, 文件时间戳变化后提示“已更新”. 右上角刷新会重读观察记录. 工作区中的 `observations.json` 是以已打开项目绝对路径为键的 UTF-8 对象, 每条含 `alias, at, status, summary` 四个字符串和 `links` 数组. 每个入口含 `label, path, stamp` (标签、项目相对路径、文件修改时间的纳秒整数字符串). 此文件不能授权打开其他目录.
- **新建项目**: 选择空目录, 输入标题和带条件的原题. 默认建立本地 main 分支和相互链接的研究页. 研究从文献未核对开始, 不创建远端. 不准备使用软件时也可单独复制 `template`.
- **用外部 Agent 接手**: 在同一目录打开 Codex 或其他编辑器. 可以说:“读 AGENTS.md 和当前接续页, 先核对原问题和已有结果, 把交付物放回项目.” 不自动加载指令的工具需要明确指出文件. 面板不控制进程. 可见窗口约每 15 秒重读当前项目, 或按右上角刷新. 检索与 Git 视图由人另行触发.
- **按命题阅读**: 顶部“命题预览”默认开启, 可随时关闭, 选择保存在本机. 在命题目录、关系图、交付表或问题表中悬停题名, 或用 Tab 聚焦, 查看数学陈述、公式和适用条件. 浮窗内可滚动, 点题名读证明, 按 Esc 回到原处. 目录右侧箭头切换总览, 图上的圆点定位关系. 未登记可用证明时打开已有原文或条目. 在目录或图上仍可输入编号定位. 阅读版将能完整对应的编号组展开为题名, 保留原文链接; 无法完整对应时保留原标识. “源码”可对照原件. 研究提示留在命令行和项目指令文件里, 不进入阅读目录和资产检索.
- **项目材料**: 左侧按题名、文件或路径查找. 选 **有关联** 只看命题用到的材料, **未关联** 包括尚未登记的手稿和历史资料. 用途优先取命题登记中的证明、文献、复核、实验数据和笔记角色; 未登记时按文件夹和格式归类. 一稿多用可在各用途下找到, 总数只计一份. 稿件顶部的 **关联命题** 可直接查看对应陈述和证明. **研究总览 → 命题目录** 可另按研究结论、引理、方法、反例等筛选.
- **批量审稿**: 选“已重写”直接读新稿, 选“需补正”查看缺口. 可按题名、专题和 Lean 范围查找. 没有指定批次时按登记命题查看文字复审和 Lean, 不从文件夹猜测谁在审稿. [批次格式和统计口径](#批量审稿).
- **延伸阅读**: 在总览、证明页或研究地图展开类别, 看这份材料与所选命题有什么关系, 点击题名进入原件. “有关联”包括直接登记和延伸阅读. 只有直接登记进入交付版本和研究稿, 相关文献、旧实验等不参与证明核验.
- **原文和批注**: Markdown 数学公式用 KaTeX 显示; TeX 可对照源码. 证明页同时显示陈述、关联与核验范围. Lean 源、回执、运行日志和提示词留在项目中, 不进阅读目录和检索. 外部链接复制网址, 不自动访问. 批注另存到 `notes/annotations/`, 保留原件路径与修改时间. 原件改变时重新核对后再写.
- **研究地图**: 在图内搜编号或标题, 用方向键与回车定位. 悬停看陈述和关联, 点击圆点看原件和核对项, 点文字读证明. 用 **前提** 逆查依据, **下游** 看谁用到它, **双向** 看周围的关系. 用深度旁的 + 展开下一层, 悬停远处条目看路径. 箭头始终从前提指向使用者.
- **全图**: 颜色表示条目类型, 不表示验证等级. 独立点只是未连线, **仅看有连线** 可暂时隐藏它们. 滚轮缩放, 拖动空白处平移, 右下角复位. 按 Esc 依次收起搜索、详情和全屏.
- **登记条目**: 在研究地图中写出短题名和完整陈述, 软件分配内部编号. 选取直接前提及上下文关系, 标明原件用途, 保存研究稿. 这里的“登记”不代表数学验收. 临时进展用 **记录交接**, 可绑定原件, 不用为每一步建立条目.
- **资产检索**: 输入时速查当前项目的命题、题名和路径. 按回车或点“检索全文”才索引并查找正文, 默认只查当前项目, 可勾选打开过的其他项目. 命中用于定位原文; 复用时另核对条件、版本和撤回情况. 关闭程序后可以删除工作区中的 `library.sqlite3`, 下次检索时重建缓存. 缓存包含所选材料的文本片段, 不随项目导出.
- **本地版本**: 对可信的本地 Git 仓库, 点击读取, 选一个版本和文件看它与工作区的文本差异. 勾选变动文件、填写说明, 确认后按当下磁盘内容提交. 不接管已有暂存、变基或合并, 不推送. 提交使用项目的 Git 配置与钩子. 失败时先看暂存区.
- **交付核对**: 先读所选命题、条件与适用范围, 点题名读证明, 用左侧箭头展开前提和原件. 解析复审与 Lean 分列. “有复审记录”只说明留有对应意见, 不代表整稿通过. 局部核验只覆盖注明的步骤, 外引逐项列出. 无正式回执的代码仍待复核.
- **导出研究稿**: 选结论, 核对依赖、缺口和文件, 选择项目外的新 ZIP 文件. 摘要按命题名列出前提, `claims.json` 保留编号与版本信息, `materials/` 保存可交付的登记原件. 未绑定的原件按导出当下读取; 缺失、空白或与绑定版本不符的文件只标出缺项. 已撤回的前提会标记到下游, 只能作为带问题的研究稿保存. 正式封装仍须走原 Lean 审核路径, 不会因凑齐文件或通过一次编译而放行.

## 项目约定

`state/claims.json` 为可选的 `mathdesk/claims-v1` 清单, 见 `example/state/claims.json`. 条目使用 `id`、`title`、`text`、`kind`、`needs`、`files`, 可加 `gap` 与 `next`. 请在 `text` 写出完整数学陈述, 包括对象、量词、假设和结论, 不以题名或进展摘要代替. 同稿有多个结论时在证明文件的 `locator` 填明章节 (如 `§2`) 或起始行 (如 `L236`). 预览只取登记陈述, 点击题名读证明. 用 `links` 区分所属问题、修订、反例与相关项, 不写入 `needs`. [完整交付规范](../plugins/math-research-workflow/skills/math-research-workflow/references/result-record.md)说明原件、复核与范围绑定. 标题可改; 陈述、证明或所用前提改变时重新核对, 修订写新编号, 以 `corrects` 关联旧版. 撤回用 `kind: withdrawn`.

旧项目按 `problems/README.md` 中的编号表、开题地图的简单 Mermaid 子集或已有交接识别入口. 只把显式关系画成边; 旧 Markdown 表中的链接是导航线索. 有 `state/claims.json` 时, 研究地图优先使用清单, 补入问题表中未登记的编号. 新成果要在清单中登记, 只改旧图不会新增条目.

目录遍历当前项目, 不按目录数或文件数截断. 跳过隐藏项、链接、嵌套仓库、依赖和构建目录. 阅读层排除 Agent 指令、Lean 源和机器记录; 出现访问错误时列出实际路径. 每页显示 50 份, 可输入页码跳转. 可阅读文本 (UTF-8 或带 BOM 的 UTF-16, 单份 8 MB 以内) 检索全文, 每份返回第一处命中, 分批显示, 阅读每段 64000 字符. PDF、图片、超限和其他附件可按路径查找, 点击文件夹图标在资源管理器中定位原件. 交接绑定按原协议上限 2 MB. 单份 ZIP 中登记原件合计上限 50 MB. 工作台不内嵌 PDF、执行 Lean、自动跨仓判定依赖或自动合并分支.

## 命令行与源码

从 --plugin-root 指出的目录用 PowerShell 调用 `.\mathdesk.cmd hint survey` 或 `.\mathdesk.cmd brief --project "项目路径"`, 返回 JSON. CLI 承接已有 workflow 命令; 桌面应用无需启动服务.

在源码仓库使用 Node 22+、Rust 工具链与 Windows 链接器. 从 `desktop` 执行以下命令, 使用项目外的全新构建和输出目录:

```powershell
.\build.ps1 -Work F:\tools\desk-build -Out F:\tools\desk-portable
```

单独测试: 从仓库根执行 `py -3 -B -X utf8 -m unittest discover -s desktop/tests`, 图谱、阅读和审稿逻辑用 Node 22.6+ 执行 `node --experimental-strip-types --test desktop/tests/atlas.test.mjs desktop/tests/reading.test.mjs desktop/tests/review.test.mjs`. 工作区迁移与恢复在完成前端构建后用 `cargo test --locked --release --manifest-path src-tauri/Cargo.toml` 在构建目录测试. 仅分发输出目录旁的 .exe. 请在 Git 检出中构建; 打包只选 Git 索引内的插件和示例. 单文件发行前, 将环境变量 MATHDESK_TEST_PACKAGE 设为 --plugin-root 的输出目录, 运行 `cargo test --locked --release --manifest-path src-tauri/Cargo.toml bundled_reader -- --ignored` 验证四项插件入口、研究规范与桌面消息接口. 打包脚本还会用随包 Python 检查 Lean 与工作流的配对、资产库与 Blueprint 等模块能否加载. 数学日报用上述助手命令行单独检查. 单独打包时用 `package.ps1` 指定 release 目录和全新的输出路径. 首次打包需要取得 Python 3.14.9 embeddable x64, 也可传 `-PythonZip` 指向已取得的官方包.

## 总览先读研究问题

在 `state/overview.md` 用 `## 研究目标` 写出对象、量词和待证命题, 再用 `## 数学背景` 解释已知依据及未解的一步. 支持行内与独立公式、相对链接. 英文标题为 `## Research goal` 和 `## Background`. 见[数学写作约定](../plugins/math-research-workflow/skills/math-research-workflow/references/mathematical-writing.md). 新建项目可直接填写. 旧项目优先读上述文件, 其次读 README 的同名章节, 再取明确登记的 Q1 问题. 切换命题不改变项目目标. 如需指定总览首先展示的命题, 在首个标题前单独写一行 `<!-- focus: T -->`, 将 T 替换为清单已有编号. 进展按专题写在接续页, 不追加到数学背景.

在研究地图下方点选复核层次, 可筛选结论、引理、方法和反例. 目录和交付表显示整项的最高已有依据: **未外部复核**、**已自然语言复核**、**已 Lean 复核**. 问题和地图不分级. 点“复核附录”可分开阅读审阅意见、适用限制、证明所引文献与位置、逐条声明的公理闭包以及外部数学公理的出处. 复核附录也写入研究稿. 研究综述复用项目快照, 切页先显示篇首; 刷新可重读磁盘, 打印包含全部正文与附录.

## 怎样给一条命题附上复核依据

Desk 与 [工作流插件](../plugins/math-research-workflow/skills/math-research-workflow/references/result-record.md#review-appendix) 共用判定代码. 审稿前用 `result_record.py PROJECT --review-input ID` 提取原件定位, 作者身份写在命题的 `author_ids`. 交付前用 `--evidence ID` 检查附录. 不从作者记录推定独立复核.

- 将取得的独立审稿意见作为 `role: review` 绑定在本版命题上. 新审稿报告用 JSON: `schema: mathdesk/natural-review-v1`, `claim` 为命题 ID, `statement` 为陈述原文, `proofs` 为所有证明文件相对路径到已核版本 SHA-256 的映射, `reviewer` 标明独立复核者, `verdict: APPROVED`, `coverage: full` 或 `partial`, `reason` 记录复核依据. `citations` 逐篇列 `title` 与 `locator` (版本、页码、定理号), 可加 `url` 和 `usage`, 无外引填空数组. 作者不得代签. 报告内容和来源的真实性仍由独审流程保证.
- 兼容已有逐篇解析复核的定位与冻结报告. 仅有退修信、过期版本、替换段复核或作者编译回执不能升级整项. Lean 复核要求已经封存的整项回执、类型盲读和独立比对; 依赖外引与无额外公理分开显示. 编译材料没有可查闭包时, 不推断未使用公理.
- 研究索引在 `sources.*.depends` 列出真正依赖该文献的命题. 原稿中使用带定位的 Markdown 原文链接或 TeX 文献表, 复核者所用外引另列在报告内. 论文链接、文献表与独审查阅的原文分别标注, 不把普通延伸阅读当作前提. 旧稿没有登记时, 附录直说依据缺失.

计算表或其他证书在 `purpose` 写明所解决的问题、符号和判读方法, 说明何处还需要解析证明. 该段随预览、证明和导出稿显示. 和题名一样, 它是阅读说明, 不扩大原陈述的核验范围.

## 给现有命题补充阅读资料

研究时在 CLI 交接中加入 `materials`, 或在新命题中写入同名数组再绑定版本.
只补阅读资料时运行 `mathdesk.cmd link --project P --input links.json`, 输入为 `{"materials":[...]}`, 数组格式同下.
程序按路径合并命题, 不修改已绑定的证据. [示例与冲突处理](../plugins/math-research-workflow/skills/math-research-workflow/references/result-record.md#reading-links).

在项目的 `state/materials.json` 可选登记下面的对象. 每条路径只写一次, 可指向多项命题. 路径使用项目相对路径, 必须已在阅读目录且非空. 分类用文献、工具卡、复核、计算、实验数据、笔记、手稿或历史与实验. 题名和用途分别最多 180 和 500 个字符. 用途写明阅读位置或适用边界. 已撤回、隔离、被替代的材料仅供溯源. 不在这里登记证明或授予复核状态.

```json
{"schema":"mathdesk/materials-v1","items":[
  {"path":"literature/survey.md","claims":["Q1"],"group":"文献","title":"两类边界条件的比较","usage":"第 2 节. 这里只对照假设, 不证明极值存在."}
]}
```

无此文件时仍按原命题清单阅读. 错误路径、未知命题和重复条目在刷新时提示; 修改证据仍按命题版本规则处理.

## 批量审稿

让 agent 负责批量审稿时, 使用 [review 命令](../plugins/math-research-workflow/skills/math-research-workflow/references/harness.md#batch-review)逐篇维护. 单文件版从 `--plugin-root` 指出的目录运行 `mathdesk.cmd review --project P --input change.json`, 回执即下一篇. `mathdesk.cmd brief --project P` 恢复进度. 已有宿主审稿工具时继续沿用.

点“已重写”看修订稿, 在同一窗口切换阅读版、原稿、审核记录和覆盖说明. 上一篇、下一篇遵循筛选结果; Esc 返回列表. 同一篇可以同时有修订稿和未补齐的证明. 进度条表示有审核记录的比例, 包括作者自查. “当前项”来自最近保存的队列, 不表示进程在线.

普通项目无需设置. 按已有证明或原文的结论、引理、方法、反例逐项统计, 同一文件中的不同命题分开. 文字复审看登记的复审记录. 有指定批次则按篇统计, 以批次中的审核记录和新稿为准. “整项 Lean”只取当前命题与证明匹配且通过交付核验的项目, 严格核验和依赖外引可分别筛选. 目标清单、局部步骤、作者声称覆盖都不授予整项核验.

作者或任意外部工具可按需维护 `state/review-batch.json`. 只需列入本批每篇的唯一 `id` 和 `claim` (登记命题) 或 `source` (阅读版路径). 先列范围, 再随进度增加字段. 路径相对于项目, 只展示阅读目录内可读的非空原件. 示例:

```json
{"schema":"mathdesk/review-batch-v1","title":"收敛性手稿","active":"b","items":[
  {"id":"a","section":"一致收敛","claim":"L1","original":"notes/old.md",
   "audit":"reviews/a.md","paper":"results/new.md","registered":"L1-v2",
   "decision":"covered","report":"reviews/scope.md"},
  {"id":"b","title":"端点处的收敛条件","source":"notes/endpoints.md"}
]}
```

`audit` 是文字核对, `paper` 是另存的新稿, `registered` 是直接绑定这份新稿为证明的新版命题. 有新稿时不沿用旧版的 Lean 状态. 有处理结论时附 `report` 说明覆盖范围、缺口或归档依据. `decision` 可为 `covered` (作者已核对)、`blocked` (待补正) 或 `archive` (不保留独立结果). 用新文件替换完整批次清单, 便于读取一致版本.

已有 `state/lean-queue.json` 的分批审稿记录可沿用 review 加篇数的字段和 `state/history/*/reading-map.tsv` 的 manuscript 清单, 无需迁移. 必须能唯一匹配范围和原稿路径. 显式批次优先. 通用 `state/lean-progress.json` 只提供当前项与局部目标数. 本页从磁盘刷新, 不启动验证、不写研究文件、不控制外部进程.
