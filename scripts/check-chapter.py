#!/usr/bin/env python3
# novel-craft 章节检查脚本:字数/禁词/转述词/章首章末结构自动检查。
#
# 用法:
#     python check-chapter.py <章节文件.md> [--min-words N]
#     python check-chapter.py <目录/> [--min-words N]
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
# 结构规则(稳定、可计数,不引入脆弱规则):
# - 章首前300字出现背景/总述标记词 = 问题(先落动作/对白/感官细节)。
# - 章末最后一段出现总结标记词 = 问题(落在画面/台词/未完成动作)。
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

OPENING_SUMMARY = [
    "很久以前", "故事发生在", "本章主要讲述", "这一章主要", "本章讲述",
    "总体来说", "总的来说", "值得一提的是", "话说", "在这个世界里",
    "这是一个关于", "背景介绍", "主要讲述了",
]
ENDING_SUMMARY = [
    "总而言之", "综上所述", "总的来说", "归根结底", "一言以蔽之",
    "这标志着", "新的篇章即将", "命运的齿轮", "故事才刚刚开始",
    "这只是开始。",
]
NOTE_MARKER = re.compile(r"^\s*##\s*构师备注", re.MULTILINE)
FRONTMATTER = re.compile(r"^\s*---\s*$", re.MULTILINE)
DOC_MIN_WORDS = 500
CHAPTER_MIN_WORDS = 3500
DIALOGUE_CHARS = "“”‘’「」『』"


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


def check_file(path: Path, min_words_override=None):
    issues = []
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
        issues.append(f"字数不足: {word_count} 字 (<{min_words} {mode}线)")
    if is_doc:
        return issues, None

    for i, line in enumerate(body_text.split("\n"), 1):
        for pattern, tag in COMPILED:
            if pattern.search(line):
                issues.append(f"L{i}: 命中[{tag}] -> {line.strip()[:50]}")

    body = prose_body(body_text)
    if body:
        opening = re.sub(r"\s", "", body)[:300]
        for marker in OPENING_SUMMARY:
            if marker in opening:
                issues.append(f"章首总述标记[{marker}]:前300字应先落动作/对白/感官细节")
                break
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
        last_para = re.sub(r"\s", "", paragraphs[-1]) if paragraphs else ""
        for marker in ENDING_SUMMARY:
            if marker in last_para:
                issues.append(f"章末总结标记[{marker}]:应落在画面/台词/未完成动作")
                break
    return issues, metrics_for(body)


def main():
    parser = argparse.ArgumentParser(description="novel-craft 章节检查:字数/禁词/转述词/章首章末结构")
    parser.add_argument("target", help="章节文件.md 或目录")
    parser.add_argument("--min-words", type=int, default=None,
                        help="本章成章字数线(取状态 chapter_min_words;默认 3500,文档模式 500)")
    args = parser.parse_args()

    target = Path(args.target)
    if not target.exists():
        print(f"路径不存在: {target}")
        sys.exit(2)
    files = sorted(target.rglob("*.md")) if target.is_dir() else [target]

    total_issues = 0
    for f in files:
        issues, metrics = check_file(f, args.min_words)
        if metrics:
            print(f"指标[{f.name}]: 段落={metrics['paragraphs']} 对白段={metrics['dialogue_paragraphs']} "
                  f"句子={metrics['sentence_count']} 句均长={metrics['avg_sentence_len']} 句长标准差={metrics['sentence_len_sd']}")
        if issues:
            total_issues += len(issues)
            print(f"\n=== {f} ===")
            for issue in issues:
                print(f"  ⚠ {issue}")
        else:
            print(f"✓ {f} 通过")

    if total_issues:
        print(f"\n共 {total_issues} 个问题,需修复")
        sys.exit(1)
    print("\n全部通过")


if __name__ == "__main__":
    main()
