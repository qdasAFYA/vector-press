#!/usr/bin/env python3
"""Local trace, compare and export through VectorCraft. No network or source writes."""
import argparse, collections, copy, hashlib, html, json, math, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path
import xml.etree.ElementTree as ET
from PIL import Image, ImageChops, ImageStat, ImageFilter, ImageOps

V=os.environ.get('VECTORCRAFT_CLI') or shutil.which('vectorcraft-cli') or '/Applications/VectorCraft.app/Contents/MacOS/vectorcraft-cli'
NS='http://www.w3.org/2000/svg'
ET.register_namespace('',NS)
ET.register_namespace('xlink','http://www.w3.org/1999/xlink')
tag=lambda s:'{%s}%s'%(NS,s)
kind=lambda e:e.tag.rsplit('}',1)[-1]
shapes={'path','ellipse','circle','rect','polygon','polyline','line'}
suffixes={'.png','.jpg','.jpeg','.webp','.bmp','.tif','.tiff'}
def save(o,f):
    f.write_text(json.dumps(o,ensure_ascii=False,indent=2),encoding='utf-8')
def run(*args):
    r=subprocess.run([V,'--safe-mode',*map(str,args)],text=True,capture_output=True,timeout=360)
    if r.returncode: raise ValueError((r.stderr or r.stdout)[-900:])
    return r.stdout
def convert(a,b,*opts):
    return json.loads(run('convert',a,b,*opts))
def write(root,p):
    ET.ElementTree(root).write(p,encoding='utf-8',xml_declaration=True)
def size(root):
    return tuple(map(float,root.get('viewBox').replace(',',' ').split()))
def render(svg,p,w):
    convert(svg,p,'--width',str(int(w)))
def warnlist(r):
    return r.get('warnings',[])+r.get('importWarnings',[])
def metrics(ref,rendered,matte=None):
    # Measure appearance on two backdrops, including transparency and faint strokes.
    if ref.size!=rendered.size: rendered=rendered.resize(ref.size,Image.Resampling.LANCZOS)
    means=[]; edges=[]; tails=[]
    for value in ([matte] if matte else [(0,0,0),(255,255,255)]):
        base=Image.new('RGBA',ref.size,(*value,255))
        x,y=[Image.alpha_composite(base,im).convert('RGB') for im in (ref,rendered)]
        diff=ImageChops.difference(x,y)
        means.append(sum(ImageStat.Stat(diff).mean)/3)
        tails.append(sum(diff.convert('L').histogram()[32:])/(x.width*x.height))
        ed=[im.convert('L').filter(ImageFilter.FIND_EDGES) for im in (x,y)]
        edges.append(ImageStat.Stat(ImageChops.difference(*ed)).mean[0])
    return dict(mae=round(max(means),4),edge=round(max(edges),4),over31_pct=round(100*max(tails),3))
def plans(a,ref):
    sample=ref.copy();sample.thumbnail((240,240))
    rgb=sample.convert('RGB')
    colors=rgb.getcolors(65536) or []
    flat=sum(sorted([n for n,c in colors],reverse=True)[:12])/(sample.width*sample.height)
    mode=a.mode
    if mode=='auto':
        mode='logo' if flat>.77 else ('art' if flat>.25 else 'detail')
    base=dict(palette='limited',method=a.method,ignoreWhite=a.white!='keep',
              ignoreBackground=a.white=='edge',autoGrouping=a.group=='nested',shapes=True,
              paths=62,corners=42,noise=6,gradients=True,mode='color',colors=18)
    if a.ignore:base.update(ignoreWhite=True,ignoreColor=a.ignore)
    if mode in ('diagram','pattern','packaging'):mode='art'
    if mode=='logo':
        variants=[('logo',dict(mode='logo',gradients=False,noise=12),24),
                  ('flat',dict(colors=8,noise=5,paths=72,gradients=False,corners=70),14)]
    elif mode in ('ink','center'):
        ink=dict(mode='blackAndWhite',threshold=a.threshold,ignoreWhite=True,ignoreBackground=False,
                 gradients=False,shapes=False,noise=3,paths=72,corners=53)
        if mode=='center':ink.update(fills=False,strokes=True,strokeWidth=a.stroke)
        variants=[('fine',ink,9),('smooth',dict(ink,noise=7,paths=52,corners=35),25)]
    elif mode=='art':
        variants=[('flat',dict(colors=18,noise=7),16),('tone',dict(colors=36,noise=4,paths=74),10)]
    else:
        variants=[('balanced',dict(colors=48,noise=9,paths=62,corners=38),14),
                  ('fine',dict(colors=88,noise=5,paths=72,corners=46),8)]
    for label,p,tol in variants:
        cfg=dict(base,**p)
        if a.colors is not None and cfg['mode']=='color':cfg['colors']=a.colors
        if cfg['mode']=='logo' and (a.ignore or a.white=='edge'):
            cfg.update(mode='color',colors=a.colors or 6,paths=52,corners=60)
        if a.noise is not None:cfg['noise']=a.noise
        if a.simplify is not None:tol=a.simplify
        if a.paths is not None:cfg['paths']=a.paths
        if a.corners is not None:cfg['corners']=a.corners
        yield label,cfg,tol
def trace(src,out,cfg,tol,bycolor):
    steps=[{'id':'select.all'},{'id':'imageTrace.make','params':{'params':cfg}},
           {'id':'imageTrace.expand','params':{'byColor':bycolor}},{'id':'select.all'}]
    if tol:
        if cfg['mode']=='color' and cfg['colors']>=12:
            steps.append({'id':'object.path.simplify','params':{'tolerance':tol*.022,'cornerAngle':42,'wholePaths':True}})
        else:
            steps.append({'id':'addon.cleanup.simplify','params':{'tolerance':tol,'protectCorners':True}})
    cmd=out.with_suffix('.steps.json');save(steps,cmd)
    rows=[json.loads(s) for s in run('run','--in',src,'--commands',cmd,'--export',out).splitlines() if s.strip()]
    by={x.get('command'):x.get('result',{}) for x in rows}
    raw=by['imageTrace.make']; simp=by.get('addon.cleanup.simplify',by.get('object.path.simplify',{}))
    if not raw['paths']: raise ValueError('描摹后没有路径，请检查背景或阈值')
    return {'paths':raw['paths'],'before':simp.get('before',raw['anchors']),
            'after':simp.get('after',raw['anchors']),'colors':raw['colors'],
            'warnings':[w for row in rows for w in warnlist(row.get('result',{}))]}
def audit(root):
    count=collections.Counter(kind(e) for e in root.iter())
    if any(count[k] for k in ['image','foreignObject','script','filter','feImage','use','style']):
        raise ValueError('包含位图、引用或不支持的元素，停止纯矢量交付')
    for e in root.iter():
        for k,v in e.attrib.items():
            if k.lower().startswith('on') or k.endswith('href') or re.search(r'data:|url\((?!#)',v,re.I):
                raise ValueError('禁止嵌入数据或外部引用')
    if not sum(count[t] for t in shapes) and not count['text']:raise ValueError('无几何图形或文字')
    opened=count['line']+count['polyline'];cubics=0
    for p in root.iter(tag('path')):
        d=p.get('d','')
        opened+=max(0,len(re.findall('[Mm]',d))-len(re.findall('[Zz]',d)))
        cubics+=len(re.findall('[Cc]',d))
    return dict(counts=dict(count),open_subpaths=opened,cubic_commands=cubics)
def describe(root):
    ids={e.get("id") for e in root.iter() if e.get("id")}
    out=[]
    for i,p in enumerate(e for e in root.iter() if kind(e) in shapes):
        if not p.get('id'):
            key='vp-%05d'%(i+1)
            while key in ids:key+='x'
            p.set('id',key)
            ids.add(key)
        out.append((p.get('id'),kind(p),p.get('fill',''),p.get('stroke','')))
    return out
def gradient(root,g):
    defs=ET.SubElement(root,tag('defs'))
    name=g['id']
    if not re.fullmatch(r'[a-zA-Z][\w-]*',name):raise ValueError('渐变名称错误')
    radial=g.get('type')=='radial'
    attrs=dict(id=name,gradientUnits='userSpaceOnUse')
    attrs.update({key:str(float(g[key])) for key in (['cx','cy','r'] if radial else ['x1','y1','x2','y2'])})
    e=ET.SubElement(defs,tag('radialGradient' if radial else 'linearGradient'),attrs)
    for pos,c in g['stops']:ET.SubElement(e,tag('stop'),{'offset':str(pos),'stop-color':c})
def edit(root,changes,overlay):
    targets=changes.get('objects',{});found=set()
    palette=changes.get('replace',{})
    for p in root.iter():
        if kind(p) not in shapes:continue
        for k in ['fill','stroke']:
            if p.get(k) in palette:p.set(k,palette[p.get(k)])
        if p.get('id') in targets:
            found.add(p.get('id'))
            for k,v in targets[p.get('id')].items():
                if k not in {'fill','stroke','opacity','transform','data-name','stroke-width','d'}:raise ValueError(k)
                p.set(k,str(v))
    if set(targets)-found:raise ValueError('找不到对象 '+str(set(targets)-found))
    for g in changes.get('gradients',[]):gradient(root,g)
    if overlay:
        raw=ET.parse(overlay).getroot();audit(raw)
        x,y,w,h=size(root);ox,oy,ow,oh=size(raw)
        if abs((w/h)/(ow/oh)-1)>.005:raise ValueError('叠加层宽高比不符')
        top=ET.SubElement(root,tag('g'),{'id':'vp-overlay','data-name':'Editable overlay',
            'transform':f'translate({x} {y}) scale({w/ow} {h/oh}) translate({-ox} {-oy})'})
        top.extend(list(raw))
    for key,new in changes.get('rewrite_by_id',{}).items():
        match=[e for e in root.iter(tag('text')) if not len(e) and e.get('id')==key]
        if len(match)!=1:raise ValueError('需明确单一活字 ID '+key)
        match[0].text=new
    for previous,new in changes.get('rewrite',{}).items():
        match=[e for e in root.iter(tag('text')) if not len(e) and e.text==previous]
        if len(match)!=1:raise ValueError('无法唯一确定活字 '+previous)
        match[0].text=new
    existing={e.get('id') for e in root.iter() if e.get('id')}
    for i,t in enumerate(changes.get('text',[])):
        while 'live-%d'%i in existing:i+=1
        existing.add('live-%d'%i)
        txt=ET.SubElement(root,tag('text'),{'id':'live-%d'%i,'x':str(t['x']),'y':str(t['y']),
            'font-size':str(t['size']),'fill':t.get('fill','#111111'),'font-family':t.get('font','Arial'),
            'font-weight':t.get('weight','normal'),'text-anchor':t.get('anchor','middle')})
        txt.text=t['value']
    # Only add geometry from actual, supplied dimensions. Never infer a die from art edges.
    for role in ['CUT','CREASE']:
        if changes.get(role):
            if any(el.get('id')==role for el in root.iter()):raise ValueError('已存在同名工艺层 '+role)
            group=ET.SubElement(root,tag('g'),{'id':role,'data-name':role})
            for path in changes[role]:
                p=ET.SubElement(group,tag('path'),{'d':path,'stroke':'#ff00ff' if role=='CUT' else '#0088ff',
                    'stroke-width':str(changes.get('line_width',.4)),'fill':'none'})
                if role=='CREASE':p.set('stroke-dasharray','4 3')
def wire(root,path):
    w=copy.deepcopy(root);_,_,vw,vh=size(w)
    for e in w.iter():
        if kind(e) in shapes|{'text'}:
            for key in ['style','stroke-dasharray','opacity','fill-opacity']:e.attrib.pop(key,None)
            e.set('fill','none');e.set('stroke','#132f53');e.set('stroke-width',str(max(vw,vh)/3300))
    write(w,path)
def info(file):
    r=json.loads(run('info',file))
    return {'kinds':r['kinds'],'artboards':r['artboards'],'fonts':r['fonts'],'warnings':r['warnings']}
def viewport(root,a):
    x,y,w,h=size(root)
    if a.height_mm and not a.width_mm:a.width_mm=a.height_mm*w/h
    if not a.width_mm and root.get('width','').endswith('pt') and root.get('height','').endswith('pt'):
        a.width_mm=float(root.get('width')[:-2])*25.4/72
        a.height_mm=float(root.get('height')[:-2])*25.4/72
    if a.width_mm:
        hmm=a.height_mm or a.width_mm*h/w
        if abs((a.width_mm/hmm)/(w/h)-1)>.002:raise ValueError('成品比例与原稿不符，先裁切或补画，禁止自动拉伸')
        root.set('width',f'{a.width_mm*72/25.4:.7f}pt')
        root.set('height',f'{hmm*72/25.4:.7f}pt')
    else:
        root.set('width',str(w)+'pt');root.set('height',str(h)+'pt')
def proof(out,root,ref,a):
    # Show actual vector geometry at 6x magnification, without baking a raster into the SVG.
    x,y,w,h=size(root);fx,fy=a.focus
    xx=x+min(max(0,fx-1/12),5/6)*w; yy=y+min(max(0,fy-1/12),5/6)*h
    z=copy.deepcopy(root);z.set('viewBox',f'{xx} {yy} {w/6} {h/6}')
    z.set('width','900pt');z.set('height',str(900*h/w)+'pt')
    with tempfile.TemporaryDirectory(dir=out) as temp:
        p=Path(temp)/'zoom.svg';write(z,p);render(p,out/'zoom6.png',900)
    wire(root,out/'wire.svg');render(out/'wire.svg',out/'wire.png',1500)
    render(out/'art.svg',out/'preview.png',1500)
    if ref:
        shutil.copyfile(ref,out/('input'+ref.suffix.lower()))
def final(out,root,report,a):
    report['svg']=audit(root)
    art=out/'art.svg';write(root,art)
    report['exports']={}
    if not a.svg_only:
        ai=out/'editable.ai';native=out/'editable.vectorcraft';pdf=out/'outlined.pdf'
        with tempfile.TemporaryDirectory(dir=out) as temp:
            tmp=Path(temp)/'curves.svg'
            for src,dest,args in [(art,native,()),(native,ai,('--ai-version','pdf')),(native,tmp,('--outline-text',)),(tmp,pdf,())]:
                result=convert(src,dest,*args)
                report['warnings']+=warnlist(result)
                if dest==tmp:continue
                obj=info(dest);report['exports'][dest.name]=obj
                report['warnings']+=obj['warnings']
                kinds=obj['kinds']
                if any(v and re.search('image|raster|placed|linked',k,re.I) for k,v in kinds.items()):
                    raise ValueError(f'{dest.name} 回读含位图')
                if dest in (ai,pdf):
                    obj['image_markers']=len(re.findall(rb'/Subtype\s*/Image\b',dest.read_bytes()))
                    if obj['image_markers']:raise ValueError('发现 PDF 图片对象，停止交付')
                if dest==pdf and kinds.get('Type'):raise ValueError('转曲检查失败')
                if dest!=pdf and kinds.get('Type',0)<report['svg']['counts'].get('text',0):
                    report['warnings'].append('文字对象减少，请检查 '+dest.name)
                for f in obj['fonts']:
                    if f['missing'] or f.get('missingGlyphs'):report['warnings'].append('缺字或替代字体 '+f['family'])
                b=obj['artboards'][0]['rect']
                if max(abs(b[i+2]-b[i]-float(root.get(k)[:-2])) for i,k in enumerate(['width','height']))>.1:
                    raise ValueError('回读画板尺寸偏差超过 0.1pt')
                if dest in (ai,pdf):
                    proofpath=Path(temp)/'proof.png';render(dest,proofpath,1500)
                    m=metrics(Image.open(out/'preview.png').convert('RGBA'),Image.open(proofpath).convert('RGBA'))
                    obj['roundtrip']=m
                    if m['mae']>1 or m['over31_pct']>.4:
                        report['warnings'].append('回读有视觉偏差，核对 '+dest.name)
                        shutil.copyfile(proofpath,out/(dest.stem+'-check.png'))
        from inspect_ai import inspect
        inspect(out,report,a.focus)
    if not a.svg_only and a.edits and any(json.loads(a.edits.read_text()).get(k) for k in ('CUT','CREASE')):
        clean=copy.deepcopy(root)
        for el in list(clean):
            if el.get('id') in ('CUT','CREASE'):clean.remove(el)
        with tempfile.TemporaryDirectory(dir=out) as tmp:
            art_path=Path(tmp)/'art.svg'
            write(clean,art_path);audit(clean)
            convert(art_path,Path(tmp)/'outlined.svg','--outline-text')
            no_die=out/'artwork-only.pdf'
            convert(Path(tmp)/'outlined.svg',no_die)
            info_clean=info(no_die)
            if info_clean['kinds'].get('Type') or re.search(rb'/Subtype\s*/Image\b',no_die.read_bytes()):
                raise ValueError('无刀线 PDF 转曲核验失败')
            report['exports'][no_die.name]=info_clean
            report['warnings'].append('outlined.pdf 含工艺线。artwork-only.pdf 已移除本次单独添加的 CUT 与 CREASE，仍需复核原图是否含印刷标记')
    report['warnings']=list(dict.fromkeys(report['warnings']))
    report['size_mm']=[round(float(root.get(k)[:-2])*25.4/72,3) for k in ('width','height')]
    report['bytes']=art.stat().st_size
    save(report,out/'report.json')
    summary(out,report)

def summary(out,r):
    counts=r['svg']['counts']
    items=[('preview.png','输出预览'),('wire.png','线框 / 轮廓'),('zoom6.png','局部 6×')]
    for f in out.glob('input.*'):items.insert(0,(f.name,'输入原稿'))
    items.extend([(str(p.relative_to(out)),'候选 · '+p.stem) for p in sorted((out/'candidates').glob('*.png'))])
    for f,label in [('art-only.png','关闭文字层'),('text-only.png','仅显示文字'),('nodes.png','锚点与线框'),('nodes6.png','局部锚点 6×')]:
        if (out/f).exists():items.append((f,label))
    stats=r.get('readback',{})
    headline=''
    if stats and not stats.get('partial'):
        headline=f"""<p>AI 回读　{len(stats['layers'])} 层　{stats['paths']} 路径　{stats['anchors']} 锚点　平均 {stats['mean']}　{stats['texts']} 活字　{stats['links']} 外链　<a href="inventory.json">对象明细</a></p>"""
    if r.get('ocr'):headline+='<p><a href="labels.json">识别与校字清单</a></p>'
    rows=''.join('<figure><figcaption>'+name+'</figcaption><a href="'+fn+'"><img src="'+fn+'"></a></figure>' for fn,name in items)
    warnings=''.join('<li>'+html.escape(t)+'</li>' for t in r['warnings'])
    table=''.join(f"<tr><td>{k}</td><td>{q['before']} → {q['after']}</td><td>{q['mae']}</td><td>{q['over31_pct']}%</td></tr>" for k,q in r['options'].items() if 'mae' in q)
    (out/'review.html').write_text(f"""<!doctype html><html lang="zh-CN"><meta charset=utf-8><meta name=viewport content="width=device-width, initial-scale=1">
<title>Vector Press · 校样</title><style>body{{max-width:1320px;margin:4vw auto;padding:0 4%;font:16px/1.6 -apple-system,sans-serif;color:#15334b;background:#f4f6f7}}b,a{{color:#087566}}main{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,410px),1fr));gap:18px}}figure{{border-radius:14px;background:white;padding:15px;margin:0}}img{{width:100%;max-height:490px;object-fit:contain}}figcaption{{font-weight:650;margin-bottom:9px}}td,th{{padding:6px 20px 6px 0;text-align:left}}li{{color:#9b4414}}</style>
<b>VECTOR PRESS 2.0　 /　质量检查</b><h1>{' × '.join(map(str,r['size_mm']))} mm</h1>
<p>图像 {counts.get('image',0)}　文字 {counts.get('text',0)}　渐变 {counts.get('linearGradient',0)+counts.get('radialGradient',0)}　未显式闭合 {r['svg']['open_subpaths']}　·　<a href="art.svg">查看矢量</a>　<a href="wire.svg">查看线框</a>　<a href="report.json">详细记录</a></p>
{headline}<ul>{warnings}</ul><main>{rows}</main><h2>描摹候选 · {html.escape(r['selected'])}</h2><table><tr><th>版本</th><th>减点前后</th><th>平均通道误差</th><th>亮度差值大于 31 的占比</th></tr>{table}</table>
<p>对比在添加可编辑叠层前进行，去底时用目标底色，其余用黑白衬底取较大误差。数值范围 0–255，不能代替稿件审核。局部图选取画面宽高各六分之一，线框显示所有轮廓。尺寸和颜色以打样为准。</p></html>""",encoding='utf8')
def job(src,a,out):
    out.mkdir(exist_ok=False,parents=True)
    changes=json.loads(a.edits.read_text()) if a.edits else {}
    live=[];zones=[];before=None;trace_src=src
    report=dict(version='2.0',input=src.name,sha256=hashlib.sha256(src.read_bytes()).hexdigest(),options={},warnings=[],selected='vector')
    if src.suffix.lower() in suffixes:
        with Image.open(src) as im:
            if getattr(im,'n_frames',1)>1:raise ValueError('请先选择单帧')
            turned=im.getexif().get(274,1)!=1
            ref=ImageOps.exif_transpose(im).convert('RGBA')
            if im.info.get('icc_profile') or im.mode=='CMYK':report['warnings'].append('检测到色彩配置或 CMYK，请在目标印刷条件下打样')
        report['pixels']=ref.size
        before=ref.copy();before.thumbnail((1500,1500),Image.Resampling.LANCZOS)
        if a.labels or a.ocr=='on' or (a.ocr=='auto' and a.mode in ('auto','diagram','packaging')):
            from lettering import prepare
            try:
                ref,live=prepare(ref,out,a,report)
                trace_src=out/'artwork.png'
            except (ValueError,ImportError) as exc:
                if a.ocr!='auto' or a.labels: raise
                report['warnings'].append(str(exc)+'，原有文字只保留轮廓')
        if turned and trace_src==src:
            trace_src=out/'upright.png';ref.save(trace_src)
        ref.thumbnail((1200,1200),Image.Resampling.LANCZOS)
        c=out/'candidates';c.mkdir();rank=[]
        for label,cfg,tol in plans(a,ref):
            if a.pick and a.pick!=label:continue
            f=c/(label+'.svg');pr=c/(label+'.png')
            try:
                q=trace(trace_src,f,cfg,tol,a.group=='color')
                audit(ET.parse(f).getroot());render(f,pr,ref.width)
                matte=tuple(bytes.fromhex(a.ignore[1:])) if a.ignore else ((255,255,255) if cfg['ignoreWhite'] else None)
                q.update(metrics(ref,Image.open(pr).convert('RGBA'),matte))
                q['config']=cfg;q['simplify']=tol
                q['score']=round(q['mae']+.28*q['edge']+.18*q['over31_pct']+.4*math.log2(1+q['after']),4)
                rank.append((q['score'],label))
                report['options'][label]=q
            except (OSError,ValueError,subprocess.TimeoutExpired) as ex:
                report['options'][label]={'failed':str(ex)}
        if not rank:raise ValueError('无可用候选 '+str(report['options']))
        chosen=min(rank)[1];report['selected']=chosen
        best=report['options'][chosen];report['warnings']+=best['warnings']
        if best['after']>60000:report['warnings'].append('节点多，先在客户电脑上测试选取和移动流畅度')
        if best['over31_pct']>3 or best['mae']>5:report['warnings'].append('存在色差或细节差异，须核对高误差区域')
        root=ET.parse(c/(chosen+'.svg')).getroot()
        if not a.keep_groups:
            try:
                from geometry import refine
                root,zones=refine(root,a,out,ref,report)
            except ImportError as exc:
                if a.grid or a.zones or a.symmetry:raise
                report['warnings'].append(str(exc)+'，保留原分组')
        if live:
            _,_,vw,vh=size(root);sx,sy=vw/report['pixels'][0],vh/report['pixels'][1]
            for item in live:
                item['x']*=sx;item['y']*=sy;item['size']*=sy
            changes['text']=live+changes.get('text',[])
        if zones:save([{'name':n,'box':[x,y,u-x,v-y]} for n,(x,y,u,v) in zones],out/'zones.json')
    elif src.suffix.lower()=='.svg':
        root=ET.parse(src).getroot();audit(root)
    else:raise ValueError('输入应为单张位图或已有纯 SVG')
    describe(root)
    viewport(root,a);edit(root,changes,a.overlay)
    if changes.get('text'):
        from geometry import textlayers
        textlayers(root,zones)
    report['svg']=audit(root)
    save(describe(root),out/'objects.json')
    save([{'id':t.get('id'),'text':''.join(t.itertext()),'font':t.get('font-family')} for t in root.iter(tag('text'))],out/'text.json')
    if report['svg']['cubic_commands']>60000:report['warnings'].append('复杂曲线多，检查客户电脑操作流畅性')
    if a.edits:shutil.copyfile(a.edits,out/'edits.json')
    if changes.get('CUT') or changes.get('CREASE'):report['warnings'].append('刀线与折线为参考色，尚未设置专色、叠印或机台参数，不直接上机')
    if a.method=='abutting':report['warnings'].append('相邻填充可能含补缝描边，禁止直接用作切割线')
    if not a.width_mm:report['warnings'].append('未指定物理尺寸，按原 viewBox 的点值建稿')
    if report['svg']['open_subpaths']:report['warnings'].append('发现开放子路径，检查中心线、折线及闭合要求')
    if a.mode in ('diagram','auto') and report['svg']['cubic_commands']>max(320,report['svg']['counts'].get('path',0)*7) and report['svg']['counts'].get('path',0)>30:
        report['warnings'].append('复杂图形存在密集曲线，检查渐变色带和连接处，优先使用结构重绘')
    write(root,out/'art.svg')
    proof(out,root,src if src.suffix.lower() in suffixes else None,a)
    if before is not None:
        report['source_difference']=metrics(before,Image.open(out/'preview.png').convert('RGBA'),(255,255,255) if a.white!='keep' else None)
        d=report['source_difference']
        if d['mae']>5 or d['over31_pct']>3:
            report['warnings'].append('输出与原稿存在可见差异，检查文字排版、透明边和主动改稿区域')
    final(out,root,report,a)
    print(out,report['selected'],report['size_mm'],report['svg'],report['warnings'])
def main():
    ap=argparse.ArgumentParser(description='Vector Press · VectorCraft 本地矢量转换')
    ap.add_argument('input',type=Path)
    ap.add_argument('-o','--out',required=True,type=Path,help='全新输出目录')
    ap.add_argument('--mode',choices=['auto','logo','ink','center','art','detail','diagram','pattern','packaging'],default='auto')
    ap.add_argument('--white',choices=['keep','edge','drop'],default='keep')
    ap.add_argument('--ignore',help='指定移除色 #rrggbb')
    ap.add_argument('--method',choices=['overlapping','abutting'],default='overlapping')
    ap.add_argument('--group',choices=['color','nested'],default='color')
    ap.add_argument('--pick',choices=['fine','smooth','balanced','tone','flat','logo'])
    ap.add_argument('--colors',type=int)
    ap.add_argument('--noise',type=int)
    ap.add_argument('--corners',type=int)
    ap.add_argument('--paths',type=int)
    ap.add_argument('--simplify',type=int)
    ap.add_argument('--threshold',type=int,default=150)
    ap.add_argument('--stroke',type=float,default=14)
    ap.add_argument('--width-mm',type=float)
    ap.add_argument('--height-mm',type=float)
    ap.add_argument('--focus',nargs=2,type=float,default=[.5,.5])
    ap.add_argument('--edits',type=Path)
    ap.add_argument('--overlay',type=Path)
    ap.add_argument('--svg-only',action='store_true')
    ap.add_argument('--version',action='version',version='Vector Press 2.0')
    ap.add_argument('--ocr',choices=['auto','on','off'],default='auto')
    ap.add_argument('--labels',type=Path,help='校对后的 labels.json，坐标为原图像素')
    ap.add_argument('--confidence',type=float,default=.83)
    loc=ap.add_mutually_exclusive_group()
    loc.add_argument('--grid',help='行x列，例如 3x3')
    loc.add_argument('--zones',type=Path,help='不相交的命名分区')
    ap.add_argument('--symmetry',type=int,help='画板中心的旋转重复数')
    ap.add_argument('--no-fit',action='store_true')
    ap.add_argument('--keep-groups',action='store_true')
    a=ap.parse_args()
    if not 0<=a.confidence<=1:ap.error('置信度应为 0–1')
    if a.symmetry is not None and not 2<=a.symmetry<=360:ap.error('旋转重复数限 2–360')
    if a.grid and not re.fullmatch(r'[1-9][0-9]?[xX][1-9][0-9]?',a.grid):ap.error('网格应为行x列')
    if a.symmetry and a.no_fit:ap.error('对称校准与 --no-fit 不兼容')
    if a.grid and math.prod(map(int,a.grid.lower().split('x')))>256:ap.error('分区过多')
    if a.labels and a.ocr=='off':ap.error('请去掉 --ocr off 或 --labels')
    if (a.grid or a.zones or a.symmetry) and (a.keep_groups or a.group=='nested' or a.method!='overlapping' or a.mode in ('ink','center','detail') or a.input.suffix.lower()=='.svg'):
        ap.error('分区或对称拟合请用位图及默认重组模式')
    if a.input.suffix.lower()=='.svg' and (a.labels or a.ocr=='on'):ap.error('SVG 直接改字，无需 OCR')
    if a.out.exists():ap.error('输出目录已存在，请另选新目录以保留旧稿')
    if not Path(V).is_file():ap.error('需要 VectorCraft.app 或设置 VECTORCRAFT_CLI')
    if a.mode in ('ink','center') and a.ignore:ap.error('墨线使用黑白阈值，请去掉 --ignore')
    if not a.input.exists():ap.error('源文件不存在')
    if any(x is not None and (not math.isfinite(x) or x<=0) for x in [a.width_mm,a.height_mm,a.stroke]):ap.error('尺寸须为正数')
    if any(not 0<=v<=1 for v in a.focus):ap.error('焦点坐标须在 0–1 之间')
    for k,lo,hi in [('colors',2,256),('threshold',0,255),('simplify',0,100),('noise',1,1000),('paths',0,100),('corners',0,100)]:
        v=getattr(a,k)
        if v is not None and not lo<=v<=hi:ap.error(f'{k} 限 {lo}–{hi}')
    if a.ignore and not re.fullmatch('#[A-Fa-f0-9]{6}',a.ignore):ap.error('忽略色须为 #rrggbb')
    batch=a.input.is_dir()
    files=sorted(s for s in a.input.iterdir() if s.is_file() and s.suffix.lower() in suffixes) if batch else [a.input]
    if not files:ap.error('文件夹内没有支持的位图')
    if batch and (a.edits or a.overlay or a.zones or a.labels):ap.error('逐稿指定文字、叠层及刀线，避免批量贴错')
    failures={}
    for i,src in enumerate(files):
        try:job(src,copy.copy(a),a.out/(str(i+1).zfill(3)+'-'+src.stem) if batch else a.out)
        except Exception as ex:
            if not batch:raise
            failures[src.name]=str(ex);print(src.name,ex,file=sys.stderr)
    if batch:save(dict(total=len(files),failed=failures),a.out/'batch.json')
    return int(bool(failures))
if __name__=='__main__':sys.exit(main())
