"""Conservative refit for VectorCraft trace output. Never flatten arbitrary client SVGs."""
import math,re,collections,copy,json
import numpy as np
from vector_press import ET,kind,tag,size,shapes,save,metrics,write,render,Image

def num(x):return ('%.4f'%float(x)).rstrip('0').rstrip('.') or '0'
def params(**k):return {n:num(v) for n,v in k.items()}
def xy(b):return ((b[0]+b[2])/2,(b[1]+b[3])/2)
def intersects(a,b,gap=0):
    return a[0]<=b[2]+gap and a[2]+gap>=b[0] and a[1]<=b[3]+gap and a[3]+gap>=b[1]
def within(a,b,gap=0):
    return a[0]>=b[0]-gap and a[1]>=b[1]-gap and a[2]<=b[2]+gap and a[3]<=b[3]+gap
def span(b):return (b[2]-b[0])*(b[3]-b[1])
def bounds(p):
    return (*p.min(axis=0),*p.max(axis=0))
def points(el):
    typ=kind(el)
    if typ=='path':
        d=el.get('d','')
        if re.search('[^MCLZ0-9e., +\\-\\n]',d):return None
        a=[];pos=None
        for op,data in re.findall(r'([MCL])([^MCLZ]*)',d):
            nums=np.fromstring(data.replace(',',' ').strip(),dtype=float,sep=' ')
            if len(nums)!=(6 if op=='C' else 2):return None
            if op=='C':
                if pos is None:return None
                p,q,end=nums.reshape(3,2)
                for i in range(1,17):
                    t=i/16;u=1-t;a.append(u*u*u*pos+3*t*u*(u*p+t*q)+t**3*end)
            else:
                end=nums
                if op=='L' and pos is not None:a.extend([(pos+end)/2])
                a.append(end)
            pos=end
        return np.array(a) if a else None
    if typ in ('polygon','polyline'):
        pts=np.fromstring(el.get('points','').replace(',',' '),sep=' ')
        return pts.reshape((-1,2)) if len(pts) and len(pts)%2==0 else None
    if typ=='line':
        return np.array([list(map(float,[el.get('x'+i,'0'),el.get('y'+i,'0')])) for i in ('1','2')])
    if typ=='rect':
        x,y,w,h=[float(el.get(k,0)) for k in ('x','y','width','height')]
        return np.array([[x,y],[x+w,y+h]])
    if typ in ('ellipse','circle'):
        cx,cy,rx,ry=[float(el.get(k,el.get('r',0))) for k in ('cx','cy','rx','ry')]
        return np.array([[cx-rx,cy-ry],[cx+rx,cy+ry]])
    return None

def fit(el,p,b):
    import cv2
    d=el.get('d','')
    if d.count('M')!=1 or not d.strip().endswith('Z') or 'url(' in el.get('fill','') or el.get('stroke','none')!='none':return
    x,y,r,bottom=b; w,h=r-x,bottom-y
    if min(w,h)<5 or not 4<=len(p)<=350:return
    def setshape(t,attrs):
        el.attrib.pop('d');el.tag=tag(t);el.attrib.update(attrs)
        return t
    if d.count('L')>=3 and d.count('C') in (0,4):
        # Compare corner geometry against a rounded-rectangle signed distance field.
        center=np.array([x+w/2,y+h/2]);half=np.array([w/2,h/2])
        absxy=np.abs(p-center)
        radius=max(0,min(half.min(),float(np.min(np.sum(half-absxy,axis=1)))/(2-math.sqrt(2))))
        if radius<.8:radius=0
        delta=absxy-half+radius
        dist=np.linalg.norm(np.maximum(delta,0),axis=1)+np.minimum(delta.max(1),0)-radius
        if max(abs(dist))<.49 and (radius==0 or min(w,h)>2*radius+1):
            attr=params(x=x,y=y,width=w,height=h)
            if radius:attr.update(params(rx=radius,ry=radius))
            return setshape('rect',attr)
    if len(p)<15 or not 2<=d.count('C')<=16:return
    (cx,cy),(a,b),angle=cv2.fitEllipse(p.astype('float32'))
    a,b=a/2,b/2
    if not 2.5<=min(a,b)<=max(a,b)<=math.hypot(w,h)*.55:return
    if b>a:a,b,angle=b,a,angle+90
    angle=(angle+90)%180-90
    if abs(angle)<.25:angle=0
    rad=math.radians(angle);c,s=math.cos(rad),math.sin(rad)
    uv=(p-[cx,cy])@np.array([[c,-s],[s,c]])
    if abs(a-b)<min(.5,.035*a):a=b=(a+b)/2
    # Reject arcs, corners, dents and skewed ovals, even if their bounding boxes match.
    sample=uv/[a,b];rho=np.linalg.norm(sample,axis=1)
    err=abs(rho-1)*rho/np.maximum(1e-8,np.linalg.norm(sample/[a,b],axis=1))
    if max(err)>min(.95,.27+.03*b) or np.mean(err)>.29:return
    if abs(cv2.contourArea(p.astype('float32'))/(math.pi*a*b)-1)>.036:return
    if a==b:return setshape('circle',params(cx=cx,cy=cy,r=a))
    if angle:el.set('transform',f'rotate({num(angle)} {num(cx)} {num(cy)})')
    return setshape('ellipse',params(cx=cx,cy=cy,rx=a,ry=b))

def stabilize(entries,n,w,h):
    # Only equalise complete, nearly identical cyclic sets at the canvas centre.
    if not n:return 0
    rings=[]
    for el,box in entries:
        if kind(el) not in ('ellipse','circle'):continue
        x,y=[float(el.get(k)) for k in ('cx','cy')]
        radius=math.hypot(x-w/2,y-h/2)
        if radius<4:continue
        th=math.degrees(math.atan2(y-h/2,x-w/2))
        size=[float(el.get(k,el.get('r'))) for k in ('rx','ry')]
        angle=float((el.get('transform') or 'rotate(0 0 0)')[7:].split()[0])
        key=np.array([radius,*size])
        for old,col,t,items in rings:
            if np.max(abs(key-old))<1.15 and col==el.get('fill') and kind(el)==t:break
        else:
            items=[];rings.append((key,el.get('fill'),kind(el),items))
        items.append((th,key,el,angle))
    changed=0
    for _,_,typ,items in rings:
        if len(items)!=n:continue
        items.sort(key=lambda x:x[0])
        step=360/n
        phase=np.mean([th-i*step for i,(th,*_) in enumerate(items)])
        radius,a,b=np.mean([k for _,k,_,_ in items],axis=0)
        if any(abs(th-i*step-phase)*radius*math.pi/180>.9 for i,(th,*_) in enumerate(items)):continue
        angles=np.array([angle-th for th,_,_,angle in items])
        diff=(angles-angles[0]+90)%180-90
        if typ=='ellipse' and max(abs(diff))*a*math.pi/180>1.3:continue
        offset=angles[0]+np.mean(diff)
        for i,(_,_,el,_) in enumerate(items):
            ang=phase+i*step;u=math.radians(ang)
            cx=w/2+math.cos(u)*radius;cy=h/2+math.sin(u)*radius
            el.attrib.update(params(cx=cx,cy=cy))
            if typ=='ellipse':
                el.attrib.update(params(rx=a,ry=b))
                el.set('transform',f'rotate({num(ang+offset)} {num(cx)} {num(cy)})')
            else:el.set('r',num(a))
            changed+=1
    return changed

def areas(a,w,h,entries):
    if a.zones:
        data=json.loads(a.zones.read_text()); zones=[]
        for item in data:
            x,y,bw,bh=map(float,item['box'])
            if not (0<=x<x+bw<=w+.001 and 0<=y<y+bh<=h+.001):raise ValueError('分区超出画板')
            zones.append((item['name'],(x,y,x+bw,y+bh)))
        if len(zones)!=len(set(name for name,b in zones)):raise ValueError('分区名称重复')
        if any(intersects(b,c,-.01) for i,(_,b) in enumerate(zones) for _,c in zones[:i]):raise ValueError('分区不能交叠')
        return zones,'指定分区'
    if a.grid:
        rows,cols=map(int,a.grid.lower().split('x'))
        return [('分区 %02d'%(i*cols+j+1),(j*w/cols,i*h/rows,(j+1)*w/cols,(i+1)*h/rows)) for i in range(rows) for j in range(cols)],'网格'
    if a.mode in ('diagram','auto','packaging'):
        boxes=[b for el,b in entries if kind(el)=='rect' and .022*w*h<span(b)<.81*w*h]
        boxes=sorted([b for b in boxes if not any(within(b,c) and span(c)>span(b) for c in boxes)],key=lambda b:(round(b[1]/8),b[0]))
        if 2<=len(boxes)<=64 and not any(intersects(b,c,-.1) for i,b in enumerate(boxes) for c in boxes[:i]):
            return [('分区 %02d'%(i+1),b) for i,b in enumerate(boxes)],'自动面板'
    return [],'整体'

def group(parent,label,id):
    return ET.SubElement(parent,tag('g'),{'id':id,'data-name':label})
def components(layer,items):
    # Join overlapping bounding boxes transitively. Preserve z-order within every component.
    if len(items)>1800:
        layer.extend(e for e,b in items);return
    parents=list(range(len(items)))
    def find(i):
        while parents[i]!=i:
            parents[i]=parents[parents[i]];i=parents[i]
        return i
    for i,(_,box) in enumerate(items):
        for j in range(i):
            if intersects(box,items[j][1],.15):parents[find(i)]=find(j)
    bins=collections.defaultdict(list)
    for i,(el,b) in enumerate(items):bins[find(i)].append(el)
    for j,parts in enumerate(bins.values()):
        if len(parts)==1:layer.append(parts[0]);continue
        group(layer,'组合 %02d'%(j+1),layer.get('id')+'-g%d'%(j+1)).extend(parts)

def organize(root,entries,zones,report):
    _,_,w,h=size(root)
    bucket=collections.defaultdict(list); bg=[];other=[]
    for i,(e,b) in enumerate(entries):
        if i==0 and span(b)>=.995*w*h and kind(e)=='rect':
            bg.append(e);continue
        match=next((j for j,(_,r) in enumerate(zones) if within(b,r,.9)),None)
        if match is None and any(intersects(b,r,-.5) for _,r in zones):other.append(e)
        bucket[match].append((e,b))
    if other:
        report['warnings'].append('有跨区图形，保留原堆叠关系，按整体编组；可调整 --zones 后重跑')
        bucket={None:[(e,b) for e,b in entries if e not in bg]}
    for e in list(root):
        if kind(e)=='g' or kind(e) in shapes:root.remove(e)
    if bg:group(root,'背景','vp-bg').extend(bg)
    for j,items in sorted(bucket.items(),key=lambda pair:-1 if pair[0] is None else pair[0]):
        name=zones[j][0] if j is not None else ('其他' if zones and not other else '画面')
        layer=group(root,'图形 · '+name,'vp-art-'+str(j if j is not None else 'all'))
        if j is not None and items and kind(items[0][0])=='rect' and span(items[0][1])>.64*span(zones[j][1]):
            layer.append(items[0][0]);items=items[1:]
        components(layer,items)
    return root

def textlayers(root,zones):
    # Only newly created, top-level live labels are rehomed. Authored SVG internals stay intact.
    bins={}
    for el in sorted(list(root),key=lambda e:float(e.get('y',0)) if kind(e)=='text' and e.get('id','').startswith('live-') else 0):
        if kind(el)!='text' or not el.get('id','').startswith('live-'):continue
        x,y=float(el.get('x')),float(el.get('y'))
        i=next((j for j,(name,b) in enumerate(zones) if within((x,y,x,y),b)),None)
        if i not in bins:
            name=zones[i][0] if i is not None else '标签'
            bins[i]=group(root,'文字 · '+name,'vp-text-'+str(i if i is not None else 'all'))
        root.remove(el);bins[i].append(el)
    for layer in bins.values():root.remove(layer)
    for i in sorted(bins,key=lambda k:-1 if k is None else k):root.append(bins[i])

def refine(root,a,out,ref,report):
    import cv2
    _,_,w,h=size(root)
    if a.mode in ('detail','center','ink') or a.group=='nested' or a.method!='overlapping':return root,[]
    if any(kind(e)=='g' and set(e.attrib)-{'id','data-name'} or e.get('transform') for e in root.iter()):return root,[]
    count=sum(kind(e) in shapes for e in root.iter())
    if count>3000:
        report['warnings'].append('超过 3000 个对象，保留原描摹分组，按物件拆稿可分区细化')
        return root,[]
    draft=copy.deepcopy(root);entries=[];fits=collections.Counter()
    for e in draft.iter():
        if kind(e) not in shapes: continue
        p=points(e)
        if p is None:
            report['warnings'].append('遇到非标准路径，保留原分组');return root,[]
        b=bounds(p)
        if kind(e)=='path' and not a.no_fit:
            new=fit(e,p,b)
            if new:fits[new]+=1
        entries.append((e,b))
    zones,mode=areas(a,w,h,entries)
    cyclic=stabilize(entries,a.symmetry,w,h)
    organize(draft,entries,zones,report)
    file=out/'candidates'/'refit.svg'
    write(draft,file);render(file,file.with_suffix('.png'),ref.width)
    old=out/'candidates'/(report['selected']+'.png')
    after=Image.open(file.with_suffix('.png')).convert('RGBA')
    delta=metrics(Image.open(old).convert('RGBA'),after)
    measured=metrics(ref,after,(255,255,255) if a.white!='keep' else None)
    baseline=report['options'][report['selected']]
    ok=delta['mae']<=1.2 and delta['over31_pct']<=.7 and measured['mae']<=baseline['mae']+.45
    report['geometry']=dict(fitted=dict(fits),symmetry=cyclic,method=mode,zones=len(zones),difference=delta,accepted=ok)
    if a.symmetry and not cyclic:report['warnings'].append('未发现符合容差的完整旋转组，保留原位置')
    if not ok:
        report['warnings'].append('几何优化回渲偏差过大，已回退原轮廓')
        return root,zones
    return draft,zones
