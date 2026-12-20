"""以第一段 SDR 视频为基准，估计固定的 YUV 校正并只处理第二段。"""
import argparse
import subprocess as sp
import re
import shutil
from pathlib import Path
import tempfile
import numpy as np

def binary():
    exe=shutil.which("ffmpeg")
    if not exe:
        from imageio_ffmpeg import get_ffmpeg_exe
        exe=get_ffmpeg_exe()
    return exe

def ff(*args, capture=False):
    return sp.run([binary(),"-hide_banner","-nostdin","-loglevel","error",*args],
                  stdout=sp.PIPE if capture else None,check=True).stdout

def stats(path, span):
    # 小尺寸抽样，逐帧统计后取中位数，避免单帧闪光影响整组。
    start,end=span
    if not 0<=start<end:
        raise ValueError("采样时间必须满足 0 ≤ 起点 < 终点")
    raw=ff("-ss",str(start),"-i",path,"-t",str(end-start),"-map","0:v:0",
           "-vf","fps=4,scale=160:90:out_range=tv,format=yuv444p",
           "-frames:v","240","-f","rawvideo","-",capture=True)
    if not raw:
        raise ValueError(f"{path} 采样区间无画面")
    rows=[]
    for y,u,v in np.frombuffer(raw,np.uint8).reshape(-1,3,90,160):
        m=(y>22)&(y<230)
        if m.sum()<500:
            continue
        low,mid,high=np.percentile(y[m],[10,50,90])
        rows.append([mid,high-low,np.mean(u[m]),np.mean(v[m]),
                     np.std(u[m]),np.std(v[m])])
    if not rows:
        raise ValueError("有效中间调不足，请改选时间段")
    return np.median(rows,axis=0)

def fit(ref,src,strength):
    if not 0<=strength<=1:
        raise ValueError("强度应在 0 到 1 之间")
    # 亮度按中位数和分位距匹配，色度共用增益，限制不同构图造成的误校正。
    contrast=np.clip((ref[1]+12)/(src[1]+12),.8,1.22)
    sat=np.clip((ref[4:].sum()+16)/(src[4:].sum()+16),.8,1.2)
    gain=1+strength*(np.array([contrast,sat,sat])-1)
    a,b=ref[[0,2,3]],src[[0,2,3]]
    offset=strength*np.clip(a-b,[-24,-10,-10],[24,10,10])+b*(1-gain)
    return gain,offset

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('reference','target'):
        p.add_argument(key,type=Path)
        p.add_argument('--'+key+'-range',type=float,nargs=2,default=(0,60))
    p.add_argument('--strength',type=float,default=.65)
    p.add_argument('--output',type=Path,help='独立 MP4，省略则只分析')
    p.add_argument('--apply',nargs=2,type=float,help='仅校正目标片的指定秒段')
    args=p.parse_args()
    for path in (args.reference,args.target):
        if not path.is_file():
            p.error(f'找不到文件 {path}')
        probe=sp.run([binary(),
                      '-hide_banner','-i',path],stderr=sp.PIPE,text=True).stderr
        if re.search(r'Video:.*(bt2020|smpte2084|arib-std-b67|yuvj|[(]pc[,)]|10le|12le)',probe):
            p.error('仅支持普通 8 位有限范围 SDR，请先统一色彩空间')
    a=stats(args.reference,args.reference_range)
    b=stats(args.target,args.target_range)
    g,k=fit(a,b,args.strength)
    print('参考及目标的亮度中位数、明暗跨度、UV均值和标准差',a.round(2),b.round(2))
    print('YUV 增益',g.round(4),'偏移',k.round(3))
    out=args.output
    if not out:
        return
    if out.suffix.lower()!='.mp4' or out.exists():
        p.error('输出须为尚不存在的 MP4 文件')
    lut='lutyuv='+':'.join(f"{ch}='clip(val*{v:.8f}+({d:.8f}),16,{hi})'"
                         for ch,v,d,hi in zip('yuv',g,k,[235,240,240]))
    if args.apply:
        start,end=args.apply
        if not 0<=start<end:
            p.error('校正区间无效')
        lut+=f":enable='gte(t,{start})*lt(t,{end})'"
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as folder:
        tmp=Path(folder)/'校色.mp4'
        ff('-i',args.target,'-map','0:v:0','-map','0:a?','-vf',lut,
           '-c:v','libx264','-crf','16','-preset','fast','-pix_fmt','yuv420p',
           '-fps_mode','passthrough','-c:a','copy','-movflags','+faststart',tmp)
        out.hardlink_to(tmp)
    print('已导出',out)

if __name__=='__main__':
    main()
