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
- 新章开始时:current_chapter+1,review_rounds_this_chapter=0,本章相关 gates 复位 false。
