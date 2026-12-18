"""Extract editable type only over verified flat pixels. All boxes use upright image pixels."""
from pathlib import Path
import sys,os,json,subprocess,shutil,importlib.util,tempfile,functools
from PIL import Image,ImageFont
from vector_press import save
HERE=Path(__file__).resolve().parent

def read_ocr(image):
    supplied=os.environ.get('VP_OCR_PYTHON')
    choices=[]
    if supplied: choices.append(('RapidOCR',[supplied,'-B',HERE/'rapid.py',image]))
    if importlib.util.find_spec('rapidocr_onnxruntime'): choices.append(('RapidOCR',[sys.executable,'-B',HERE/'rapid.py',image]))
    errors=[]
    with tempfile.TemporaryDirectory() as d:
        for engine,cmd in choices+[('Apple Vision',[Path(d)/'vision',image])]:
            try:
                if engine=='Apple Vision':
                    subprocess.run(['/usr/bin/clang','-fobjc-arc','-framework','Foundation','-framework','Vision',
                                    '-framework','CoreText','-framework','CoreGraphics','-framework','ImageIO',
                                    HERE/'vision.m','-o',cmd[0]],capture_output=True,check=True,timeout=55)
                r=subprocess.run(cmd,capture_output=True,text=True,timeout=150,check=True)
                return json.loads(r.stdout.strip().splitlines()[-1]),engine
            except (OSError,subprocess.SubprocessError,ValueError,IndexError) as e:
                errors.append(engine+' '+str(getattr(e,'returncode','unavailable')))
    raise ValueError('离线 OCR 不可用。指定 VP_OCR_PYTHON、--labels 或 --ocr off。'+' / '.join(errors))

@functools.lru_cache(maxsize=8)
def face(name,bold):
    arial=Path('/System/Library/Fonts/Supplemental')
    path=arial/('Arial Bold.ttf' if bold else 'Arial.ttf')
    if name=='PingFang SC':
        path=next(Path('/System/Library/AssetsV2/com_apple_MobileAsset_Font8').glob('*/AssetData/PingFang.ttc'),arial/'Arial Unicode.ttf')
        if path.suffix=='.ttc':
            for i in range(60):
                try: f=ImageFont.truetype(str(path),100,index=i)
                except OSError: break
                if f.getname()==(name,'Semibold' if bold else 'Regular'): return f
    return ImageFont.truetype(str(path),100)

def place(row,arr,used,threshold,manual):
    import numpy as np
    value=row['value'].strip()
    if not value or row.get('skip'): return '未选用'
    if not manual and (row.get('confidence',0)<threshold or len(value)<2 or not any(c.isalnum() for c in value)):
        return '低置信或单字符'
    if abs(row.get('slope',0))>.10: return '倾斜文字'
    h,w=arr.shape[:2];x,y,bw,bh=[round(v) for v in row['box']]
    if bh<6 or bw<4 or x+bw<=0 or y+bh<=0 or x>=w or y>=h:return '区域过小或越界'
    pad=max(2,min(9,round(bh*.075)))
    l,t,r,b=max(0,x-pad),max(0,y-pad),min(w,x+bw+pad),min(h,y+bh+pad)
    # Distinct lines often have intersecting OCR rectangles. Split in the blank gutter.
    if 'limits' in row:
        t=max(t,row['limits'][0]);b=min(b,row['limits'][1])
    if b-t<6 or r-l<4:return '区域过小'
    if used[t+1:b-1,l+1:r-1].any():return '文字区域重叠'
    pix=arr[t:b,l:r]
    ring=np.concatenate([pix[0],pix[-1],pix[:,0],pix[:,-1]]).astype('int16')
    bg=np.median(ring,axis=0).astype('int16')
    if bg[3]!=255 or abs(ring-bg).max()>12 or pix[:,:,3].min()!=255:return '非纯底、触边或透明'
    diff=np.abs(pix.astype('int16')-bg).max(2)
    contrast=int(np.percentile(diff,98))
    if contrast<25:return '反差不足'
    ys,xs=np.where(diff>max(10,contrast*.32))
    if len(xs)<10 or len(xs)>pix.shape[0]*pix.shape[1]*.65:return '笔画占比异常'
    fg=np.median(pix[diff>=contrast*.94],axis=0)
    vec=fg[:3]-bg[:3]; ink=pix[:,:,:3].astype('float32')-bg[:3]
    residual=ink-(np.sum(ink*vec,axis=2)/max(1,float(np.sum(vec*vec)))).clip(0,1)[:,:,None]*vec
    if np.percentile(np.abs(residual).max(2),99)>16:return '多色或图文交叠'
    ax,ay=int(xs.min()),int(ys.min()); aw,ah=int(xs.max())-ax+1,int(ys.max())-ay+1
    if ah<5:return '字高过小'
    font=row.get('font') or ('Arial' if value.isascii() else 'PingFang SC')
    try:
        f=face(font,row.get('weight')=='bold')
        x0,y0,x1,y1=f.getbbox(value,anchor='ls')
        mask=f.getmask(value,mode='L').getbbox()
        if mask:
            x0,y0,x1,y1=x0+mask[0],y0+mask[1],x0+mask[2],y0+mask[3]
        mw,mh=x1-x0,y1-y0
        offset=y1;side=(x0+x1-f.getlength(value))/2
    except (OSError,AttributeError):
        _,y0,mw,mh=row.get('metrics',[0,-12,len(value)*(55 if value.isascii() else 100),80])
        offset=-y0;side=0
    if mw<=0 or mh<=0:return '字体测量失败'
    sy=ah/mh; sx=aw/mw
    if not manual and not .58<sx/sy<1.65:return '字体宽高差异过大'
    scale=min(sx,sy*1.08)
    meta=dict(value=value,x=round(l+ax+aw/2-side*scale,3),y=round(t+ay+ah-offset*scale,3),
              size=round(100*scale,3),font=font,weight=row.get('weight','normal'),anchor='middle',
              fill=row.get('fill','#%02x%02x%02x'%tuple(map(int,fg[:3]))))
    meta.update(row.get('style',{}))
    row['live']=meta
    row['ink_box']=[l+ax,t+ay,aw,ah]
    used[t+ay:t+ay+ah,l+ax:l+ax+aw]=True
    pix[:]=bg
    return '已复建'

def prepare(ref,out,a,report):
    import numpy as np
    original=out/'upright.png'
    ref.save(original)
    if a.labels:
        raw=json.loads(a.labels.read_text())
        if isinstance(raw,dict):
            if raw.get('sha256') and raw['sha256']!=report['sha256']:raise ValueError('标签清单与源稿不匹配')
            raw=raw['rows']
        rows,engine=raw,'校对清单'
    else: rows,engine=read_ocr(original)
    pix=np.array(ref); used=np.zeros(pix.shape[:2],bool)
    live=[]
    for row in rows:
        x,y,w,h=row['box'];lo=0;hi=pix.shape[0]
        for other in rows:
            if other is row or other.get('skip') or other.get('confidence',1)<a.confidence:continue
            u,v,s,t=other['box']
            if min(x+w,u+s)-max(x,u)<.3*min(w,s):continue
            if v>y+h*.55:hi=min(hi,round((v+y+h)/2))
            if y>v+t*.55:lo=max(lo,round((y+v+t)/2))
        row['limits']=[lo,hi]
    for row in rows:
        row.pop('live',None);row.pop('ink_box',None)
        row['status']=place(row,pix,used,a.confidence,bool(a.labels and row.get('confirmed',False)))
        if 'live' in row: live.append(row['live'])
    report['ocr']=dict(engine=engine,found=len(rows),accepted=len(live),skipped=len(rows)-len(live))
    save(dict(sha256=report['sha256'],rows=rows),out/'labels.json')
    if rows:report['warnings'].append(f'识别 {len(rows)} 行，复建 {len(live)} 行，逐行校对 labels.json 和原稿，未复建部分保留图形')
    if a.ocr=='on' and not live:report['warnings'].append('没有安全复建的标签，检查 labels.json，勿作为活字定稿')
    clean=Image.fromarray(pix)
    clean.save(out/'artwork.png')
    original.unlink()
    return clean,live
