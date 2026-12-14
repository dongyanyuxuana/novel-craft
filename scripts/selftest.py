#!/usr/bin/env python3
# novel-craft 机器规则自检:在临时目录合成项目,跑通/跑坏两条全路径并断言门禁行为。
#
# 用法: python scripts/selftest.py
# 覆盖:
#   A. 上轮 3 个干跑 bug 回归(定稿后草稿移入正文、审计报告命名、伏笔逾期以已定稿章计)
#   B. 章首/章末标记分级与审查表带理由豁免(易误报降警告/可豁免,真总述/总结硬拦)
#   C. check-state 复跑 check-chapter 时透传 --review-file(豁免端到端生效)
#   D. 10 章审计全路径(到期无报告拦截、报告命名、报告落盘须同步 last_audit_chapter、
#      issues 未清零拦截发布)
#   E. 2 轮返工全路径(达上限升级作者裁决、裁决前禁止定稿、rework 授权再返一轮、
#      waive_to_warning 降级登记后放行;含无裁决超限通过的反例)
#
# 说明:合成项目把 chapter_min_words 设为 300,这是「成章线按书定」的正常用法
# (模板默认 3500 不变,自检不断言改默认值)。正文为程序生成的无害填充句,
# 只验证门禁,不作创作质量样本。
import copy
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CHECK_STATE = REPO / "scripts" / "check-state.py"
CHECK_CHAPTER = REPO / "scripts" / "check-chapter.py"
MIN_WORDS = 300

RESULTS = []


def record(name, ok, detail=""):
    RESULTS.append((name, ok, detail))
    mark = "PASS" if ok else "FAIL"
    print(f"[{mark}] {name}" + (f" :: {detail}" if detail and not ok else ""))


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def run_state(root):
    return run([sys.executable, str(CHECK_STATE), str(root)])


def run_chapter(path, min_words=200, review=None):
    cmd = [sys.executable, str(CHECK_CHAPTER), str(path), "--min-words", str(min_words)]
    if review is not None:
        cmd += ["--review-file", str(review)]
    return run(cmd)


def expect_state(name, root, want_exit0, *needles):
    r = run_state(root)
    out = r.stdout + r.stderr
    ok = (r.returncode == 0) if want_exit0 else (r.returncode != 0)
    for needle in needles:
        ok = ok and (needle in out)
    record(name, ok, f"exit={r.returncode} out={out[:600]}")
    return r


def expect_chapter(name, path, want_exit0, *needles, min_words=200, review=None):
    r = run_chapter(path, min_words=min_words, review=review)
    out = r.stdout + r.stderr
    ok = (r.returncode == 0) if want_exit0 else (r.returncode != 0)
    for needle in needles:
        ok = ok and (needle in out)
    record(name, ok, f"exit={r.returncode} out={out[:600]}")
    return r


def write(root, rel, text):
    p = Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def chapter_text(n, first=None, last=None, middles=12):
    if first is None:
        first = f"雨点敲在档案室的铁皮窗上,林晚把第{n}章的旧账推到墙边,袖口沾了一层灰。"
    paras = [first]
    for i in range(middles):
        paras.append(
            f"林晚在库房里核对第{i + 1}号封皮,纸页潮软边角起毛,她逐一摸过编号,缺页处系上红绳摆到木架上。"
        )
    if middles >= 4:
        paras[4] = "“这一格的账还没对完。”赵衡站在门边,手搭在湿账册上没有松开。"
    if last is None:
        last = "她把最后一捆封皮按编号码齐,指尖还按在红绳结上,窗外的雨声密了几分。"
    paras.append(last)
    return "\n\n".join(paras) + "\n"


def default_state():
    return {
        "book": "自检合成书《雨声》",
        "stage": "writing",
        "current_chapter": 1,
        "chapter_count_done": 0,
        "chapter_min_words": MIN_WORDS,
        "audit_every_n_chapters": 10,
        "foreshadow_overdue_chapters": 5,
        "max_review_rounds": 2,
        "last_audit_chapter": 0,
        "review_rounds_this_chapter": 0,
        "issues_open": 0,
        "awaiting_author_decision": False,
        "author_decision": "",
        "author_decision_round": 0,
        "gates": {
            "interview_done": True,
            "setup_done": True,
            "chapter_structure_done": False,
            "memory_read_done": False,
            "draft_done": False,
            "script_pass": False,
            "reviewer_pass": False,
            "memory_writeback_done": False,
        },
    }


def render_state(sd):
    lines = ["# 状态.md · 自检合成项目", "", "```yaml"]
    for key, val in sd.items():
        if key == "gates":
            continue
        if isinstance(val, bool):
            val = "true" if val else "false"
        elif isinstance(val, str) and val == "":
            val = '""'
        lines.append(f"{key}: {val}")
    lines.append("gates:")
    for key, val in sd["gates"].items():
        lines.append(f"  {key}: {'true' if val else 'false'}")
    lines.append("```")
    lines.append("")
    return "\n".join(lines)


def save_state(root, sd):
    write(root, "设定/状态.md", render_state(sd))


def make_base(root):
    root = Path(root)
    for d in ("设定/章节结构", "设定/记忆", "草稿", "正文", "审查"):
        (root / d).mkdir(parents=True, exist_ok=True)
    write(root, "设定/项目档案.md", f"""# 项目档案(自检合成)
- 题材类型: 都市悬疑(合成自检)
- 主角: 林晚,社区档案员
- 核心冲突: 林晚查铁盒来历,赵衡拦阻
- 世界观: 老城区档案馆重开
- 视角: 第三人称限知
- 基调: 克制悬疑
- 受众尺度: 全年龄
- 章节规模: 预计12章(合成)
- 写作风格: 短句动作与对白交替
- 成章字数线 chapter_min_words: {MIN_WORDS}
""")
    write(root, "设定/风格指南.md", """# 风格指南(自检合成)
## 范文片段
雨水沿着铁皮窗的缝往下爬,水线爬到一半便断在锈斑上。林晚把掌心贴在冰凉的封皮上数编号,数到十三停住,指甲抠进纸缝里把粘住的旧页掀开一道口。
""")
    write(root, "设定/世界观.md", "# 世界观(合成)\n- 档案馆封闭九年后重开。\n")
    write(root, "设定/角色总谱.md", "# 角色总谱(合成)\n## 林晚\n- 社区档案员。\n")
    write(root, "设定/大纲.md", "# 大纲(合成)\n- 第1章 雨夜清点旧账。\n")
    for name in ("story-bible.md", "character-arcs.md", "plot-timeline.md",
                 "foreshadowing.md", "payoff-ledger.md", "canon.md", "issues.md"):
        src = REPO / "templates" / "memory" / name
        dst = root / "设定" / "记忆" / name
        if src.is_file():
            shutil.copyfile(src, dst)
        else:
            write(root, f"设定/记忆/{name}", f"# {name}\n")
    return root


def structure_text(n, ending_note="门外脚步停住,手按在盒扣上"):
    return f"""# 第{n:03d}章_结构 · 合成章

- 本章目标: 林晚清点旧账发现铁盒
- 在场人物: 林晚、赵衡
- 视角: 第三人称限知(林晚)
- 时间线位置: 入秋雨季第三周
- 敏感场景: 否
- 要回收伏笔: 无
- 要埋伏笔: 铁盒照片(计划第3章回收)
- 爽点落点: 林晚顶回赵衡拦阻
- 章末落点: {ending_note}

## 场景节拍表

| 场次 | 地点 | 在场 | 视角 | 目标 | 阻力 | 转折 | 落点 |
|---|---|---|---|---|---|---|---|
| 1 | 旧账库房 | 林晚 | 林晚 | 清点旧账 | 封皮受潮缺页 | 摸到不入册铁盒 | 把铁盒拖到灯下 |
| 2 | 库房门口 | 林晚、赵衡 | 林晚 | 问铁盒来历 | 赵衡拦阻 | 扣缝露出照片边角 | 手按在盒扣上 |
"""


def reading_text(n):
    return f"""# 读取包 · 第{n:03d}章(合成)

## 上一章末状态
- 林晚在旧账库房。

## 相关伏笔
- 铁盒照片待收。

## 相关 canon
- 乙排三号铁盒在册外。

## 时间线位置
- 入秋雨季第三周。
"""


def writeback_text(n):
    return f"""# 回写包 · 第{n:03d}章

```yaml
chapter: {n}
summary_150: 林晚雨夜清点旧账发现铁盒,赵衡拦阻,门外脚步停住。
end_states:
  - 林晚: 库房里,手按在铁盒扣上
timeline_advance: 入秋雨季第三周夜里
foreshadow_new:
  - 铁盒照片
foreshadow_paid:
  - 无
payoff_new:
  - 无
payoff_paid:
  - 无
canon_new:
  - 铁盒在册外
issues_new:
  - 无
```
"""


def review_text(n, must=0, warn=0, rounds=0, conclusion="通过",
                waiver_open="无", waiver_end="无"):
    return f"""# 审查表 · 第{n:03d}章(自检合成)

必改未处理: {must}
警告未处理: {warn}
返工轮次: {rounds}
结论: {conclusion}
豁免章首: {waiver_open}
豁免章末: {waiver_end}
"""


def all_gates(sd):
    for key in sd["gates"]:
        sd["gates"][key] = True
    return sd


def finalize_chapter(root, n, text=None):
    write(root, f"设定/章节结构/第{n:03d}章_结构.md", structure_text(n))
    write(root, f"草稿/第{n:03d}章_读取包.md", reading_text(n))
    write(root, f"正文/第{n:03d}章_合成章.md", text or chapter_text(n))
    write(root, f"审查/第{n:03d}章_审查表.md", review_text(n))
    write(root, f"草稿/第{n:03d}章_回写包.md", writeback_text(n))


def start_chapter(root, n, text=None, ending_note="门外脚步停住,手按在盒扣上"):
    write(root, f"设定/章节结构/第{n:03d}章_结构.md", structure_text(n, ending_note))
    write(root, f"草稿/第{n:03d}章_读取包.md", reading_text(n))
    return write(root, f"草稿/第{n:03d}章_合成章.md", text or chapter_text(n))


def set_chapter_gates(sd, structure=True, reading=True, draft=True, script=True,
                      reviewer=False, writeback=False):
    sd["gates"].update({
        "chapter_structure_done": structure,
        "memory_read_done": reading,
        "draft_done": draft,
        "script_pass": script,
        "reviewer_pass": reviewer,
        "memory_writeback_done": writeback,
    })
    return sd


def test_previous_bugs(tmp):
    # A1/Bug1: 定稿后草稿移入正文,草稿区无正文文件,draft_done 不误判缺失。
    root = make_base(tmp / "prev1")
    finalize_chapter(root, 1)
    sd = all_gates(default_state())
    sd["chapter_count_done"] = 1
    save_state(root, sd)
    expect_state("A1 定稿移入正文后全门通过(上轮bug1)", root, True, "✓ check-state 通过")

    # A2 反例:正文与草稿都缺当章文件时仍拦截。
    root2 = make_base(tmp / "prev2")
    finalize_chapter(root2, 1)
    (root2 / "正文" / "第001章_合成章.md").unlink()
    save_state(root2, sd)
    expect_state("A2 当章正文草稿皆缺时拦截", root2, False, "草稿/正文 中均无第1章文件")

    # A4/Bug3: 伏笔逾期以已定稿章数计。计划第3章回收、上限5:
    # 写第9章时已定稿8章,差5 不逾期(旧逻辑按当前章9计差6误报自锁);
    # 到第10章已定稿9章仍未收,差6 逾期拦截。
    fs_rows = ("# 伏笔台账\n\n| 伏笔 | 类型 | 埋设章 | 该回收章 | 状态(已埋/待收/已收) |\n"
               "|---|---|---|---|---|\n| 铁盒照片 | 物件 | 第1章 | 第3章 | 待收 |\n")
    root3 = make_base(tmp / "prev3")
    for n in range(1, 9):
        finalize_chapter(root3, n)
    start_chapter(root3, 9)
    write(root3, "设定/记忆/foreshadowing.md", fs_rows)
    sd3 = default_state()
    sd3.update({"current_chapter": 9, "chapter_count_done": 8})
    set_chapter_gates(sd3)
    save_state(root3, sd3)
    expect_state("A3 写第9章时逾期按已定稿8章计不自锁(上轮bug3)", root3, True, "✓ check-state 通过")

    start_chapter(root3, 10)
    for f in (root3 / "草稿").glob("第009章_合成章.md"):
        f.unlink()
    sd3.update({"current_chapter": 10, "chapter_count_done": 9})
    save_state(root3, sd3)
    expect_state("A4 定稿9章仍未收逾期拦截", root3, False, "伏笔逾期", "已定稿9章仍未收")


def test_grading_and_waiver(tmp):
    d = tmp / "grade"
    d.mkdir(parents=True, exist_ok=True)

    def case_file(name, text):
        return write(d, name, text)

    def review_file(name, open_reason="无", end_reason="无"):
        return write(d, name, review_text(1, waiver_open=open_reason, waiver_end=end_reason))

    # B1 对白开场+对白内标记:降警告;带理由豁免后打印豁免。
    f1 = case_file("b1.md", chapter_text(1, first="“总的来说,这盒子今晚不能开。”赵衡把灯推到桌边,声音压得很低。"))
    expect_chapter("B1a 对白内标记降警告放行", f1, True, "章首警告标记[总的来说]")
    r1 = review_file("r1.md", open_reason="标记在赵衡对白内属人物台词非叙述总述")
    expect_chapter("B1b 有理由豁免打印留痕", f1, True, "结构豁免[章首标记:总的来说]", review=r1)

    # B2 软标记章末钩子:警告;带理由豁免通过。
    f2 = case_file("b2.md", chapter_text(1, last="这只是开始。"))
    expect_chapter("B2a 软标记章末钩子降警告", f2, True, "章末警告标记[这只是开始。]")
    r2 = review_file("r2.md", end_reason="章末孤行为场景钩子非情节总结句")
    expect_chapter("B2b 章末有理由豁免", f2, True, "结构豁免[章末标记:这只是开始。]", review=r2)

    # B3 真章首总述:硬失败;无审查/理由「无」/空理由均不豁免。
    f3 = case_file("b3.md", chapter_text(1, first="本章主要讲述林晚发现铁盒并在库房里对上外公留下的旧账编号。"))
    expect_chapter("B3a 真章首总述硬拦截(无审查记录)", f3, False, "章首硬失败标记[本章主要讲述]")
    r3 = review_file("r3.md", open_reason="无")
    expect_chapter("B3b 豁免理由为无不豁免", f3, False, "章首硬失败标记[本章主要讲述]", review=r3)
    r3b = write(d, "r3b.md", "# 审查表\n\n豁免章首: \n豁免章末: 无\n")
    expect_chapter("B3c 豁免理由为空不豁免", f3, False, "章首硬失败标记[本章主要讲述]", review=r3b)

    # B4 真章末总结:末句硬标记硬拦截;无效理由不放行。
    f4 = case_file("b4.md", chapter_text(1, last="总而言之,这一夜把铁盒的来历彻底说清了。"))
    expect_chapter("B4a 真章末总结硬拦截", f4, False, "章末硬失败标记[总而言之]")
    expect_chapter("B4b 章末无效理由不豁免", f4, False, "章末硬失败标记[总而言之]", review=r3)

    # B5 豁免不覆盖禁词。
    f5 = case_file("b5.md", chapter_text(1))
    f5.write_text(f5.read_text(encoding="utf-8").replace(
        "林晚在库房里核对第1号封皮", "林晚把账册合上,然后抬起头核对第1号封皮", 1), encoding="utf-8")
    expect_chapter("B5 带豁免仍不放行禁词", f5, False, "禁词0(然后)", review=r1)

    # B6 硬标记在章末对白内:警告,可豁免。
    f6 = case_file("b6.md", chapter_text(1, last="赵衡退到门边,压低声音说:“总而言之,你今晚别碰这只盒子。”"))
    expect_chapter("B6a 章末对白内标记降警告", f6, True, "章末警告标记[总而言之]")
    expect_chapter("B6b 章末对白标记有理由豁免", f6, True, "结构豁免[章末标记:总而言之]", review=r2)

    # B7 软标记在具体动作之后出现:警告。
    f7 = case_file("b7.md", chapter_text(1, first="林晚推开库房门,雨点顺着袖口往下滴,她把受潮封皮逐捆推齐。故事发生在档案馆封闭多年后的雨夜。"))
    expect_chapter("B7 具体动作后软标记降警告", f7, True, "章首警告标记[故事发生在]")

    # B8 硬元叙述标记即使在具体动作后仍硬失败(具体开场不洗白「本章主要讲述」)。
    f8 = case_file("b8.md", chapter_text(1, first="林晚推开库房门,雨点顺着袖口往下滴,她把受潮封皮逐捆推齐。本章主要讲述林晚查铁盒的经过。"))
    expect_chapter("B8 硬元叙述标记动作后仍拦截", f8, False, "章首硬失败标记[本章主要讲述]")

    # B9 硬标记不在章末末句(其后已有场景句):警告。
    f9 = case_file("b9.md", chapter_text(1, last="总而言之这句话是赵衡写在值班簿最后一页的原话。他写完合上簿子,推门走进雨里。"))
    expect_chapter("B9 硬标记非末句降警告", f9, True, "章末警告标记[总而言之]")

    # B11 多标记不得互相掩盖:软标记在前、硬元叙述标记在后(同段300字内)仍硬失败。
    f11 = case_file("b11.md", chapter_text(1, first="很久以前的雨夜,林晚推开库房门。本章主要讲述她查铁盒的经过。"))
    expect_chapter("B11 软标记不掩盖后置硬标记", f11, False, "章首硬失败标记[本章主要讲述]")

    # B12 章末软钩子在前、硬总结在末句:仍硬失败。
    f12 = case_file("b12.md", chapter_text(1, last="这只是开始。\n\n总而言之,这一夜把来历彻底说清了。"))
    expect_chapter("B12 软钩子不掩盖末句硬总结", f12, False, "章末硬失败标记[总而言之]")

    # B13 同一标记词第二次以叙述出现:对白内首次出现不能掩盖后续叙述命中。
    f13 = case_file("b13.md", chapter_text(1, first="“总的来说先关门。”赵衡说完反手落锁。总的来说,这一章查的是铁盒的来历。"))
    expect_chapter("B13 对白内首次命中不掩盖后续叙述命中", f13, False, "章首硬失败标记[总的来说]")

    # B13b 对白开场首句对白区内的归属句标记:降警告(开场豁免只覆盖这一区)。
    f13b = case_file("b13b.md", chapter_text(1, first="“先把门关上。”赵衡说,总的来说这间库房今晚得查清。"))
    expect_chapter("B13b 对白开场首句区标记降警告", f13b, True, "章首警告标记[总的来说]")

    # B10 硬标记只在中段:不触发章末判定。
    text10 = chapter_text(1)
    paras = text10.split("\n\n")
    paras[3] = "值班簿最后一页写着总而言之这一夜账目对清,林晚把簿页压平继续核对编号。"
    f10 = case_file("b10.md", "\n\n".join(paras))
    r10 = run_chapter(f10)
    record("B10 中段标记不判章末", r10.returncode == 0 and "章末" not in (r10.stdout + r10.stderr),
           f"exit={r10.returncode} out={(r10.stdout + r10.stderr)[:400]}")


def test_state_waiver_integration(tmp):
    root = make_base(tmp / "waive_state")
    text = chapter_text(1, last="守夜人的值班簿在最后一页写着总而言之这一夜的账目全部对清。")
    draft = start_chapter(root, 1, text=text, ending_note="落在值班簿文内引文原句(结构已交代)")
    sd = default_state()
    set_chapter_gates(sd, script=True)
    save_state(root, sd)
    # 无审查记录:script_pass 复跑硬失败,状态门拦截。
    expect_state("C1 无豁免记录时硬标记被状态门拦", root, False, "复跑 check-chapter.py 非零退出")
    # 审查官在审查表写明文内文本依据:复跑透传 --review-file 后通过。
    write(root, "审查/第001章_审查表.md",
          review_text(1, must=1, rounds=0, conclusion="不通过",
                      waiver_end="章末标记为值班簿文内原句,结构文档已交代非叙述者总结"))
    expect_state("C2 带理由豁免经状态门透传放行", root, True, "✓ check-state 通过")
    expect_chapter("C3 直跑章节+审查表打印豁免", draft, True, "结构豁免[章末标记:总而言之]",
                   min_words=MIN_WORDS, review=root / "审查" / "第001章_审查表.md")


def build_ten_chapter_project(root):
    make_base(root)
    for n in range(1, 11):
        finalize_chapter(root, n)
    write(root, "设定/记忆/foreshadowing.md",
          "# 伏笔台账\n\n| 伏笔 | 类型 | 埋设章 | 该回收章 | 状态(已埋/待收/已收) |\n"
          "|---|---|---|---|---|\n| 河道旧图 | 物件 | 第2章 | 第12章 | 待收 |\n")
    sd = all_gates(default_state())
    sd.update({"current_chapter": 10, "chapter_count_done": 10, "last_audit_chapter": 0})
    save_state(root, sd)
    return sd


def set_issue_row(root, unresolved=True):
    p = root / "设定" / "记忆" / "issues.md"
    text = p.read_text(encoding="utf-8")
    row = "| 9 | 合成未决问题待核对 | 剧情矛盾 | 第10章 | 修订时核对 | " + ("未解决" if unresolved else "已处理") + " |\n"
    if "| 9 | 合成未决问题" not in text:
        text = text.replace("| 2 | (例)", row + "| 2 | (例)", 1)
    else:
        import re as _re
        text = _re.sub(r"\| 9 \| 合成未决问题待核对 \|[^\n]*\n", row, text, count=1)
    p.write_text(text, encoding="utf-8")


def test_ten_chapter_audit(tmp):
    root = tmp / "audit10"
    sd = build_ten_chapter_project(root)
    expect_state("D1 第10章定稿无审计报告拦截", root, False, "一致性审计到期", "里程碑第10章")

    write(root, "审查/审计_第009章.md", "# 审计(错误章号)\n")
    expect_state("D2 章号不符的审计报告不放行(上轮bug2命名)", root, False, "一致性审计到期")
    (root / "审查" / "审计_第009章.md").unlink()

    write(root, "审查/审计_第010章.md", "# 一致性审计 第10章(合成)\n- 七文件对账无矛盾。\n")
    expect_state("D3 报告落盘未同步last_audit仍拦截", root, False, "last_audit_chapter=0 未更新为里程碑 10")
    sd = copy.deepcopy(sd)
    sd["last_audit_chapter"] = 10
    save_state(root, sd)
    expect_state("D4 报告+同步里程碑后放行", root, True, "✓ check-state 通过")

    # 命名变体:审计_第10章.md 同样识别(同步状态前只报未同步,不报到期)。
    root_v = tmp / "audit10_variant"
    shutil.copytree(root, root_v)
    (root_v / "审查" / "审计_第010章.md").rename(root_v / "审查" / "审计_第10章.md")
    sd_v = copy.deepcopy(sd)
    sd_v["last_audit_chapter"] = 0
    save_state(root_v, sd_v)
    expect_state("D5a 第10章命名变体可识别", root_v, False, "未更新为里程碑 10")
    sd_v["last_audit_chapter"] = 10
    save_state(root_v, sd_v)
    expect_state("D5b 变体命名同步后放行", root_v, True, "✓ check-state 通过")

    # 里程碑查找:已定稿11章、上里程碑10的报告应满足,无需第11章报告。
    root_o = tmp / "audit10_overshoot"
    shutil.copytree(root, root_o)
    sd_o = copy.deepcopy(sd)
    sd_o.update({"chapter_count_done": 11, "last_audit_chapter": 0})
    save_state(root_o, sd_o)
    r_o_pre = run_state(root_o)
    out_o_pre = r_o_pre.stdout + r_o_pre.stderr
    record("D6a 超里程碑按里程碑报告识别(不要求第11章报告)",
           r_o_pre.returncode != 0 and "未更新为里程碑 10" in out_o_pre and "一致性审计到期" not in out_o_pre,
           f"exit={r_o_pre.returncode} out={out_o_pre[:500]}")
    sd_o["last_audit_chapter"] = 10
    save_state(root_o, sd_o)
    r_o = run_state(root_o)
    record("D6b 超里程碑同步后审计不再拦截", "一致性审计到期" not in (r_o.stdout + r_o.stderr)
           and "未更新为里程碑" not in (r_o.stdout + r_o.stderr),
           f"exit={r_o.returncode} out={(r_o.stdout + r_o.stderr)[:500]}")

    # issues 未清零拦截发布;清零后放行。
    set_issue_row(root, unresolved=True)
    sd_r = copy.deepcopy(sd)
    sd_r.update({"stage": "release", "issues_open": 1})
    save_state(root, sd_r)
    expect_state("D7 issues未清零拦截发布", root, False, "stage=release 但 issues 未清零(1)")
    set_issue_row(root, unresolved=False)
    sd_r["issues_open"] = 0
    save_state(root, sd_r)
    expect_state("D8 issues清零后发布放行", root, True, "✓ check-state 通过")


def build_rework_project(root):
    make_base(root)
    start_chapter(root, 1)
    sd = default_state()
    set_chapter_gates(sd, script=True)
    save_state(root, sd)
    return sd


def set_review_fail(root, sd, must, rounds):
    write(root, "审查/第001章_审查表.md",
          review_text(1, must=must, warn=0, rounds=rounds, conclusion="不通过"))
    sd["review_rounds_this_chapter"] = rounds
    save_state(root, sd)


def finalize_passing_chapter1(root, sd, rounds):
    draft = root / "草稿" / "第001章_合成章.md"
    text = draft.read_text(encoding="utf-8")
    if draft.is_file():
        draft.unlink()
    write(root, "正文/第001章_合成章.md", text)
    write(root, "草稿/第001章_回写包.md", writeback_text(1))
    sd["chapter_count_done"] = 1
    sd["gates"]["reviewer_pass"] = True
    sd["gates"]["memory_writeback_done"] = True
    sd["gates"]["draft_done"] = True
    sd["review_rounds_this_chapter"] = rounds
    return sd


def test_rework_paths(tmp):
    root = tmp / "rework"
    sd = build_rework_project(root)
    set_review_fail(root, sd, must=2, rounds=0)
    expect_state("E1 初审必改未处理停在本步(状态一致放行中间态)", root, True, "✓ check-state 通过")

    set_review_fail(root, sd, must=1, rounds=1)
    expect_state("E2 第1轮返工仍不过未达上限", root, True, "✓ check-state 通过")

    set_review_fail(root, sd, must=1, rounds=2)
    expect_state("E3 第2轮返工仍不过升级作者裁决", root, False, "返工已达上限(2/2轮)仍未通过", "交作者裁决")

    # 裁决前定稿被拦:草稿直达正文同时触发跳审拦截。
    draft = root / "草稿" / "第001章_合成章.md"
    write(root, "正文/第001章_合成章.md", draft.read_text(encoding="utf-8"))
    expect_state("E4 裁决前直达正文被拦", root, False, "禁止跳过独立审直达正文")
    (root / "正文" / "第001章_合成章.md").unlink()

    sd2 = copy.deepcopy(sd)
    sd2["awaiting_author_decision"] = True
    save_state(root, sd2)
    expect_state("E5 等待作者裁决状态拦截定稿", root, False, "等待作者裁决", "禁止定稿")

    sd_bad = copy.deepcopy(sd2)
    sd_bad["author_decision"] = "rework"
    sd_bad["author_decision_round"] = 2
    save_state(root, sd_bad)
    expect_state("E6 awaiting与已裁决并存不一致拦截", root, False, "author_decision 必须为空")

    # 分支二:waive_to_warning(在等待态副本上走)。
    root_w = tmp / "rework_waive"
    shutil.copytree(root, root_w)
    sd_w = copy.deepcopy(sd2)
    sd_w.update({"awaiting_author_decision": False, "author_decision": "waive_to_warning",
                 "author_decision_round": 2})
    save_state(root_w, sd_w)
    expect_state("W1 裁决降级后审查表未修订仍拦截", root_w, False, "作者已裁决 waive_to_warning", "须修订审查表")
    set_issue_row(root_w, unresolved=True)
    write(root_w, "审查/第001章_审查表.md",
          review_text(1, must=0, warn=0, rounds=2, conclusion="通过") + "\n警告登记: issues #9(合成降级警告)\n")
    sd_w["issues_open"] = 1
    finalize_passing_chapter1(root_w, sd_w, rounds=2)
    save_state(root_w, sd_w)
    expect_state("W2 降级登记清零后放行定稿", root_w, True, "✓ check-state 通过")

    # 分支一:rework 授权再返一轮。
    sd_r = copy.deepcopy(sd2)
    sd_r.update({"awaiting_author_decision": False, "author_decision": "rework",
                 "author_decision_round": 2})
    save_state(root, sd_r)
    expect_state("R1 作者裁决rework后继续返工", root, True, "✓ check-state 通过")

    # 反例:无裁决记录、超上限「通过」不得放行。
    root_n = tmp / "rework_no_decision"
    shutil.copytree(root, root_n)
    sd_n = copy.deepcopy(sd_r)
    sd_n.update({"author_decision": "", "author_decision_round": 0})
    write(root_n, "审查/第001章_审查表.md", review_text(1, must=0, rounds=3, conclusion="通过"))
    finalize_passing_chapter1(root_n, sd_n, rounds=3)
    save_state(root_n, sd_n)
    expect_state("R2 无裁决超2轮通过被拦", root_n, False, "须有作者裁决记录")

    # 再返一轮复审通过(轮次3,凭裁决记录放行)。
    write(root, "审查/第001章_审查表.md", review_text(1, must=0, rounds=3, conclusion="通过"))
    finalize_passing_chapter1(root, sd_r, rounds=3)
    save_state(root, sd_r)
    expect_state("R3 再返一轮复审通过定稿放行", root, True, "✓ check-state 通过")


def test_doc_sanity():
    state_tpl = (REPO / "templates" / "state.md").read_text(encoding="utf-8")
    skill = (REPO / "SKILL.md").read_text(encoding="utf-8")
    reviewer = (REPO / "agents" / "paragraph-reviewer.md").read_text(encoding="utf-8")
    record("F1 状态模板含作者裁决字段且默认字数线仍3500",
           "awaiting_author_decision: false" in state_tpl and "chapter_min_words: 3500" in state_tpl)
    record("F2 SKILL含豁免分级与作者裁决规则",
           "豁免章首" in skill and "awaiting_author_decision=true" in skill)
    record("F3 审查官契约含豁免通道与裁决回流",
           "--review-file" in reviewer and "waive_to_warning" in reviewer)


def main():
    with tempfile.TemporaryDirectory(prefix="novel-craft-selftest-") as td:
        tmp = Path(td)
        test_previous_bugs(tmp)
        test_grading_and_waiver(tmp)
        test_state_waiver_integration(tmp)
        test_ten_chapter_audit(tmp)
        test_rework_paths(tmp)
    test_doc_sanity()
    failed = [r for r in RESULTS if not r[1]]
    print(f"\nSELFTEST {len(RESULTS) - len(failed)}/{len(RESULTS)} passed")
    if failed:
        print("FAILED: " + "; ".join(name for name, _, _ in failed))
        sys.exit(1)


if __name__ == "__main__":
    main()
