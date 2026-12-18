# 参数、组装与二次修稿

下文的 S 代表技能根目录。默认只写入全新输出目录。脚本接受单帧 PNG、JPEG、WebP、BMP、TIFF，或本工具导出的纯 SVG。SVG 需有 viewBox，外部引用、嵌图、复杂滤镜、use、style 样式表需先转为内联的基础图形。仅处理可信 SVG 和配置。运行需要 Python 3.11 或 3.12、requirements.txt 所列依赖 和提供 imageTrace.make 的 VectorCraft CLI。若在其他位置，以 VECTORCRAFT_CLI 指定可执行文件。

| 用途 | 参数举例 | 复核 |
| --- | --- | --- |
| 纯色 Logo | --mode logo --white keep | 圆、孔洞、对称和小字。预设拒绝照片时另有平涂候选 |
| 透明印花 | --mode art --white edge --group nested | 保留内部白色。对比黑白衬底。透明不是白墨专版 |
| 黑色线稿 | --mode ink --threshold 155 --noise 2 | 生成带宽度的闭合轮廓，留意粗细和断线 |
| 单线草图 | --mode center --stroke 16 | 尝试中心线。宽笔画、封闭形交点可能残留轮廓，不能直接当刀路 |
| 照片、青花、复杂插画 | --mode detail --focus .68 .67 | 比较 balanced 和 fine 的色带、碎块与文件大小 |
| 大平面包装 | --mode art --group color --width-mm 400 --height-mm 300 | 实际印厂模板优先，尺寸不匹配会拒绝 |
| 仅快速试稿 | --svg-only | 仍需要 VectorCraft，跳过 AI、PDF 和原生文件导出 |

- --white keep 保留，edge 只去与边缘相连的白区，drop 去掉全部白区。--ignore '#rrggbb' 目标为指定色，配合 edge 可以仅去边缘。渐变背景或照片不能靠指定颜色精准抠图。ink、center 使用黑白阈值忽略白色。白底分色只在目标底色做误差比较。
- --group color 按颜色分组并保留叠放顺序，同色可能跨组。nested 按包含关系合组。--method overlapping 适合普通彩图。abutting 可减少某些重复区域，会有补缝描边和开放路径，检查线框，不用于切割。
- --noise 1–1000 为抑制碎点的面积参数（Logo 模式单位不同），--paths、--corners 0–100 控制贴合和尖角，--simplify 0–100 控制减点，0 关闭。数值增大不代表保真度更高。--colors 2–256 仅用于彩色量化。自动模式根据缩略图主要颜色占比选路，灰度图请明确选 ink 或 center。
- --pick 可指定已跑出的候选名并重放同一模式。logo 有 logo/flat，art 有 flat/tone，detail 有 balanced/fine，ink 和 center 有 fine/smooth。先看 candidates 中的对比图。评分用通道平均误差、边缘差、较大亮度差的像素比例、锚点数的对数；仅用于本稿内部排序，不是还原率。透明、照片、人脸和重点文字需要人工核查。
- --focus X Y 为沿宽高归一化的局部中心，左上为 0 0。线框按统一线宽显示以便检查，6× 是全稿宽高各取六分之一后单独回渲。open_subpaths 只统计未使用 Z 的子路径等，无法排除自交、双切、未焊接、叠色或极窄碎片。
- 批量目录只读取第一层文件，遇单项异常继续，batch.json 记录失败。输出中的 input.* 是原稿副本，提交客户前仅挑选约定文件。

## 局部换色与活字

打开 art.svg 确认 viewBox，所有坐标用该坐标系（可能与像素或毫米不同）。读取 objects.json 的 ID、类型、填色和描边，text.json 为文字清单。为已有纯 SVG 制作 edits.json。按需删去未用键，下例 ID 与颜色须换为真实值。

```json
{
  "replace":{"#ff0000":"#aa2032"},
  "objects":{"vp-00001":{"fill":"url(#sun)","data-name":"Sun"}},
  "gradients":[{"id":"sun","type":"radial","cx":360,"cy":158,"r":110,"stops":[[0,"#ffeaa6"],[1,"#ef9635"]]}],
  "text":[{"value":"SAMPLE","x":320,"y":424,"size":21,"font":"Arial","anchor":"middle","fill":"#10274b"}]
}
```

```sh
bash "$S/run.sh" v1/art.svg --edits edits.json --width-mm 120 -o v2
```

线性渐变省略 type 并给 x1、y1、x2、y2。对象级覆盖支持 fill、stroke、stroke-width、opacity、transform、data-name 和路径 d。修改已有且唯一的一段普通活字用 {"rewrite":{"旧文字":"新文字"}}，多行或重名字请在源稿逐项改，不假设文字自动适配。原图中被描成线条的字不能用 rewrite。

如有批准刀模，edits 中可放 "CUT" 与 "CREASE" 两个 SVG 路径 d 字符串数组，line_width 与 viewBox 同单位。它们是示意工艺组，PDF 中同样可见。生产前按厂方要求拆出、设专色和叠印。无批准刀模只交设计校样。

## 真正可移动的元素

原稿有透明独立元素时分别转矢量；平面成图要先拆出元素并重建遮挡底，先取得补画授权。layout.json 的相对路径以该文件为准，按从底到顶排列。w 表示目标宽度，保持纵横比。脚本会给重复 ID 与渐变引用加独立前缀。导出检查遮挡、重影及变换。

```json
{"canvas":[1200,480],"parts":[{"name":"Bird","svg":"bird/art.svg","x":0,"y":0,"w":580},{"name":"Label","svg":"label/art.svg","x":600,"y":50,"w":540}]}
```

```sh
bash "$S/run.sh" --assemble layout.json composed.svg
bash "$S/run.sh" composed.svg --width-mm 400 -o assembled
```

已有同宽高比的手绘图层可用 --overlay type.svg 叠在描摹结果上。只提供矢量图形和活字，不要在叠层里放原图。必须实际检查 SVG、AI、PDF 的导入差异和文字可用性。
