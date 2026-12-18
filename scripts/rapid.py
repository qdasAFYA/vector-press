"""Local RapidOCR worker. Use only the selected interpreter and its packages."""
import sys, json

if __name__ == "__main__":
    from rapidocr_onnxruntime import RapidOCR
    engine=RapidOCR(intra_op_num_threads=3,inter_op_num_threads=1,
                    det_limit_type='max',det_limit_side_len=1900,max_side_len=2400)
    items,_=engine(sys.argv[1],use_cls=False)
    out=[]
    for quad,s,score in items or []:
        x,y=zip(*quad)
        w,h=max(x)-min(x),max(y)-min(y)
        out.append(dict(value=s,confidence=float(score),box=list(map(round,[min(x),min(y),w,h])),
                        slope=(y[1]-y[0])/max(1,w),font='Arial' if s.isascii() else 'PingFang SC'))
    print(json.dumps(out,ensure_ascii=False))
