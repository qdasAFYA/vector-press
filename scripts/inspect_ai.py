"""Read back VectorCraft's private object tree from the exported AI, not the source SVG."""
import collections,json,math,tempfile
from pathlib import Path
from vector_press import run,save,convert,ET,tag,render

def native(path):
    data=path.read_bytes().split(b'\0VCBLOBS\0',1)[0]
    return json.loads(data)['document']['layers']
def walk(node):
    yield node
    for c in node['kind'].get('children',[]): yield from walk(c)

def cmd(ai,ops,dest,tmp):
    file=tmp/'steps.json';save([dict(id=k,params=v) for k,v in ops],file)
    rows=run('run','--in',ai,'--commands',file,'--export',dest,'--width','1260','--background','white')
    return [json.loads(x)['result'] for x in rows.splitlines() if x.strip() and json.loads(x).get('command')]

def contents(n):
    return ''.join(r.get('text','') for r in n['kind'].get('runs',[]))

def draw(paths,out,w,h,focus):
    def pair(p):return '%.4f %.4f'%tuple(p)
    for factor in (1,6):
        ww,hh=w/factor,h/factor
        x=max(0,min(w-ww,focus[0]*w-ww/2));y=max(0,min(h-hh,focus[1]*h-hh/2))
        scale=max(ww,hh)/1460
        root=ET.Element(tag('svg'),{'viewBox':f'{x} {y} {ww} {hh}','width':'1460pt','height':str(1460*h/w)+'pt'})
        ET.SubElement(root,tag('rect'),dict(x=str(x),y=str(y),width=str(ww),height=str(hh),fill='white'))
        curve=[];marks=[]
        for a,closed,box in paths:
            if box[2]<x or box[3]<y or box[0]>x+ww or box[1]>y+hh:continue
            d=['M'+pair(a[0]['p'])]
            for prev,nxt in zip(a,a[1:]+(a[:1] if closed else [])):
                if prev.get('out') or nxt.get('in'):
                    d.append('C'+pair(prev.get('out',prev['p']))+' '+pair(nxt.get('in',nxt['p']))+' '+pair(nxt['p']))
                else:d.append('L'+pair(nxt['p']))
            if closed:d.append('Z')
            curve.append(' '.join(d))
            for pt in a:
                px,py=pt['p']
                if x<=px<=x+ww and y<=py<=y+hh:
                    r=scale*(2.3 if factor==1 else 3.6)
                    marks.append('M%.4f %.4fh%.4fv%.4fh-%.4fZ'%(px-r,py-r,r*2,r*2,r*2))
        for ary,clr,edge,thick in [(curve,'none','#245586',1.4),(marks,'#006be6','#ffffff',.6)]:
            for start in range(0,len(ary),400):
                ET.SubElement(root,tag('path'),{'d':' '.join(ary[start:start+400]),'fill':clr,'stroke':edge,'stroke-width':str(thick*scale)})
        path=out/('nodes.svg' if factor==1 else 'nodes6.svg')
        ET.ElementTree(root).write(path,encoding='utf-8',xml_declaration=True)
        render(path,path.with_suffix('.png'),1460)

def inspect(out,report,focus):
    ai=out/'editable.ai'
    with tempfile.TemporaryDirectory(dir=out) as t:
        tmp=Path(t)
        reread=tmp/'round.vectorcraft'
        links=cmd(ai,[('links.list',{})],reread,tmp)[0]['links']
        if links:raise ValueError('回读文件含外链')
        stats=report['readback']=dict(links=0,layers=[],paths=0,anchors=0,open=0,small=0)
        if reread.stat().st_size>110*1024**2:
            report['warnings'].append('大型文件仅执行图像与链接检查，未分析全部锚点')
            stats.update(partial=True,paths=None,anchors=None,open=None,small=None);return
        layers=native(reread);paths=[];labels=[];art=[];byname={};index=[];point_counts=[]
        for layer in layers:
            types=collections.Counter()
            for el in walk(layer):
                k=el['kind'];name=el.get('name') or str(el['id']);types[k['type']]+=1
                if k['type']=='text':labels.append(el)
                if k['type']!='path':continue
                stats['paths']+=1
                count=0
                for sub in k['path']['subpaths']:
                    a=sub['anchors'];count+=len(a)
                    if not a: continue
                    xx,yy=zip(*(p[v] for p in a for v in ('p','in','out') if p.get(v)))
                    box=(min(xx),min(yy),max(xx),max(yy))
                    if max(box[2]-box[0],box[3]-box[1])<.15*72/25.4:stats['small']+=1
                    if not sub.get('closed'):stats['open']+=1
                    paths.append((a,sub.get('closed',False),box))
                point_counts.append(count)
                index.append(dict(id=el['id'],name=name,layer=layer['name'],anchors=count))
                stats['anchors']+=count
            if not types['text']:art.append(layer['id'])
            stats['layers'].append(dict(id=layer['id'],name=layer['name'],paths=types['path'],texts=types['text']))
        stats.update(mean=round(stats['anchors']/max(1,stats['paths']),2),maximum=max(point_counts,default=0),
                     four_point=point_counts.count(4),texts=len(labels),isolated=all(not r['texts'] or not r['paths'] for r in stats['layers']))
        texts=[dict(id=e['id'],value=contents(e)) for e in labels]
        save(dict(layers=stats['layers'],labels=texts,paths=index),out/'inventory.json')
        expect=[t['text'] for t in json.loads((out/'text.json').read_text())]
        stats['labels_match']=collections.Counter(expect)==collections.Counter(t['value'] for t in texts)
        if not stats['labels_match']:report['warnings'].append('回读文字与 SVG 不同，逐行检查 inventory.json')
        if labels:
            cmd(ai,[('select.object.textObjects',{}),('object.hide',{})],out/'art-only.png',tmp)
            if art and stats['isolated']:
                cmd(ai,[('layer.setProps',dict(ids=art,visible=False))],out/'text-only.png',tmp)
            elif not stats['isolated']:report['warnings'].append('存在图文混合层，检查原稿层级')
            test=tmp/'edit.vectorcraft'
            cmd(ai,[('text.setText',dict(id=labels[0]['id'],text='VP20'))],test,tmp)
            changed=[contents(n) for l in native(test) for n in walk(l) if n['kind']['type']=='text']
            stats['edit_test']=changed==['VP20']+[t['value'] for t in texts[1:]]
            if not stats['edit_test']:report['warnings'].append('独立改字未通过回读测试')
        if stats['small']:report['warnings'].append(f"有 {stats['small']} 条子路径外框小于 0.15 mm，核查小点及工艺要求")
        if stats['anchors']<=45000 and paths:
            _,_,w,h=report['exports']['editable.ai']['artboards'][0]['rect']
            draw(paths,out,w,h,focus)
        elif paths:report['warnings'].append('锚点密集，保留完整线框与锚点统计，省略节点叠图')
