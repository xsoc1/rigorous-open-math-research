# MathDesk CLI

不打开工作台就可以开始或继续研究. 解压到可信目录, 用 Python 3.10+ 执行下面的入口. 不要求桌面程序、MCP、Codex 或单独安装技能. 本地建仓需要 Git; 资料库的 YAML 工具需要 PyYAML. 只有实际运行 Lean 时才需要项目指定的工具链和依赖。

```text
python -I -B -X utf8 cli/mathdesk.py --version
python -I -B -X utf8 cli/mathdesk.py brief --project "/path/to/project" --compact
```

Windows 也可从解压目录使用 `mathdesk.cmd` (需 Python 启动器); 在 Linux 上可运行 `sh ./mathdesk`. 若已安装 Windows 单文件版, 直接用 `MathDesk.exe --cli` 即可, 不用重复下载. 下文的 `mathdesk` 代表所选入口. 不运行来自待审仓库的同名程序.

## 把项目交给助手

- 新课题用 `mathdesk init --project P --title "课题名" --question "完整数学问题"`. P 是仓库外的新目录. 希望下次启动本机工作台时列入项目列表, 再加 `--workspace`. 初始化不等于完成调研.
- 接续用 `mathdesk brief --project P --compact`. 需要原文、批次和完整关系时去掉 `--compact`, 加 `--claim ID`. 核对交接、任务权限和退修意见, 不因中断重复派发.
- 用 `mathdesk guide` 读取简短入口. 按需查 `guide workflow`、`guide methods`、`guide assets`、`guide lean` 或 `guide writing --project P`. 路径按各自文件的目录解析. 跟随原题, 语言偏好不能改变验证规则.
- 用 `mathdesk intake --project P --query "关键词"` 读取同一份前沿资料, 核查原文后再引用. 只有获准联网时才用 `--refresh`. 用 `mathdesk snapshot --project P --survey --reviews` 查阅工作台使用的命题、路线和核验信息, `catalogue --project P` 查看完整目录.
- `mathdesk record --project P --input handoff.json` 记录有意义的进展. 用 `mathdesk delivery --project P --claim ID` 查缺口. `mathdesk result P --evidence ID` 查看依据及范围. 当 `localSources.problems` 非空时, 取回同版源码再复用; `recorded` 只说明原来核过哪一版. 组装候选和作者核验不授予证明等级.
- 已准备依赖时，用 `mathdesk develop --project P --output LOGS --direct check --file Proof.lean` 试编。输出目录在项目外；不生成保存回执或核验等级。
- 写完 `proof.md` 后，用 `mathdesk result P --template ID --markdown` 生成[登记表](plugins/math-research-workflow/skills/math-research-workflow/references/result-record.md#markdown)。引用本地表格时加一行 `随稿数据：verification/rows.tsv | 第 2 至 40 行`。核验说明写状态、范围和 Lean 编译结果；有 Lean 只交源码，复审按需进行。
- `--draft ID --input FILE` 保存私稿。反例用 `反例针对：Q`，修订用 `修订：T`。核对原文后用 `--bind ID --input FILE` 登记；也可指定预检返回的草稿文件。原 JSON、`--input -` 和已有清单的 `--bind ID` 仍可用。
- 在 `flow stage` 或 `flow publish` 的两次调用中可使用相同的 `--workspace W` 复用派生文本。确认时仍核对目标、原件和实际交付文件。
- `brief --project P --claim Q --compact` 给出该问题直连的近期成果和检索命令；不把进展当作前提。合稿时，在 `flow pack` 或 `flow share` 及对方 `flow receive` 的预览和确认中都加 `--with-survey`。

[完整命令与数据格式](plugins/math-research-workflow/skills/math-research-workflow/references/harness.md) · [独审与封装](plugins/lean-verify/skills/lean-verify/references/v2-submission.md) · [工作流入口](agent/mathdesk/skills/mathdesk/SKILL.md)

### 接续退修或复用其中一项

`brief --project P --compact` 保留交接人和未解决条件. 用 `flow coverage --project P --claim T` 读本版 `returnNote` 的完整意见和已匹配的行号. 单列声明只选 `offers` 中的项, 按该项的 `needs` 逐个传给 `flow part --need`. 需要重新编译时用 `flow sources --project P --claim ID --output NEW` 取所选声明的同版源码和所需导入. 完整交付仍用整稿.

### 把一篇稿件交付给另一位研究者

用 `mathdesk flow plan --project P --base origin/main` 查看变动。`joint` 列出可以合稿的组合。`includedIn` 给出已经包含该单篇的可交付入口；`survey[].upstream` 表示须先同步主线的缺失章节。用 `--claim Left --claim Right` 选择两篇，`flow plan` 的 `selection` 返回本批范围。给 `flow stage` 传入相同选择，生成候选分支，或用 `flow pack` 回传成果包。接收方在本项目运行 `flow receive --project Q --from 成果包.zip`，核实来源和文件后才附加 `--confirm TOKEN`。

`mathdesk flow capabilities` 查询 [mathdesk/flow-v1](plugins/math-research-workflow/skills/math-research-workflow/references/result-flow.md). 使用 JSON 请求也须由宿主单独指定本地路径和确认码. 所有本机预检均可离线进行, GitHub 发布和附件链接另需已授权的 `gh`.

### 在验证时继续研究

`lean --output` 按指定目标在本机运行，保留输入和结果，不扫描正文补列断言。可用 `brief --project P --compact` 接续已有核验。`submission`、`reviewer` 用于另行委托的声明核对。

宿主可把当前可见的委派和回传工具名用逗号分隔写入 `MATHDESK_HOST_TOOLS`, 用 `mathdesk info` 查看建议. 不提供清单时默认交协调者; 只有克隆作者会话的工具不能独审. [核对下一步和交接方式](plugins/math-research-workflow/skills/math-research-workflow/references/harness.md#从作者核验到独审)

## 存储与复现

用 `mathdesk storage scan --project P --source OUTPUT` 盘点旧核验目录, `storage tidy` 按返回的批次编号预览, 确认后才归档. 用 `storage restore` 预览并按原路径恢复. 在可信机器上用原版本复核, 不执行别人提供的清单中的程序. 新批次可选择 `lean --managed-output`, 也可通过 `environment` 登记已安装的工具链与固定依赖. [完整示例与恢复条件](plugins/math-research-workflow/skills/math-research-workflow/references/storage.md).

## For a headless host

Use a trusted copy of `python3 -I -B -X utf8 cli/mathdesk.py` or `sh ./mathdesk`. Run `brief --project P --compact` to resume and `guide` for the optional agent handoff. Use `--help` with any command. No GUI, local server or model is required. Install Git for new projects, PyYAML for YAML tools and the project's pinned Lean environment for formal work. The CLI uses the same evidence rules as the desktop. Use `flow capabilities` for the versioned request, `flow plan --project P --base REV` for individual and joint delivery sets and `flow assets --project P --query TEXT` for reuse. Pass file access and consent separately from JSON. A preview never pushes a branch.

仅供个人研究学习使用. [项目许可](LICENSE) · [原有材料许可](LICENSE-LEGACY-MIT). 写作标准来自 [math-writing](https://github.com/xsoc1/math-writing), 公开资料快照来自 [math-frontier-digest](https://github.com/xsoc1/math-frontier-digest). 原始论文、引文及第三方组件各按原有许可使用.
