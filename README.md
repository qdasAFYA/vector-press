# Vector Press 2.0

[下载 Mac 安装包](https://github.com/qdasAFYA/vector-press/releases/download/v2.0.0/VectorPress-2.0-OpenSource.zip) · [版本说明与 SHA-256](https://github.com/qdasAFYA/vector-press/releases/tag/v2.0.0) · [MIT 许可证](LICENSE)

用一张 PNG、JPG 或 WebP 制作可以继续修改的矢量稿。支持在 Codex 对话中用中文下达任务，也可直接用 Mac 终端处理单张或整批图片。

| 图文分层后的矢量稿 | 从 AI 回读的锚点 |
| --- | --- |
| ![中英文九宫格](examples/result.svg) | ![九宫格图形锚点](examples/anchors.svg) |

示例先把九宫格渲染为 PNG，再从像素识别文字并描摹。实测导回 VectorCraft 后得到 19 个图层和 18 条中英文活字，脚本将各条文字与示例原文逐一比对。其他图片的结果取决于分辨率、字体、底色和遮挡程度。

## 1　安装准备

本版面向 **macOS**，已在 Apple 芯片 Mac、Python 3.11 和 VectorCraft CLI 0.26.0 上测试。Windows、Linux 和 Intel Mac 未验证。

1. 从 [VectorCraft 官网](https://getartcraft.com/apps/vectorcraft) 安装包含 `vectorcraft-cli` 的 Mac 版。默认放在“应用程序”。请先打开一次并完成正常的系统验证。
2. 安装 [Python 3.11 或 3.12](https://www.python.org/downloads/macos/)。如果已安装 Homebrew，可以运行 `brew install python@3.11`。
3. 对话调用需要支持本地技能的 [Codex](https://developers.openai.com/codex/skills/)。只用终端时可以跳过 Codex。无需安装 Illustrator，也不用给脚本提供 API Key。

## 2　安装到当前用户

### 方法一　终端一行安装

已装 Git 的用户可在可写目录中执行。命令会下载固定版本 v2.0.0 到当前目录的 `vector-press` 子目录，并运行安装脚本。如果已有同名文件夹，请换一个目录。

```bash
git clone --depth 1 --branch v2.0.0 https://github.com/qdasAFYA/vector-press.git && bash vector-press/install.sh
```

### 方法二　下载 ZIP 安装

下载 [VectorPress-2.0-OpenSource.zip](https://github.com/qdasAFYA/vector-press/releases/download/v2.0.0/VectorPress-2.0-OpenSource.zip)，双击解压。把解压出的 `vector-press` 文件夹放在 Mac 的“下载”目录。打开“终端”粘贴这一行。

```bash
bash "$HOME/Downloads/vector-press/install.sh"
```

也可在完整源码目录里双击 `Install.command`。如果系统阻止运行，先核验下载来源与安装脚本，无需关闭系统安全保护。若使用 Git 克隆或下载的是仓库源码，进入包含 `SKILL.md` 的文件夹后运行 `bash install.sh`。

### 方法三　让 Codex 帮你安装

在能访问本地文件和 GitHub 的 Codex 对话中粘贴下面这段话。

> 请从 https://github.com/qdasAFYA/vector-press 取出 v2.0.0 标签对应的源码，先检查安装脚本。确认 Mac 已有 VectorCraft CLI 和 Python 3.11 或 3.12，再运行包内的 bash install.sh，安装到当前用户的 ~/.agents/skills/vector-press。不要覆盖旧版，完成后运行自检并告诉我结果。

安装脚本会检查是否已有同名技能，创建隔离环境，从 Python 包索引下载依赖，运行一次真实导出和改字测试。出现 `PASS` 和“已安装 Vector Press 2.0”即完成。无需 sudo。若无法写入用户目录，请在本机终端执行。安装目标是当前 Mac 用户下的各项目，不同步到其他设备或网页账户。

| 文件夹 | 用途 |
| --- | --- |
| `~/.agents/skills/vector-press` | Codex 技能、脚本和测试素材 |
| `~/.local/share/vector-press/2.0` | Python 路径、VectorCraft 路径和默认安装的隔离环境 |

## 3　上传图片，直接说你需要的效果

新开 Codex 对话，上传图片。可以说“图片转矢量图”。要明确指定本工具，用 `$vector-press` 开头。找不到时重启 Codex，检查技能列表与目录，确认没有重复安装。

**标志与印花**

> $vector-press 把这张标志做成宽 120 毫米的可编辑 AI。去掉边缘白底，保留内部白色，检查圆角和孔洞。给我 SVG 和 600% 锚点校样。

**带文字的图表**

> $vector-press 把这张图转成宽 300 毫米的 AI，按面板分组，图形和文字分层。中英文保留活字，识别不清的字请列出来。另交转曲 PDF。

**已有矢量稿改字**

> $vector-press 在这份 art.svg 里把标题从 Spring 改为 Summer，其余位置不动。另存新版，核对有没有重叠、漏字和字体替换。

## 4　用自带样图试一次

不需要上传客户图片。复制整段运行。每次会创建一个新的结果目录。

```bash
S="$HOME/.agents/skills/vector-press"
OUT="$HOME/Downloads/VectorPress-demo-$(date +%Y%m%d-%H%M%S)"
bash "$S/run.sh" --demo "$OUT" && open "$OUT/review.html"
```

脚本会核对九宫格的 18 条文字、300 × 210 毫米尺寸、19 层结构、改字和外链。出现 `REVIEW` 时请比对原稿与 `labels.json`。这些数值只适用于随包示例。

## 5　终端处理自己的图片

把这里的 `logo.png` 换成你下载的文件名。每次用新输出目录，脚本不覆盖原图。

```bash
S="$HOME/.agents/skills/vector-press"
bash "$S/run.sh" "$HOME/Downloads/logo.png" --mode logo --white edge --width-mm 120 -o "$HOME/Downloads/logo-v1"
```

| 想做什么 | 可选参数 |
| --- | --- |
| 自动挑选方案 | `--mode auto` |
| 画册、图表、科研插图 | `--mode diagram --ocr on`，规则九宫格可加 `--grid 3x3` |
| 印花和插画 | `--mode art` 或 `--mode detail` |
| 已知 12 次旋转对称的图案 | `--mode pattern --symmetry 12` |
| 黑白轮廓或中心线 | `--mode ink` 或 `--mode center` |
| 包装稿 | `--mode packaging`，切线与折线需另给核准数据 |
| 整批处理 | 将输入换成含多张位图的文件夹，完成后看 `batch.json` |

常用检查命令如下。

```bash
bash "$HOME/.agents/skills/vector-press/run.sh" --version
bash "$HOME/.agents/skills/vector-press/run.sh" --check
bash "$HOME/.agents/skills/vector-press/run.sh" --help
```

## 6　哪些文件可以交付

| 文件 | 打开后看什么 |
| --- | --- |
| `editable.ai`、`editable.vectorcraft` | 可继续编辑的 AI 兼容稿和 VectorCraft 工程 |
| `art.svg`、`outlined.pdf` | 矢量交换稿和文字转曲版。CorelDRAW 用户可尝试导入这两种格式 |
| `review.html`、`preview.png` | 整稿对照和预览 |
| `nodes6.png`、`wire.svg` | 局部放大锚点、整体线框。超大稿可能跳过部分检查 |
| `labels.json`、`report.json`、`inventory.json` | 校对文本、导出检查、对象清单。仅在相应步骤运行后生成 |

AI 由 VectorCraft 以 PDF 兼容形式导出，回读测试也在 VectorCraft 完成。若客户指定 Illustrator 或 CorelDRAW，请在目标软件中实测字体、分层、改字与尺寸。没有原生 CDR 导出。照片渐变、被遮挡的形状和模糊小字通常需要手工修正。印前另核对出血、色彩空间、专色、刀模与打样。

本地转换脚本不主动上传图片。外部软件及对话服务按各自设置处理数据。只使用可信 SVG 与配置，确认有权处理来稿。结果目录可能含原图副本和本地路径，请按需挑选成品分享。

## 7　常见问题

- **找不到 VectorCraft**　检查安装包是否包含 `vectorcraft-cli`。非标准目录可以运行 `VECTORCRAFT_CLI="/实际路径/vectorcraft-cli" bash install.sh`。
- **多个 Python**　进入源码目录运行 `VP_PYTHON="$(command -v python3.11)" bash install.sh`。如果没有匹配的二进制依赖，检查处理器架构、Python 版本与软件源。
- **已配置独立环境**　可用 `VP_PYTHON="/实际路径/bin/python" bash install.sh --offline`。此模式不下载依赖，请预先安装 Pillow、NumPy 和 OpenCV。文字识别推荐 RapidOCR，也可尝试需开发工具的 Apple Vision，或传入校对后的文字清单。自检和演示会实际调用 VectorCraft。
- **提示旧版存在**　安装器不会覆盖同名目录。先确认旧版位置，移到技能目录之外备份，确保同一作用域只有一份。若使用旧版 `~/.codex/skills/vector-press`，请单独检查这个路径。
- **升级或卸载**　退出相关任务后运行下面的命令，将本安装器创建的目录移至独立备份。升级时再从新包运行安装命令。若要回退，应先恢复到原位置再使用 Python 环境。

```bash
backup="$(mktemp -d "$HOME/VectorPress-backup.XXXXXX")" && (
  set -e
  mv "$HOME/.agents/skills/vector-press" "$backup/skill"
  mv "$HOME/.local/share/vector-press/2.0" "$backup/runtime"
  printf '已备份至 %s\n' "$backup"
)
```

## 开源与贡献

源码包的 [LICENSE](LICENSE) 采用 MIT 许可证。允许修改和商用。分发本项目或其重要部分时，请保留版权和许可声明。VectorCraft、第三方 Python 包、OCR 模型和字体各自遵循其许可，未包含在此源码包内。

更多细节见 [参数与改稿](references/recipes.md) 和 [图文复建与验收](references/rebuild.md)。提交改动前请运行 `--check` 和 `--demo`，附上系统版本、命令和脱敏后的结果。请勿提交客户原件、模型、私钥或本地环境。
