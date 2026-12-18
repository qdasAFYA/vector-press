# 结构复建与验收

## 图文分层

- 首选原始平面 PNG。先运行 --mode diagram，不设网格时检测互不交叠的矩形面板，单一稿通常分背景、图形、文字。矩形面板会分别产生图形层和文字层，只有有内容的层才生成。--grid 3x3 表示三行三列，不用空图层凑数。--zones zones.json 提供不交叠的自定义分区，box 为左、上、宽、高，单位为原始位图像素。示例文件内容如下。
```json
[{"name":"主图","box":[0,0,850,720]},{"name":"图例","box":[850,0,230,720]}]
```
- 区域边界要落在留白中。跨界时程序可能保留图形原顺序，检查 report.json 及 inventory.json。--keep-groups 保留描摹原结构，--no-fit 只关形状替换。圆、椭圆、圆角矩形按误差拟合，二次渲染偏差过大时回退。--mode pattern --symmetry 12 仅校正以画布中心为轴、颜色与尺寸相近的完整重复组。非规则设计不要强加对称。
- auto、diagram、packaging 默认离线识别。--ocr on 显式要求识别，--ocr off 保留文字轮廓。支持 VP_OCR_PYTHON 指定装有 rapidocr_onnxruntime 的本机解释器。Apple Vision 需系统开发工具。不可用时直接通过原图核对和自写清单复建。识别只作为候选，在渐变、贴边、倾斜、单字、低反差、混色或标志区域重点检查。
- 打开 labels.json，逐条对原稿校对。修改 rows 中的 value、box 或 font，别改自动计算的 live。误识别的图标用 skip 为 true。校准后补行可用下列 JSON。confirmed 仅在人工已核实内容和框时覆盖置信度及字形比例限制，无法覆盖复杂底色保护。按原位图加 --labels 校订文件 再跑到新目录。不要拿 artwork.png 当原图。
```json
[{"value":"Figure A","box":[50,30,155,42],"font":"Arial","confirmed":true,"style":{"size":35,"x":130,"y":65,"fill":"#112635"}}]
```
- 置信阈值默认 0.83，可用 --confidence 调整。坐标是校正 EXIF 后的像素。选框留少量同色边界，文字不能与旁边物体相接。默认推算字体和字距可能不同于原稿。原始文字跨色时，重绘整块背景后再添加文字。对已有 art.svg 中的重复字按 SVG ID 修改，使用 --edits 配合 {"rewrite_by_id":{"live-0":"New title"}}，ID 取自 text.json。不要混用回读的数字 ID。

## 结构重绘

仔细看原图，列出相对坐标、各主体的整体轮廓、重复部件、配色和图层顺序。插图结构比纹理重要时，直接用 XML 或脚本写纯 SVG。逻辑完整的单个图标用一个组，内部拆可移动的部件。背景先画，承重骨架和连接件完整绘制，渐变用 defs，最后独立排字。用精确 viewBox 和毫米尺寸。若主稿已有 SVG，另存副本，不将原稿栅格化。图案重复时复制独立元素并重命名 ID。避免外链、滤镜、use、样式表、位图与不必要的蒙版。以下为两区结构的单区写法，按实际元素展开。

```xml
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 300">
 <g id="bg" data-name="背景"><rect width="400" height="300" fill="#ffffff"/></g>
 <g id="art-a" data-name="图形 A"><g id="instrument" data-name="仪表">
  <circle cx="200" cy="125" r="60" fill="none" stroke="#102844" stroke-width="4"/>
  <path d="M200 125 L235 95" fill="none" stroke="#c34221" stroke-width="6"/>
 </g></g>
 <g id="type-a" data-name="文字 A"><text x="200" y="240" font-family="Arial" font-size="30" text-anchor="middle">Gauge</text></g>
</svg>
```

使用 vector_press.py 将结构 SVG 再次导出，核对原图。已有独立部件时使用 assemble.py。每个形状只保留实际需要的节点，禁止为了统计好看而移除精细笔画。针对一张图的几何清稿比自动版干净时优先交清稿，说明重绘范围。

## 验收

- report.json 的 readback 来自导出的 AI 重新打开后的对象树。检查外链、各层图形与文字数量、anchors、open、small、isolated、labels_match 和 edit_test。edit_test 在副本改一行并检查其余文字不变。labels_match 只验证从 SVG 到 AI，仍要逐行比对输入。inventory.json 提供各对象的图层、锚点和可编辑文本。--svg-only 不做 AI 回读。
- nodes.png 和 nodes6.png 按照回读锚点坐标绘制，聚焦点由 --focus 0.6 0.3 指定。art-only.png 与 text-only.png 由重新打开的 AI 单独隐藏文字和图形得到。混合层、没有活字或超大文件可能缺少部分检查图。超过 45000 个锚点保留线框，大型原生文件跳过逐点分析，partial 标记不算通过。
- 工艺图使用核准的 CUT、CREASE 数据，加工线与图案分层。outlined.pdf 会保留线条。artwork-only.pdf 仅剔除本次明确添加的工艺层，底稿内的模拟线条和条码须另行处理。检查有无重复刀线和未闭合轮廓，专色和套印需工厂核准。
