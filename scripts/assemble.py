#!/usr/bin/env python3
"""Assemble independently traced, named SVG elements without rasterising them."""
import json,re,sys,copy
from pathlib import Path
from vector_press import ET,tag,size,audit,write,kind
def assemble(path,dest):
    if dest.exists():raise ValueError('目标文件已存在')
    plan=json.loads(path.read_text(encoding='utf8'))
    w,h=map(float,plan['canvas'])
    if w<=0 or h<=0:raise ValueError('画布必须为正')
    root=ET.Element(tag('svg'),{'viewBox':f'0 0 {w} {h}','width':f'{w}pt','height':f'{h}pt'})
    cache={}
    for i,part in enumerate(plan['parts']):
        f=(path.parent/part['svg']).resolve()
        if f not in cache:
            raw=ET.parse(f).getroot();audit(raw);cache[f]=raw
        raw=copy.deepcopy(cache[f])
        l,t,sw,sh=size(raw)
        x,y,ww=map(float,[part['x'],part['y'],part['w']])
        if ww<=0 or sw<=0 or sh<=0:raise ValueError('元素宽高必须为正')
        s=ww/sw
        if x<0 or y<0 or x+ww>w+.001 or y+s*sh>h+.001:print('跨出画板，检查裁切:',part['name'])
        prefix='part-%03d-'%(i+1)
        ids={e.get('id'):prefix+e.get('id') for e in raw.iter() if e.get('id')}
        for e in raw.iter():
            if e.get('id'):e.set('id',ids[e.get('id')])
            for k,v in list(e.attrib.items()):
                if 'url(#' in v:e.set(k,re.sub(r'url\(#([^)]+)\)',lambda m:'url(#'+ids[m[1]]+')',v))
        g=ET.SubElement(root,tag('g'),{'data-name':part['name'],'id':prefix+'layer',
            'transform':f'translate({x} {y}) scale({s}) translate({-l} {-t})'})
        for el in raw:
            if kind(el)!='title':g.append(el)
    audit(root);write(root,dest)
if __name__=='__main__':
    if len(sys.argv)!=3:sys.exit('python3 assemble.py layout.json result.svg')
    assemble(Path(sys.argv[1]),Path(sys.argv[2]))
