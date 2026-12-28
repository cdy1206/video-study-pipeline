# Video Study Pipeline · 知识重建

从视频、课件和笔记中提取带出处的材料，补足理解所需的前提，按知识关系重新组织成可独立阅读的讲义。

[知识重建入口](technical-learning-notes-router/SKILL.md) · [视频采集](video-study-pipeline/references/source-acquisition.md) · [工作流程](technical-learning-notes-router/references/workflow.md) · [MIT 许可](LICENSE)

## 工作方式

| 阶段 | 处理内容 | 可复核的结果 |
|---|---|---|
| 提取 | 分别读取视频、截图、文稿和演示文档 | 保留时间、物理页、段落或图像位置 |
| 核对 | 检查字幕覆盖、识别错误、异议与版本差异 | 分清材料缺失和讲解省略 |
| 判断 | 针对读者基础选择前移、解释、推导或核实 | [补充依据与边界](technical-learning-notes-router/references/editorial-review.md) |
| 提纲 | 写清各节如何衔接、读者得到什么，以及图表要说明的差异 | [章节组织和讲解](technical-learning-notes-router/references/knowledge-reconstruction.md) |
| 重建 | 组织章节、推理过程、图表和可复现的操作 | 一份正文与关联素材 |
| 验收 | 核对证据，顺读段落，检查版面和链接 | [成稿检查](technical-learning-notes-router/references/quality-checklist.md) |
| 交付 | 从同一份正文导出需要的格式 | 默认提供离线 HTML 和打印 PDF |

这是一套供智能体执行的 Skill。模型负责看图、查证、讲解、选图与通读。脚本负责文件解析、来源定位、结构检查和本地渲染。单独运行提取器不会自动生成完整文章。

## 安装

将仓库中的两个 Skill 目录一起装到同一技能根目录。已安装旧版时先保留本地定制，再同步更新两个目录。旧的视频入口继续支持字幕、回看和演示。

```sh
git clone https://github.com/cdy1206/video-study-pipeline.git
cd video-study-pipeline
mkdir -p "$HOME/.codex/skills"
cp -R technical-learning-notes-router video-study-pipeline "$HOME/.codex/skills/"
```

使用 Python 3.11 环境准备本地工具。让智能体使用能找到这些依赖的 Python 与 PATH。

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 -m playwright install chromium
```

| 所需能力 | 额外依赖 |
|---|---|
| 本地 HTML、PDF 和飞书预备稿 | Pandoc 3，Chromium，支持正文语言的字体 |
| Office 文档与幻灯片 | LibreOffice，命令 `soffice` |
| 图片文字识别 | macOS Swift 与 Vision，或安装中文语言包的 Tesseract。可直接人工核图 |
| 在线视频与音频 | yt-dlp、FFmpeg、ffprobe。无可用字幕时还需已配置的转写工具。内置适配可调用本地 OpenAI Whisper CLI 与已缓存的模型 |
| 飞书 | 转换 SVG 需要 rsvg-convert。实际创建或更新文档需要授权的飞书工具 |
| 视频回看与演示 | [专用渲染流程](video-study-pipeline/SKILL.md)中的工具及可用媒体 |

## 使用

在支持 Skill 的智能体里选择 `technical-learning-notes-router`，提供材料并说明读者、范围与交付格式。可以使用本地文件夹、多份资料、哔哩哔哩或 YouTube 单视频链接。只需要时间定位或播放器时可使用 `video-study-pipeline`。

- **输入与核实**　多份材料保留各自定位。对扫描页、长图和字幕空档回查原件。受限内容或缺失媒体会影响可交付范围。
- **补充范围**　按需解释是默认行为。可限定只据原文，或允许对关键机制做外部核实。外部资料单独标明来源。
- **插图**　按[讲解目的与布局](technical-learning-notes-router/references/figures.md)筛选，使用本人有权使用的原图或本地素材库。仓库仅含分类和工具。
- **格式**　支持单独选择 HTML、PDF、带附件的 Markdown、飞书文档，以及按需制作的回看或演示。飞书导出器只生成本地预备稿，发布和读回是单独步骤。

## 工作目录与检查

[工作目录协议](technical-learning-notes-router/references/workflow.md)说明了采集、写稿、检查和导出的命令。`workflow.json` 关联来源、读者问题、补充决定、衔接理由与成品版本。成稿结构由 [JSON Schema](technical-learning-notes-router/assets/workflow.schema.json) 校验。完整新讲义先核对提纲，再起草正文。已有工作记录仍可按原流程导出。

1. 完成采集并核对证据，在工作记录中逐章、逐节填写 `plan`。用 `join` 说明各节关系，用 `result` 写明本节所得，`visuals` 记录可在图表中定位的文字或图片路径。
2. 在正文创建前执行 `python3 technical-learning-notes-router/scripts/review.py "$job" --outline`。`job` 指向仓库外的工作目录。`outline.json` 保留初次和当前提纲。调整计划后重新检查。
3. 完成底稿和通读记录，再执行 `python3 technical-learning-notes-router/scripts/review.py "$job"`。新讲义的导出器会复查标题顺序、提纲覆盖、图表定位、总结和附件。是否讲清知识关系、是否遗漏重要差异仍需逐段核读。

阅读版使用小标题、分段、对比表和总结。原始定位保存在工作目录，外部补充的论据在正文中就近说明。局部编辑、纯格式转换和回看资料按任务要求处理。

```sh
python3 video-study-pipeline/scripts/acquire_video.py --doctor --output ./work/doctor
python3 -m unittest discover -s video-study-pipeline/scripts -p 'test_acquire_video.py'
```

环境检查不登录平台。视频采集优先尝试匿名访问，浏览器登录态只在明确授权后使用。工作目录请放在仓库之外。提交前检查暂存清单，避免上传原始资料、凭据、下载报告、个人路径与生成的讲义。
