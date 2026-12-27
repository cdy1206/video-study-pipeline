---
name: video-study-pipeline
description: B 站、YouTube 和本地视频的学习材料采集、字幕与完整转写、原帧和时间定位，以及带播放、笔记和检索的回看学习包。兼容旧入口，知识重建与交付规则跟随 technical-learning-notes-router。
---

# 视频采集和回看

一般视频、讲稿和多源笔记直接执行[知识重建主流程](../technical-learning-notes-router/SKILL.md)，其[输入和交付](../technical-learning-notes-router/references/workflow.md)调用本目录的[采集器](references/source-acquisition.md)。不要重复采集或写第二份正文。普通视频文章遵循统一默认值，用户指定的格式、材料边界和先后次序优先。只要时间轴、字幕或原帧时止于所选步骤。

## 专用视频学习包

仅在明确请求播放器、原片回看、旧版学习包或演示时采用以下补充步骤。复用已核对的 `deep_note.md`、时间定位和素材，写作与新增插图仍按知识重建主流程。旧版资料中与主流程不同的默认输出、文风、标题和选图偏好只在用户明确指定旧样式时使用。

- 取得视频和字幕时按[采集协议](references/source-acquisition.md)逐项确认访问权限、完整时长、字幕覆盖与画面增量。短预览不等同于完整媒体。按[素材选择](references/visual-asset-selection.md)核对多帧、时间、证据和既有清单。需要旧式底稿字段时参考[底稿协议](references/deep-note-blog-prompt.md)。
- 回看 HTML 按[V3 多模态页面](references/v3-multimodal-html.md)与[V4 内容接口](references/v4-learning-notes.md)组装。沿用本地播放、定位到证据起止时间、清理和原始字幕、搜索、书签、阅读进度和个人笔记。清理后的字幕须覆盖原始语音段。不能取得可播放媒体时交代限制，不能用静态页面冒充回看。
- 专用包按[渲染说明](references/renderer-enrichment.md)准备各格式需要的说明。明确选择完整旧版学习包时保留回看网页与 16:9 演示，指定全部再加入 PDF。指定视频讲义专用 PDF 时读[PDF 系列](references/pdf-output-families.md)。演示保留讲稿、提纲和分镜，必要时用 `scripts/inline_presentation_html.py` 生成可离线打开的单页。
- 检查[质量条件](references/quality-gates.md)和[交付协议](references/output-contract.md)。视频回看包默认放在 `~/Downloads/视频解读/视频编号-标题/`。保留用户认可的项目和历史成品，局部修订后核对来源和受影响的格式。

## Interactive Choice Mode

If the user says anything like "我要自己选", "所有选项让我选", "从头到尾让我选", "解读 + 我要自己选", or "不要替我默认", enter interactive choice mode for that run.

Interactive choice mode rules:

- Do not silently choose defaults. Recommend an option when useful, but wait for the user's answer before continuing past that checkpoint.
- Exception: if the user has explicitly pinned a recurring sub-decision with wording such as "以后不要让我选" or "全部都选 X", treat that exact sub-decision as a persistent override and do not ask it again. Record the override in the run-local config/manifest.
- Ask choices in groups at the point they become actionable. Do not ask late-stage rendering choices before source acquisition has revealed subtitles, video stream availability, duration, and asset candidates.
- Persist every answer in `pipeline.config.yaml`, `plan/plan.md`, `asset_manifest.json`, or another run-local decision file so later steps do not rely on chat memory.
- If the user only answers the first group, continue until the next decision boundary, then stop and ask the next group.
- Learn preferences from repeated user choices, but learned preferences are defaults only for normal mode. In interactive choice mode, still ask.

Choice groups:

| Group | When to ask | Decisions |
| --- | --- | --- |
| 1. Output contract | Before heavy work if not explicit | output mode: PDF / HTML / presentation / combinations; one source item per folder; final language |
| 2. Source acquisition | After metadata/subtitle probe | subtitle priority, ASR fallback, whether to download video stream for keyframes, multi-part handling |
| 3. Depth and structure | Before segment analysis | depth level, section granularity, timestamp density, whether to keep dialogue snippets |
| 4. Asset policy | Before asset extraction/generation | keyframe policy, generated diagrams, tables, cover, slide/PDF asset preservation, AI image use |
| 5. Renderer enrichment | Before renderer briefs | key terms, pull quotes, contextual asset placement, per-output visual density, first-section review target |
| 6. PDF renderer | Before PDF build | Article-derived PDF vs DeepNote LaTeX PDF, figure density, appendix/audit section policy |
| 7. Article renderer | Before Beautiful Article planning | article type, theme, width, image mode, cover, first-spread review requirement |
| 8. Presentation renderer | Before presentation build | narration style, pacing, audio, voice, animation density, 16:9 scene treatment |
| 9. Final delivery | Before final export/copy | export exact artifacts, overwrite policy, include asset manifest/review images, open for visual check |
