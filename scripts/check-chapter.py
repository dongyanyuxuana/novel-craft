#!/usr/bin/env python3
# novel-craft 章节检查脚本:字数/禁词/转述词/章首章末结构自动检查。
#
# 用法:
#     python check-chapter.py <章节文件.md> [--min-words N] [--review-file 审查表.md]
#     python check-chapter.py <目录/> [--min-words N]
# --review-file 仅适用于单个章节文件:审查表写明带理由的豁免章首/豁免章末时,
# 对应硬失败降为豁免并打印理由;无理由/无审查记录不得豁免。
#
# 返回非零退出码 = 有问题,并列出具体命中行。
#
# 禁词清单与 references/07-checklists.md 逐条同步:
# - 禁词0: 操/然后/接着/于是/说不清/莫名(成人向作品用"肏"替"操")
# - 转述词0: 她想/她觉得/她感到/她意识到(后接标点)
# - 转述词0变体: 缩主语转述句"X想,"(任意人名/称呼后接"想"+标点)
# - 上帝视角0: 她不知道的是/殊不知
# - 作者抒情0: 青砖上是她家的地
# - 心理滤镜0: 这意味着/原来如此/这说明
#
# 结构规则三级(章首/章末标记,稳定、可计数):
# - 硬失败(退出码1):硬标记词命中,且不在对白内、不是对白开场、且位于
#   章首开头或章末最后一段的末句——真正的总述/总结腔。
# - 警告(退出码0,须登记 issues):软标记词命中,或硬标记词出现在对白内、
#   对白开场首句对白区内、章末非末句(其后已有场景句)等易误报情形。
# - 豁免(退出码0,打印留痕):审查表以「豁免章首:/豁免章末:」写明
#   >=8字理由(含位置与依据)时,对应硬失败/警告降为豁免;理由为空、
#   只是「无」或无审查文件时不豁免。豁免只覆盖章首/章末结构标记,
#   不覆盖禁词/转述词/字数等其他硬项。
# - 对白段数、段落数、句长均值/标准差只报告为指标,不单独判错;
#   同场对白缺位由审查官结合结构文档判定。
#
# 规则说明:
# 1. "操"排除专名"操偶"(pattern 中 (?!偶) 即此意)。
# 2. "## 构师备注"元数据段整体跳过(备注文字不计入正文)。
# 3. 文档模式:路径含 agents//references//templates/ 或首行是 frontmatter
#    的文件视为规格文档,字数线 500 且跳过禁词/结构检查。
#    小说草稿/正文仍按 --min-words(默认3500)成章线全查。

import argparse
import re
import statistics
import sys
from pathlib import Path

PATTERNS = [
    (r"操(?!偶)", "禁词0(操)"),
    (r"然后", "禁词0(然后)"),
    (r"接着", "禁词0(接着)"),
    (r"于是", "禁词0(于是)"),
    (r"说不清", "禁词0(说不清)"),
    (r"莫名", "禁词0(莫名)"),
    (r"(?:她想|她觉得|她感到|她意识到)(?=[,，。;；:：])", "转述词0"),
    (r"(?:[他她你]|[爹娘哥姐爷奶兄弟妹儿女])想(?=[,，。;；:：])", "转述词0(缩主语变体)"),
    (r"她不知道的是|殊不知", "上帝视角0"),
    (r"这意味着|原来如此|这说明", "心理滤镜0"),
    (r"青砖上是她家的地", "作者抒情0"),
]
COMPILED = [(re.compile(p), tag) for p, tag in PATTERNS]

# 硬标记:元叙述总述(本章主要讲述...)与收束总结(总而言之...)。
# 软标记:可作合法场景/钩子开头的词句,命中只警告,由审查官判定。
OPENING_HARD = [
    "本章主要讲述", "这一章主要", "本章讲述", "主要讲述了",
    "总体来说", "总的来说", "值得一提的是", "背景介绍",
]
OPENING_SOFT = [
    "很久以前", "故事发生在", "话说", "在这个世界里", "这是一个关于",
]
OPENING_SUMMARY = OPENING_HARD + OPENING_SOFT
ENDING_HARD = [
    "总而言之", "综上所述", "总的来说", "归根结底", "一言以蔽之", "这标志着",
]
ENDING_SOFT = [
    "新的篇章即将", "命运的齿轮", "故事才刚刚开始", "这只是开始。",
]
ENDING_SUMMARY = ENDING_HARD + ENDING_SOFT
WAIVER_PLACEHOLDERS = {"", "无", "无。", "无理由", "待填", "-", "—", "null", "None"}
WAIVER_MIN_CHARS = 8
QUOTE_OPENERS = "“‘「『"
QUOTE_RE = re.compile(r"“[^”]*”|「[^」]*」|『[^』]*』|‘[^’]*’")
NOTE_MARKER = re.compile(r"^\s*##\s*构师备注", re.MULTILINE)
FRONTMATTER = re.compile(r"^\s*---\s*$", re.MULTILINE)
DOC_MIN_WORDS = 500
CHAPTER_MIN_WORDS = 3500
DIALOGUE_CHARS = "“”‘’「」『』"


def parse_waivers(review_path):
    """审查表机读豁免:返回 {'opening': 理由} / {'ending': 理由}。

    有效条件:行首为「豁免章首:」/「豁免章末:」,理由去空白后 >=8 字、
    不含「待填」、整行值不是占位词。无有效理由即不存在该键(不豁免)。
    """
    waivers = {}
    if review_path is None:
        return waivers
    text = read_text(Path(review_path))
    for kind, label in (("opening", "豁免章首"), ("ending", "豁免章末")):
        m = re.search(r"(?m)^\s*[-*]?\s*" + label + r"\s*[:：]\s*(.+)$", text)
        if not m:
            continue
        reason = m.group(1).strip()
        compact_reason = re.sub(r"\s", "", reason)
        if compact_reason in WAIVER_PLACEHOLDERS or len(compact_reason) < WAIVER_MIN_CHARS:
            continue
        if "待填" in reason or "无豁免时" in reason or compact_reason.startswith("无("):
            continue
        waivers[kind] = reason
    return waivers


def quote_spans(compact_text: str):
    return [(m.start(), m.end()) for m in QUOTE_RE.finditer(compact_text)]


def pos_in_quotes(pos: int, spans) -> bool:
    return any(start <= pos < end for start, end in spans)


def final_sentence_start(compact_text: str) -> int:
    starts = [0]
    for m in re.finditer(r"[。！？!?]", compact_text):
        if m.end() < len(compact_text):
            starts.append(m.end())
    return starts[-1] if starts else 0


def _all_hits(text, markers):
    hits = []
    for marker in markers:
        for m in re.finditer(re.escape(marker), text):
            hits.append((m.start(), marker))
    return sorted(hits)


def _pick_finding(evaluated):
    """evaluated: [(marker, level, why)];任一 hard 优先,否则取首个 warn。"""
    for marker, level, why in evaluated:
        if level == "hard":
            return marker, level, why
    return evaluated[0] if evaluated else None


def classify_opening(compact_body: str):
    """返回 (marker, level, why) 或 None;level 为 'hard'|'warn'。

    逐个命中单独分级:软标记/对白内命中不能掩盖其后同段的硬标记命中,
    同一标记词的后续出现也要计入(不能只看首次 index)。
    """
    opening = compact_body[:300]
    hits = _all_hits(opening, OPENING_SUMMARY)
    if not hits:
        return None
    spans = quote_spans(opening)
    starts_dialogue = compact_body[:1] in QUOTE_OPENERS
    # 对白开场只豁免首句对白区(开场引号span + 其后叙述者归属句):
    # 归属句结束后的叙述命中仍按硬标记判,不能凭开场对白洗白整段总述。
    mitigate_until = None
    if starts_dialogue and spans:
        qend = spans[0][1]
        m = re.search(r"[。！？!?]", opening[qend:])
        mitigate_until = qend + m.end() if m else len(opening)
    evaluated = []
    for pos, marker in hits:
        if pos_in_quotes(pos, spans):
            evaluated.append((marker, "warn", "标记位于对白内"))
        elif mitigate_until is not None and pos < mitigate_until:
            evaluated.append((marker, "warn", "正文以对白开场,标记在首句对白区"))
        elif marker in OPENING_HARD:
            evaluated.append((marker, "hard", "硬标记词位于章首叙述区"))
        else:
            evaluated.append((marker, "warn", "软标记词,可能为合法场景开头"))
    return _pick_finding(evaluated)


def classify_ending(body: str):
    """返回 (marker, level, why) 或 None,判定对象为最后一段。

    按空行切段必须在保留换行的 body 上做;先去空白再切段会把整章
    并成一段,章中部的标记会被误判为章末标记。
    """
    paragraphs = [re.sub(r"\s", "", p) for p in re.split(r"\n\s*\n", body) if p.strip()]
    if not paragraphs:
        return None
    last_para = paragraphs[-1]
    hits = _all_hits(last_para, ENDING_SUMMARY)
    if not hits:
        return None
    spans = quote_spans(last_para)
    final_start = final_sentence_start(last_para)
    evaluated = []
    for pos, marker in hits:
        if pos_in_quotes(pos, spans):
            evaluated.append((marker, "warn", "标记位于对白内"))
        elif marker in ENDING_SOFT:
            evaluated.append((marker, "warn", "软标记词,可能为场景钩子收束"))
        elif pos < final_start:
            evaluated.append((marker, "warn", "硬标记词不在末句,其后已有场景句"))
        else:
            evaluated.append((marker, "hard", "硬标记词位于章末段末句叙述区"))
    return _pick_finding(evaluated)


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return path.read_text(encoding="gbk")


def prose_body(body_text: str) -> str:
    lines = [ln for ln in body_text.splitlines() if not re.match(r"^\s*#", ln)]
    return "\n".join(lines).strip()


def metrics_for(body: str):
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
    dialogue_paras = [p for p in paragraphs if any(ch in p for ch in DIALOGUE_CHARS)]
    sentences = [s.strip() for s in re.split(r"[。！？!?]+", body) if len(re.sub(r"\s", "", s)) > 1]
    lens = [len(re.sub(r"\s", "", s)) for s in sentences]
    avg = round(statistics.mean(lens), 1) if lens else 0
    sd = round(statistics.pstdev(lens), 1) if len(lens) > 1 else 0
    return {
        "paragraphs": len(paragraphs),
        "dialogue_paragraphs": len(dialogue_paras),
        "avg_sentence_len": avg,
        "sentence_len_sd": sd,
        "sentence_count": len(lens),
    }


def check_file(path: Path, min_words_override=None, waivers=None):
    """返回 (hard_issues, warnings, waived, metrics)。"""
    hard = []
    warnings = []
    waived = []
    waivers = waivers or {}
    text = read_text(path)
    rel = str(path).replace("\\", "/")
    is_doc = ("agents/" in rel) or ("references/" in rel) or ("templates/" in rel)
    if not is_doc and FRONTMATTER.match(text):
        is_doc = True

    body_text = NOTE_MARKER.split(text)[0]
    body_nohead = re.sub(r"^\s*#.*$", "", body_text, flags=re.MULTILINE)
    word_count = len(re.sub(r"\s", "", body_nohead))
    if is_doc:
        min_words = DOC_MIN_WORDS
    elif min_words_override is not None:
        min_words = min_words_override
    else:
        min_words = CHAPTER_MIN_WORDS
    if word_count < min_words:
        mode = "文档" if is_doc else "成章"
        hard.append(f"字数不足: {word_count} 字 (<{min_words} {mode}线)")
    if is_doc:
        return hard, warnings, waived, None

    for i, line in enumerate(body_text.split("\n"), 1):
        for pattern, tag in COMPILED:
            if pattern.search(line):
                hard.append(f"L{i}: 命中[{tag}] -> {line.strip()[:50]}")

    body = prose_body(body_text)
    if body:
        compact = re.sub(r"\s", "", body)
        for kind, label, finding, hint in (
            ("opening", "章首", classify_opening(compact), "前300字应先落动作/对白/感官细节"),
            ("ending", "章末", classify_ending(body), "应落在画面/台词/未完成动作"),
        ):
            if not finding:
                continue
            marker, level, why = finding
            if kind in waivers:
                waived.append(
                    f"结构豁免[{label}标记:{marker}](原分级={level},{why}): "
                    f"审查表理由={waivers[kind]}"
                )
            elif level == "hard":
                hard.append(f"{label}硬失败标记[{marker}]:{why};{hint}(有理由豁免须审查表写明,见 --review-file)")
            else:
                warnings.append(f"{label}警告标记[{marker}]:{why};{hint}(可登记 issues,或审查表写理由豁免)")
    return hard, warnings, waived, metrics_for(body)


def main():
    parser = argparse.ArgumentParser(description="novel-craft 章节检查:字数/禁词/转述词/章首章末结构")
    parser.add_argument("target", help="章节文件.md 或目录")
    parser.add_argument("--min-words", type=int, default=None,
                        help="本章成章字数线(取状态 chapter_min_words;默认 3500,文档模式 500)")
    parser.add_argument("--review-file", default=None,
                        help="审查表路径(仅单个章节文件):表内带理由的豁免章首/豁免章末对硬失败/警告生效并打印")
    args = parser.parse_args()

    target = Path(args.target)
    if not target.exists():
        print(f"路径不存在: {target}")
        sys.exit(2)
    files = sorted(target.rglob("*.md")) if target.is_dir() else [target]
    waivers = {}
    if args.review_file:
        if target.is_dir() or len(files) != 1:
            print("--review-file 仅适用于单个章节文件")
            sys.exit(2)
        if not Path(args.review_file).is_file():
            print(f"审查表不存在: {args.review_file}")
            sys.exit(2)
        waivers = parse_waivers(args.review_file)
        if waivers:
            print("审查豁免已读: " + "; ".join(f"{k}={v}" for k, v in waivers.items()))

    total_hard = 0
    total_warn = 0
    total_waived = 0
    for f in files:
        hard, warnings, waived, metrics = check_file(f, args.min_words, waivers)
        total_hard += len(hard)
        total_warn += len(warnings)
        total_waived += len(waived)
        if metrics:
            print(f"指标[{f.name}]: 段落={metrics['paragraphs']} 对白段={metrics['dialogue_paragraphs']} "
                  f"句子={metrics['sentence_count']} 句均长={metrics['avg_sentence_len']} 句长标准差={metrics['sentence_len_sd']}")
        if hard or warnings or waived:
            print(f"\n=== {f} ===")
            for issue in hard:
                print(f"  ✗ {issue}")
            for issue in warnings:
                print(f"  ⚠ 警告 {issue}")
            for issue in waived:
                print(f"  ✓ 豁免 {issue}")
        else:
            print(f"✓ {f} 通过")

    if total_hard:
        print(f"\n共 {total_hard} 个硬问题,需修复(警告 {total_warn} 项,豁免 {total_waived} 项)")
        sys.exit(1)
    suffix = []
    if total_warn:
        suffix.append(f"警告 {total_warn} 项须登记 issues")
    if total_waived:
        suffix.append(f"豁免 {total_waived} 项已留痕")
    print("\n全部通过" + (f"({'; '.join(suffix)})" if suffix else ""))


if __name__ == "__main__":
    main()
