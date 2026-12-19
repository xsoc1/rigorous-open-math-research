#!/usr/bin/env python3
"""Start a local mathematics project. No network, staging, commits or existing projects."""

from __future__ import annotations

import argparse
from datetime import date
import json
import os
from pathlib import Path
import stat
import subprocess

from reading_materials import manifest
import public_delivery
from research_state import atomic_write, hidden_child_options


REFERENCES = Path(__file__).resolve().parents[1] / "skills/math-research-workflow/references"
TOPICS = ("survey", "reuse", "proof", "compute", "correct", "lean", "resume", "handoff")


def guide(Language):
	Name = "research-hints.zh.md" if Language == "zh" else "research-hints.md"
	return (REFERENCES / Name).read_text(encoding="utf-8")


def hints(Language):
	"""Read the same portable Markdown used in new projects, never project instructions."""
	Sections = {}
	for Section in guide(Language).split("\n## ")[1:]:
		Heading, _, Body = Section.partition("\n")
		Key, _, Title = Heading.partition(" · ")
		if(not Title or not Body.strip() or Key in Sections):
			raise ValueError(f"invalid research hint: {Heading}")
		Sections[Key] = dict(title=Title, text=Body.strip())
	if(tuple(Sections) != TOPICS):
		raise ValueError("incomplete research hints")
	return Sections


def one_line(Text):
	if(not Text.strip() or len(Text.strip().splitlines()) != 1 or "\x00" in Text):
		raise argparse.ArgumentTypeError("use a nonempty single line")
	return Text.strip()


def opening_files(Title, Question, Language, *, Reading=None, Finding=None, Action=None, Gap=None, Background=None):
	Today = date.today().isoformat()
	Chinese = Language == "zh"
	def tr(Zh, En):
		return Zh if Chinese else En

	Home = tr("项目首页", "Overview")
	Map = tr("研究地图", "Research map")
	Survey = tr("开题调研", "Initial survey")
	Resume = tr("接续", "Resume")
	Initial = tr("尚未核对文献", "Literature not checked")
	Unknown = tr("待判定", "Unassessed")
	Compare = tr("比较假设", "Compare hypotheses")
	Next = tr("先找与 Q1 最接近的原始陈述, 对照量词和假设, 再确定缺口.",
		"Find the closest primary statement to Q1. Compare quantifiers and hypotheses before identifying a gap.")
	Rule = tr("按委托范围工作. 续接先读当前进度和相关原文. 数值、条件结果与证明分列. 结论或依赖改变时更新地图, 读者所见结论改变时同步首页.",
		"Follow the requested scope. Resume from current progress and relevant sources. Separate numerics, reductions and proofs. Update the map on claim or dependency changes and the overview on reader-facing changes.")
	Status = Initial
	Summary = f"**{Initial}.**"
	MapNote = f"**{Unknown}.** {Next}"
	Diagram = f'S1["S1 · {Initial}"] -. {Compare} .-> Q1["Q1 · {Unknown}"]'
	if(Reading):
		Status = tr("限定调研", "Scoped survey")
		Next = Action
		MapNote = Finding
		if(Gap):
			# Only short plain labels go into Mermaid. Keep full math in the keyed text.
			Label = tr("缺口", "Gap")
			if(len(Gap) <= 52 and all(C.isalnum() or C in " ,.:;?-，。；：、？" for C in Gap)):
				Label = Gap
			Diagram = (f'S1["S1 · {Survey}"] --> G1["G1 · {Label}"]\n'
				f'    G1 -. {tr("待查", "To check")} .-> Q1["Q1 · {tr("待判定", "Unresolved")}"]')
			MapNote += f"\n\n## G1\n\n{Gap}"
			Summary = f"{Finding}\n\n**[{tr('待判定', 'Unresolved')}](research_map.md#g1)**: {Gap}"
		else:
			Diagram = f'S1["S1 · {Survey}"] --> Q1["Q1 · {tr("原文已答", "Answered in source")}"]'
			Summary = f"**{tr('原文已答', 'Answered in source')}**: {Finding}"
	# Omit long passages rather than truncating a hypothesis or a formula.
	if(len(Summary)>420 or len(Summary.splitlines())>4):
		Summary = (tr("已完成初步对照, 尚有缺口.", "Initial comparison complete; a gap remains.")
			+f" [{tr('具体范围','Scope')}](research_map.md#g1)" if Gap else
			tr("原问题已在所引来源得到回答.", "The cited source answers the stated question."))
	Guide = tr("阅读与协作","Reading and contributing")
	SurveyBody = Reading or f"{Question}\n\n{Next}"
	Hint = tr("开题或重判时, 除论文外还要查 GitHub 首发、修订和形式化登记. [按疑点选入口](research_hints.md), 不逐项打卡. 先交付有依据的结论和缺口.",
		"When opening or reassessing, check GitHub, corrections and formal registries alongside papers. Pick [hints by question](research_hints.md), not a checklist. Deliver supported findings and gaps first.")
	Overview = f"## {tr('研究目标','Research goal')}\n\n{Question}\n"
	if(Background or Finding):
		Overview += f"\n## {tr('数学背景','Background')}\n\n{Background or Finding}\n"
	Files = {
		"state/overview.md": Overview,
		"research_hints.md": guide(Language),
		"README.md": f"""# {Title}

{Question}

{Summary}

## {Guide}

[{Map}](research_map.md) · [{Survey}](literature/survey.md) · [{Resume}](state/RESUME.md)

{tr("参与研究时, 请注明所讨论的陈述和原文位置. 若使用 GitHub, 可先提议题或提交草稿 PR.", "Give the statement and source location when contributing. On GitHub, start with an issue or a draft PR.")}
""",
		"research_map.md": f"""# {Map} · {Title}

```mermaid
flowchart LR
    {Diagram}
```

## Q1

{Question}

{MapNote}

[S1 · {Survey}](literature/survey.md)

[{Home}](README.md) · [{Resume}](state/RESUME.md)
""",
		"literature/survey.md": f"""# S1 · {Survey}

[Q1](../research_map.md#q1) · {Today} · **{Status}**

{SurveyBody}
""",
		"state/RESUME.md": f"""# {Resume} · {Today}

[Q1](../research_map.md#q1) · [S1](../literature/survey.md) · {Status}.

{Next}
""",
		"AGENTS.md": f"""# {Title}

{Rule}

{tr("README 是一屏的仓库入口, 不写成综述. 一句问题与范围, 一段最强有据结果及局限, 直链证明与复核范围. 指向地图、综述和协作方式, 有已验证的复现命令再给出. 研究沿革、文献比较、证明和日志另存.", "Keep README a one-screen repository entry, not a survey. State the question, strongest supported result and limit. Link proof, review scope, map, survey and contribution route. Include a tested reproduction command if available. Keep history, references, proofs and logs elsewhere.")}

{tr("仅在受托批量审稿且可写时, 先列范围, 每篇随存随记审核、修订稿和覆盖说明. 沿用宿主队列, 否则用 math_harness.py review 维护 state/review-batch.json. 缺口留待回补, 作者自查不算独审.", "Writable batch reviews only: scope once, then track each audit, revision and coverage report as saved. Use the host queue or math_harness.py review for state/review-batch.json. Preserve gaps. Self-checks are not independent reviews.")}

{tr("保留结果先定主结论, 引理接回主证明, 用 Lean 核对整组类型和公理. 受阻时保存目标、原因和恢复条件, 可继续独立或显式条件性探索, 不把缺口当作已证. 调研和试算不设门槛.", "Pin retained conclusions first. Reconnect lemmas and check all roots and axioms in Lean. Save blocked targets, reason and revisit condition. Continue independent or explicitly conditional exploration without treating gaps as proved. No gate for exploratory work.")}

{tr("自由选路. 开题读过原文后建立 docs/living-survey.md. 有实质变化才更新前沿、完整专题证明与综述相关节, 附记号和实际引文. 接续时留意外部进展, 先核原文再吸纳. 用研究工作流或 MathDesk 的 research 更新 state/research.json 并同步受影响小节, intake 可查本机日报, 获准联网调研时可加 --refresh.", "Choose methods freely. After actual reading start docs/living-survey.md. On significant changes update gaps, self-contained topic proofs and affected sections, with notation and cited references. Check new leads against originals. Use research to sync state/research.json and affected sections, intake for local feeds (--refresh for authorized public updates).")}

{tr("本机缓存和私有记录放 research/work/local/, 特例用 research --local-only 文件名. 只维护一份综述, research 同步后检查 github, 首页链接 docs/survey-github.md. 按清单交付证明和复核依据, 不上传本机副本, 不自动推送.", "Keep caches and private records in research/work/local/. For exceptions use research --local-only FILE. Edit one survey. Check github after research sync and link docs/survey-github.md from README. Select proofs and evidence explicitly, omit private copies. Never auto-push.")}

{tr("总览 state/overview.md 先写研究目标与数学背景: 给定对象、精确量词、待证结论及已知结果留下的缺口. 按 math-writing 或工作流的 references/research-standards.md 写作, 定义先于使用, 引用给出位置及适用条件, 关键推导可复核. 进展另记在接续页. 计算或证书用 purpose 说明解决什么、如何读和还缺哪一步. 局部 Lean 核验不替代整项.", "Lead state/overview.md with Research goal and Background: objects, quantifiers, target and gap. Use math-writing or the workflow’s references/research-standards.md: define terms before use, justify key steps, locate citations and check hypotheses. Log progress separately. Use purpose to explain what computations decide, how to read them and what remains. Do not extend a Lean check to the parent result.")}

{tr("按命题交付: 题名写清对象与结论, 另列完整陈述、证明位置及直接前提. 用到外引就记原文、版本、位置和用途. 在 state/claims.json 绑定证明与独审原件, 用 result_record.py 查看分级和公理附录, 不手填通过.", "Deliver a descriptive title, exact statement, proof location and premises. Record originals, versions, locators and use as cited. Bind proof and independent reports in state/claims.json. Derive grades and axiom appendices via result_record.py, never by hand.")}

{tr("保存有用材料时就关联到具体问题或命题. state/materials.json 每个相对路径一项, 写 path、claims、group、title、usage (用途和限制). 交接可带 materials; 证明和直接前提另记. 首次建命题清单保留已引用的 Q1 等编号.", "Link useful material to the specific question or result when saving it. In state/materials.json keep one entry per path with claims, group, title and usage (purpose and limits). Include materials at handoff; keep proof and premises separate. Carry Q1 and other referenced IDs into the first claims list.")}

{Hint}

[{Resume}](state/RESUME.md) · [{Map}](research_map.md)

## {Today}

{tr("研究目标", "Research objective")}: [Q1](research_map.md#q1) · {Title}

{tr("本地建仓", "Local initialization")}. {Status}. {Next}
""",
		".gitignore": public_delivery.DEFAULTS,
	}
	if(Reading):
		Files["docs/living-survey.md"] = f"# {Title}\n\n{Question}\n\n## {tr('已知结果与原问题','Known results and the question')}\n\n{Finding}\n"
		if(Gap):
			Files["docs/living-survey.md"] += f"\n## {tr('尚待解决的问题','Remaining question')}\n\n{Gap}\n"
		Files["README.md"] += f"\n[{tr('研究综述','Living survey')}](docs/living-survey.md)\n"
		Entry = dict(path="literature/survey.md",claims=["Q1"],group="文献",title=Survey,
			usage=tr("对照原题的假设、已查范围与文献结论.", "Compare the question's hypotheses, search scope and sources."))
		Files["state/materials.json"] = json.dumps(manifest([Entry]),ensure_ascii=False,indent=2)+"\n"
	return Files


def start_project(Project, Files):
	Target = Project.expanduser()
	if(Target.is_symlink() or (Target.exists() and
			getattr(Target.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)):
		raise ValueError("choose a real directory, not a link")
	Root = Target.resolve()
	if(not Root.parent.is_dir()):
		raise ValueError("choose an existing workspace parent")
	if(Root.exists() and (not Root.is_dir() or any(Root.iterdir()))):
		raise ValueError("target is occupied; inspect it instead of reinitializing")
	for Parent in Root.parents:
		if(os.path.lexists(Parent / ".git") or
				((Parent / "HEAD").is_file() and (Parent / "objects").is_dir() and (Parent / "refs").is_dir())):
			raise ValueError(f"inside a repository ({Parent}); use a sibling or the existing project")

	# A calling hook's GIT_DIR / GIT_WORK_TREE must not redirect initialization.
	Environment = {K: V for K, V in os.environ.items() if not K.upper().startswith("GIT_")}
	Result = subprocess.run(["git", "init", "--quiet", "--template=", "--initial-branch=main", "--", str(Root)],
		env=Environment, capture_output=True, **hidden_child_options())
	if(Result.returncode):
		raise ValueError(Result.stderr.decode(errors="replace").strip())
	for Name, Body in Files.items():
		Item = Root / Name
		Item.parent.mkdir(exist_ok=True)
		with Item.open("x", encoding="utf-8", newline="\n") as Output:
			Output.write(Body)
	return Root


def main():
	Parser = argparse.ArgumentParser(description=__doc__)
	Parser.add_argument("--project", type=Path, required=True, help="new or empty directory outside any Git repository")
	Parser.add_argument("--title", type=one_line, required=True)
	Parser.add_argument("--question", type=one_line, required=True, help="precise one-line research question, not the whole prompt")
	Parser.add_argument("--lang", choices=("zh", "en"), required=True)
	Parser.add_argument("--background", type=one_line, help="mathematical setting and known results")
	Parser.add_argument("--survey", help="actual reading, source locations and limits (Markdown)")
	Parser.add_argument("--finding", type=one_line, help="scoped takeaway for the reader")
	Parser.add_argument("--next", type=one_line, help="next action or stopping point")
	Scope = Parser.add_mutually_exclusive_group()
	Scope.add_argument("--gap", type=one_line, help="specific missing link, including inaccessible evidence")
	Scope.add_argument("--answered", action="store_true", help="the checked source answers the exact question")
	Args = Parser.parse_args()
	Survey = (Args.survey or "").strip()
	if(any((Args.survey is not None, Args.finding, Args.next, Args.gap, Args.answered))
			and not (Survey and Args.finding and Args.next and (Args.gap or Args.answered))):
		Parser.error("provide --survey, --finding, --next and either --gap or --answered together")
	try:
		Files = opening_files(Args.title, Args.question, Args.lang, Reading=Survey,
			Finding=Args.finding, Action=Args.next, Gap=Args.gap, Background=Args.background)
		Root = start_project(Args.project, Files)
	except (OSError, ValueError) as Error:
		Parser.error(str(Error))
	Report = dict(project=str(Root),survey="literature/survey.md",survey_status="RECORDED" if Survey else "NOT_STARTED")
	if(Survey):
		# Render the supplied opening, without manufacturing a review baseline.
		import research_notes
		Parts = research_notes.chapters(Files[research_notes.PAPER])
		Book = dict(sections=[dict(title=T,text=B,issues=[]) for T,B in Parts.items()],symbols={},sources={})
		Report["github"] = public_delivery.refresh(Root,Book,{}, {},research_notes.LINK)
		if(Report["github"]["status"]=="current"):
			Old = Files["README.md"]
			Title = "研究综述" if Args.lang=="zh" else "Survey"
			Link = "["+Title+"](docs/survey-github.md) · [MathDesk](docs/living-survey.md)"
			New = Old.rsplit("\n[",1)[0]+"\n"+Link+"\n"
			atomic_write(Root/"README.md",New.encode(),Old.encode())
	print(json.dumps(Report,ensure_ascii=False))


if(__name__ == "__main__"):
	main()
