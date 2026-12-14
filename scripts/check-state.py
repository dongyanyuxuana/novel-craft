#!/usr/bin/env python3
# novel-craft 状态门禁检查:设定/状态.md 与产物是否一致。
# 用法: python scripts/check-state.py [小说项目根目录]
# 任一门失败:非零退出并列明缺项,主控只能补产物,不许跳步。
import re
import subprocess
import sys
from pathlib import Path

STAGES = {"interview", "setup", "writing", "revision", "release"}
GATES = ["interview_done", "setup_done", "chapter_structure_done", "memory_read_done",
         "draft_done", "script_pass", "reviewer_pass", "memory_writeback_done"]
ARCHIVE_FIELDS = ["题材类型", "主角", "核心冲突", "世界观", "视角", "基调", "受众尺度", "章节规模", "写作风格"]
STRUCTURE_LABELS = ["本章目标", "在场人物", "场景节拍表", "视角", "时间线位置", "敏感场景",
                    "要回收伏笔", "要埋伏笔", "爽点落点", "章末落点"]
SETUP_FILES = ["设定/风格指南.md", "设定/世界观.md", "设定/角色总谱.md", "设定/大纲.md"]
MEMORY_FILES = ["story-bible.md", "character-arcs.md", "plot-timeline.md", "foreshadowing.md",
                "payoff-ledger.md", "canon.md", "issues.md"]
PLACEHOLDERS = {"", "待填", "待定", "未定", "无", "TBD", "xxx", "XXX"}


def read_text(p):
    try:
        return p.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return p.read_text(encoding="gbk")


def parse_state(text):
    m = re.search(r"```yaml\s*\n(.*?)```", text, re.S)
    if not m:
        raise ValueError("设定/状态.md 缺少 yaml 状态块")
    state, gates, in_gates = {}, {}, False
    for line in m.group(1).splitlines():
        if re.match(r"^gates:\s*$", line):
            in_gates = True
            continue
        if in_gates:
            gm = re.match(r"^\s+([\w]+):\s*(.*)$", line)
            if gm:
                v = gm.group(2).strip()
                gates[gm.group(1)] = (v == "true") if v in ("true", "false") else v
                continue
            if line and not line[0].isspace():
                in_gates = False
        km = re.match(r"^([\w]+):\s*(.*)$", line)
        if km:
            v = km.group(2).strip().strip('"').strip("'")
            if re.fullmatch(r"-?\d+", v):
                v = int(v)
            state[km.group(1)] = v
    state["gates"] = gates
    return state


def to_int(state, key, errors, default=None):
    v = state.get(key, default)
    try:
        return int(v)
    except (TypeError, ValueError):
        errors.append(f"状态字段 {key} 不是整数: {v!r}")
        return default if default is not None else 0


def field_nonempty(text, label):
    pat = re.compile(r"^\s*[-*]?\s*" + re.escape(label) + r"\s*[:：]\s*(.*)$")
    for line in text.splitlines():
        mm = pat.match(line)
        if mm:
            val = mm.group(1).strip()
            if val in PLACEHOLDERS or "待填" in val:
                return False
            return True
    return False


def find_chapter(directory, n, must_contain=None, exclude=()):
    if n <= 0 or not directory.is_dir():
        return None
    pat = re.compile(r"^第0*" + str(n) + r"章")
    for f in sorted(directory.glob("*.md")):
        if not pat.match(f.name):
            continue
        if any(x in f.name for x in exclude):
            continue
        if must_contain and must_contain not in f.name:
            continue
        return f
    return None


def count_open_issues(text):
    n = 0
    for line in text.splitlines():
        if not line.startswith("|") or "未解决" not in line or "(例)" in line:
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not cells or cells[0] in ("#", "编号") or set(cells[0]) <= {"-", " "}:
            continue
        n += 1
    return n


def chapter_number(s):
    if s is None:
        return None
    m = re.search(r"第?\s*0*(\d+)\s*章", str(s))
    if m:
        return int(m.group(1))
    m = re.fullmatch(r"\s*(\d+)\s*", str(s))
    return int(m.group(1)) if m else None


def style_sample_ok(text):
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        if re.match(r"^\s*#{1,6}\s*.*范文", line):
            start = i + 1
            break
    if start is None:
        for i, line in enumerate(lines):
            if "范文" in line:
                start = i + 1
                break
    if start is None:
        return False
    body = []
    for line in lines[start:]:
        if re.match(r"^\s*#{1,2}\s+", line):
            break
        body.append(line)
    cleaned = re.sub(r"[\s\-*#>`]", "", "\n".join(body))
    return len(cleaned) >= 30


def beats_ok(text):
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        if "场次" in line or "---" in line:
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        nonempty = [c for c in cells if c and c not in ("待填",)]
        if len(cells) >= 4 and len(nonempty) >= 4:
            return True
    return False


def main():
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
    errors = []
    state_path = root / "设定" / "状态.md"
    if not state_path.is_file():
        print(f"✗ 状态文件不存在: {state_path} (未建项目,只能从访谈开始)")
        sys.exit(1)
    try:
        st = parse_state(read_text(state_path))
    except ValueError as e:
        print(f"✗ 状态解析失败: {e}")
        sys.exit(1)
    gates = st.get("gates", {})

    def g(k):
        return gates.get(k) is True

    for key in GATES:
        if key not in gates:
            errors.append(f"状态 gates 缺字段: {key}")
    stage = str(st.get("stage", ""))
    cur = to_int(st, "current_chapter", errors, 0)
    done = to_int(st, "chapter_count_done", errors, 0)
    min_words = to_int(st, "chapter_min_words", errors, 3500)
    audit_every = to_int(st, "audit_every_n_chapters", errors, 10)
    overdue_limit = to_int(st, "foreshadow_overdue_chapters", errors, 5)
    max_rounds = to_int(st, "max_review_rounds", errors, 2)
    last_audit = to_int(st, "last_audit_chapter", errors, 0)
    rounds = to_int(st, "review_rounds_this_chapter", errors, 0)
    issues_open = to_int(st, "issues_open", errors, 0)

    if stage not in STAGES:
        errors.append(f"stage 非法: {stage!r} (只能是 interview|setup|writing|revision|release)")
    if min_words <= 0:
        errors.append(f"chapter_min_words 必须为正整数: {min_words}")
    if audit_every <= 0:
        errors.append(f"audit_every_n_chapters 必须为正整数: {audit_every}")
    book = str(st.get("book", "")).strip()
    if stage != "interview" and (not book or "待填" in book):
        errors.append("状态 book 未填(访谈阶段后必须写实书名)")
    if stage in ("setup", "writing", "revision", "release") and not g("interview_done"):
        errors.append(f"stage={stage} 但 interview_done=false(不许跳过访谈门)")
    if stage in ("writing", "revision", "release") and not g("setup_done"):
        errors.append(f"stage={stage} 但 setup_done=false(资料未齐不许开写)")

    # 门次序一致性:后门为真时前门必须已过。
    if g("draft_done") and not g("memory_read_done"):
        errors.append("draft_done=true 但 memory_read_done=false(写手必须先读读取包)")
    if g("script_pass") and not g("draft_done"):
        errors.append("script_pass=true 但 draft_done=false")
    if g("reviewer_pass") and not g("script_pass"):
        errors.append("reviewer_pass=true 但 script_pass=false(独立审须在脚本通过后)")
    if g("memory_writeback_done") and not g("reviewer_pass"):
        errors.append("memory_writeback_done=true 但 reviewer_pass=false(不许跳审定稿)")

    if g("interview_done"):
        arc = root / "设定" / "项目档案.md"
        if not arc.is_file():
            errors.append("interview_done=true 但 设定/项目档案.md 不存在")
        else:
            t = read_text(arc)
            for f in ARCHIVE_FIELDS:
                if not field_nonempty(t, f):
                    errors.append(f"项目档案字段为空/缺失/占位: {f}")
            m = re.search(r"(?:成章字数线|chapter_min_words)[^\d\n]{0,12}(\d+)", t)
            if not m:
                errors.append("项目档案缺成章字数线数字(章节规模或成章字数线一行写明,如 3500)")
            elif int(m.group(1)) != min_words:
                errors.append(f"项目档案成章字数线 {m.group(1)} 与状态 chapter_min_words {min_words} 不一致")

    if g("setup_done"):
        for rel in SETUP_FILES:
            if not (root / rel).is_file():
                errors.append(f"setup_done=true 但缺资料文件: {rel}")
        for name in MEMORY_FILES:
            if not (root / "设定" / "记忆" / name).is_file():
                errors.append(f"setup_done=true 但缺记忆文件: 设定/记忆/{name}")
        sg = root / "设定" / "风格指南.md"
        if sg.is_file() and not style_sample_ok(read_text(sg)):
            errors.append("风格指南范文片段缺失或过短(需≥30字正文,无范文不放行资料阶段)")

    draft = find_chapter(root / "草稿", cur, exclude=("读取包", "回写包", "敏感自查")) if cur else None
    final = find_chapter(root / "正文", cur) if cur else None

    if g("chapter_structure_done"):
        sf = find_chapter(root / "设定" / "章节结构", cur, must_contain="结构") if cur else None
        if sf is None:
            errors.append(f"chapter_structure_done=true 但当章结构文档不存在(第{cur}章)")
        else:
            t = read_text(sf)
            for lab in STRUCTURE_LABELS:
                if lab not in t:
                    errors.append(f"章节结构缺项: {lab}")
            if "场景节拍表" in t and not beats_ok(t):
                errors.append("章节结构场景节拍表无有效数据行(至少一场七格非空,不许只留模板空行)")
    if g("memory_read_done"):
        rb = find_chapter(root / "草稿", cur, must_contain="读取包") if cur else None
        if rb is None:
            errors.append(f"memory_read_done=true 但 草稿/第{cur:03d}章_读取包.md 不存在")
    if g("draft_done") and draft is None and final is None:
        errors.append(f"draft_done=true 但 草稿/正文 中均无第{cur}章文件(读取包/回写包不算草稿;定稿后草稿移入正文即以正文为准)")

    if g("script_pass"):
        target = final or draft
        if target is None:
            errors.append("script_pass=true 但当章草稿/正文都不存在")
        else:
            chk = Path(__file__).resolve().with_name("check-chapter.py")
            cmd = [sys.executable, str(chk), str(target), "--min-words", str(min_words)]
            rt_for_script = find_chapter(root / "审查", cur, must_contain="审查表") if cur else None
            if rt_for_script is not None:
                cmd += ["--review-file", str(rt_for_script)]
            r = subprocess.run(cmd, capture_output=True, text=True)
            if r.returncode != 0:
                detail = (r.stdout or r.stderr).strip().replace("\n", " | ")[:300]
                errors.append(f"script_pass=true 但复跑 check-chapter.py 非零退出({target.name}): {detail}")

    if final is not None and cur and not g("reviewer_pass"):
        errors.append(f"正文/ 已有第{cur}章文件但 reviewer_pass=false:禁止跳过独立审直达正文")
    if g("reviewer_pass"):
        rt = find_chapter(root / "审查", cur, must_contain="审查表") if cur else None
        if rt is None:
            errors.append(f"reviewer_pass=true 但 审查/第{cur:03d}章_审查表.md 不存在")
        else:
            t = read_text(rt)
            m = re.search(r"必改未处理\s*[:：]\s*(\d+)", t)
            if not m:
                errors.append("审查表缺机读行: 必改未处理: N")
            elif int(m.group(1)) != 0:
                errors.append(f"必改未处理={m.group(1)} ≠ 0,不许定稿")
            if not re.search(r"结论\s*[:：]\s*通过", t):
                errors.append("审查表结论不是'通过'")

    if g("memory_writeback_done"):
        wb = find_chapter(root / "草稿", cur, must_contain="回写包") if cur else None
        if wb is None:
            errors.append(f"memory_writeback_done=true 但 草稿/第{cur:03d}章_回写包.md 不存在")
        else:
            t = read_text(wb)
            for key in ["chapter", "summary_150", "end_states", "timeline_advance", "foreshadow_new",
                        "foreshadow_paid", "payoff_new", "payoff_paid", "canon_new", "issues_new"]:
                if not re.search(r"(?m)^\s*" + key + r"\s*:", t):
                    errors.append(f"回写包缺字段: {key}")
            if "待填" in t:
                errors.append("回写包仍含'待填'占位,不算已回写")
            cm = re.search(r"(?m)^\s*chapter\s*:\s*(\d+)", t)
            if cm and int(cm.group(1)) != cur:
                errors.append(f"回写包 chapter={cm.group(1)} 与 current_chapter={cur} 不一致")
            sm = re.search(r"(?m)^\s*summary_150\s*:\s*(.+)$", t)
            if sm and len(sm.group(1).strip()) > 150:
                errors.append("回写包 summary_150 超过150字")
        if done < cur:
            errors.append(f"memory_writeback_done=true 但 chapter_count_done({done}) 小于 current_chapter({cur})")

    issues_path = root / "设定" / "记忆" / "issues.md"
    if issues_path.is_file():
        real_open = count_open_issues(read_text(issues_path))
        if issues_open != real_open:
            errors.append(f"issues_open={issues_open} 与 issues.md 未解决行数 {real_open} 不一致")
        if stage == "release" and real_open != 0:
            errors.append(f"stage=release 但 issues 未清零({real_open}),禁止发布")
    elif issues_open != 0:
        errors.append(f"issues_open={issues_open} 但 设定/记忆/issues.md 不存在")

    fs_path = root / "设定" / "记忆" / "foreshadowing.md"
    if fs_path.is_file() and cur:
        for line in read_text(fs_path).splitlines():
            if not line.startswith("|") or "(例)" in line:
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) < 5 or cells[0] in ("伏笔", "#", "编号") or set(cells[0]) <= {"-", " "}:
                continue
            status = cells[-1]
            if "已收" in status or "已兑现" in status or "已回收" in status:
                continue
            planned = chapter_number(cells[3])
            # 以已定稿章数计逾期:正在写回收章时不自锁,定稿后仍未收才拦截下一章。
            if planned is not None and done - planned > overdue_limit:
                errors.append(f"伏笔逾期: {cells[0]}(计划第{planned}章回收,已定稿{done}章仍未收,超 {done - planned} 章,上限 {overdue_limit})")

    if done and audit_every > 0 and done - last_audit >= audit_every:
        milestone = last_audit + audit_every
        audit_dir = root / "审查"
        rep = None
        wanted = set()
        for n_ in (milestone, done):
            wanted.add(f"第{n_}章")
            wanted.add(f"第{n_:03d}章")
        if audit_dir.is_dir():
            for f in sorted(audit_dir.glob("*.md")):
                if "审计" in f.name and any(w in f.name for w in wanted):
                    rep = f
                    break
        if rep is None:
            errors.append(f"一致性审计到期(已定稿 {done} 章,下一里程碑第{milestone}章,last_audit={last_audit},间隔 {audit_every}),先落 审查/审计_第{milestone:03d}章.md 再继续")
        else:
            errors.append(f"审计报告已落盘({rep.name}),但状态 last_audit_chapter={last_audit} 未更新为里程碑 {milestone},更新状态后复跑")

    # 返工轮次与审查表对账(有审查表且含机读轮次时必须一致)。
    rt_any = find_chapter(root / "审查", cur, must_contain="审查表") if cur else None
    if rt_any is not None:
        rm = re.search(r"返工轮次\s*[:：]\s*(\d+)", read_text(rt_any))
        if rm and int(rm.group(1)) != rounds:
            errors.append(f"review_rounds_this_chapter={rounds} 与审查表返工轮次={rm.group(1)} 不一致")

    # 作者裁决状态机:第 max_review_rounds 轮返工审查仍不通过即升级交作者裁决。
    # rounds 计数:初审失败=0,第1轮返工后审查失败=1,第2轮失败=2(=上限)。
    awaiting_raw = st.get("awaiting_author_decision", False)
    awaiting = (awaiting_raw is True) or str(awaiting_raw).strip().lower() == "true"
    decision = str(st.get("author_decision", "") or "").strip()
    decision_round = to_int(st, "author_decision_round", errors, 0)
    if decision not in ("", "rework", "waive_to_warning"):
        errors.append(f"author_decision 非法: {decision!r} (只能是空|rework|waive_to_warning)")
    if awaiting and decision:
        errors.append("awaiting_author_decision=true 时 author_decision 必须为空;裁决后置 awaiting=false 并记录裁决")
    if awaiting and g("reviewer_pass"):
        errors.append("awaiting_author_decision=true 但 reviewer_pass=true,状态不一致")
    if decision and decision_round > rounds:
        errors.append(f"author_decision_round={decision_round} 大于 review_rounds_this_chapter={rounds},裁决轮次不一致")
    if rounds >= max_rounds and not g("reviewer_pass"):
        if awaiting:
            errors.append(f"返工已达上限({rounds}/{max_rounds}轮)仍未通过:等待作者裁决(awaiting_author_decision=true),禁止定稿")
        elif decision == "rework" and decision_round == rounds:
            pass  # 作者已授权额外一轮返工,进行中
        elif decision == "waive_to_warning":
            errors.append("作者已裁决 waive_to_warning:审查官须修订审查表(争议必改降级登记 issues、必改未处理=0、结论通过)后才可置 reviewer_pass=true")
        elif decision == "rework":
            errors.append(f"返工已达上限({rounds}/{max_rounds}轮)且上轮裁决(author_decision_round={decision_round})已消耗:再次交作者裁决(awaiting_author_decision=true),禁止定稿")
        else:
            errors.append(f"返工已达上限({rounds}/{max_rounds}轮)仍未通过:置 awaiting_author_decision=true 交作者裁决,禁止定稿")
    if g("reviewer_pass") and rounds > max_rounds and not awaiting and decision not in ("rework", "waive_to_warning"):
        errors.append(f"返工超上限通过({rounds}>{max_rounds}轮)须有作者裁决记录(author_decision=rework|waive_to_warning)")

    if errors:
        print(f"✗ check-state 未通过({len(errors)} 项,停在当前步,按清单补产物):")
        for e in errors:
            print(f"  - {e}")
        sys.exit(1)
    print(f"✓ check-state 通过(stage={stage}, current_chapter={cur}, chapter_count_done={done}, issues_open={issues_open})")


if __name__ == "__main__":
    main()
