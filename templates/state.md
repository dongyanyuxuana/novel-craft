# 状态.md · 机器状态(唯一进度真相)

复制到项目 `设定/状态.md` 后逐项填写。`check-state.py` 只认下面 yaml 块里的字段。

```yaml
book: 待填书名
stage: interview
current_chapter: 0
chapter_count_done: 0
chapter_min_words: 3500
audit_every_n_chapters: 10
foreshadow_overdue_chapters: 5
max_review_rounds: 2
last_audit_chapter: 0
review_rounds_this_chapter: 0
issues_open: 0
awaiting_author_decision: false
author_decision: ""
author_decision_round: 0
gates:
  interview_done: false
  setup_done: false
  chapter_structure_done: false
  memory_read_done: false
  draft_done: false
  script_pass: false
  reviewer_pass: false
  memory_writeback_done: false
```

字段说明:
- `stage` ∈ interview|setup|writing|revision|release,只前进不回退。
- `chapter_min_words` 建项目时按书定死(默认 3500),check-chapter.py 按此校验。
- `gates` 每项只能在产物真实存在且通过对应验收后由主控置 true;置 true 而产物缺失/不合规,check-state.py 非零退出。
- `issues_open` 必须等于 `设定/记忆/issues.md` 中状态为未解决的行数。
- `review_rounds_this_chapter` = 本章已失败的返工轮次数:初审失败=0,第 1 轮返工后复审失败=1,第 2 轮失败=2;必须与审查表 `返工轮次` 一致。达到 `max_review_rounds` 仍未通过时置 `awaiting_author_decision: true` 交作者裁决(定稿被拦),作者裁决后置 false 并写 `author_decision`(只能 `rework`|waive_to_warning)+ `author_decision_round`(裁决发生时的轮次);`rework` 只授权再返一轮,`waive_to_warning` 须审查官修订审查表必改清零后才放行。
- 新章开始时:current_chapter+1,review_rounds_this_chapter=0,awaiting_author_decision=false,author_decision="",author_decision_round=0,本章相关 gates 复位 false。
