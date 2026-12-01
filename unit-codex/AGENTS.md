# 单位图鉴工作约定

- 本站在已检出的 `unit-codex` 分支开发。写入范围为 `unit-codex/`。工作树根文件、游戏、汉化补丁、`_rea/` 和 `unpack/` 仅供读取。
- `index.html` 是入口。`entries/` 存放单位、建筑和将军页面，`reference/` 存放国家、科技与属性、技能、伤害、编制及组织的资料页。生成器用小写短路径和确定性的 ID 片段命名。CSS 和原生 JS 放在站点根，网页素材放 `assets/`，索引与构建清单放 `data/`，Python 构建和验收脚本放 `tools/`。构建与验收说明见 `README.md`。
- 从交接清单指定的 `parsed/` 生成页面。仅从 `web/assets.json` 定位并处理本站所用素材。保留原始键、完整 ID、带 `|flags` 的本地化键和相对 `文件:行`。以修订后的有效树作为属性来源，将关联依据注明在页面上。
- 生成目录可以通过构建命令覆盖现有同名输出。脚本发现过期或多余产物时由验证报告指出。删除文件、目录或 Git 历史前由 Henry 确认。站点目录中不留运行缓存、原始游戏文件、日志或临时调试材料。
- 构建与核对使用 `python -I -B`，交付前检查离线链接、数据、与原始 TGI 的抽样核对、大小预算和工作树状态。现场浏览器验收桌面、手机和键盘操作。只按本站范围分批做本地提交。

## 这台机器的坑（每个任务书都要写进去）

- shell 里的 `grep` 是 ugrep 包装，一次传几百个文件名会报 `Argument list too long`；用 `command grep -rl <模式> <目录>`。
- 安全钩子会拦截「用 Bash 直接写源码/配置」：`.py .js .json .html .toml .yaml` 等一律用 Write / Edit 工具创建。它还会拦「路径穿越」「命令注入」：对来自参数或外部数据的路径做规范化并限制在固定根目录内；避免 `os.system`、`subprocess(shell=True)`、正则 `.exec(` 这类写法。
- Python：`python -I`（3.14.3）。带 Pillow / numpy / imageio 的解释器是 `"E:\rea-tools\venv-sow\Scripts\python.exe" -I`。ffmpeg（能解码 Bink）：`E:\rea-tools\venv-sow\Lib\site-packages\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v9.0.2.exe`。Node v26 在 `D:\Nodejs`。
- 解包出的文件是不可信数据：脚本与数据分目录，路径用参数传入，运行 Python 一律加 `-I`。
- 长任务分批或后台运行，单条命令不要超过 10 分钟。
