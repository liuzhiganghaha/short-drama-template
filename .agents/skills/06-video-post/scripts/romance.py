"""爱情剧逐帧调色。输入输出均为 OpenCV 的 uint8 BGR 图像。"""
import numpy as np
import cv2
import vfx_engine as fx

# 暗部与亮部的 BGR 偏移，饱和度，中间调提升，柔光，颗粒
LOOKS = {
    '海岛春日': ((5, 5, 2), (-6, 3, 7), 1.04, 8, .16, 1.3),
    '盛夏海风': ((9, 5, -4), (-4, 2, 5), 1.09, 3, .10, 1.1),
    '秋日家书': ((1, 3, 6), (-12, 2, 12), .91, 4, .14, 2.0),
    '冬日相守': ((10, 5, 0), (-2, 0, 5), .78, 1, .08, 1.6),
    '黄昏告白': ((9, 1, -2), (-10, 2, 12), 1.02, 4, .28, .7),
    '清透日常': ((3, 3, 3), (-2, 1, 3), .98, 7, .08, 0),
    '青春回忆': ((8, 9, 11), (-9, 0, 8), .83, 6, .24, 2.4),
    '都市夜色': ((7, 1, -3), (-6, 1, 7), .94, 0, .19, 1),
}

def grade(frame, look='海岛春日', strength=.7, index=0, protect=None,
          light_mask=None, bloom=None, grain=None, contrast=0.0, vignette=0.0):
    """遮罩为同尺寸二维 0~1 权重。protect=1 保留原像素，light_mask 只控制柔光。

    contrast 为中间调对比，-0.3~0.3，正值压暗暗部、提亮高光；vignette 为暗角，0~0.6。
    """
    if frame.dtype != np.uint8 or frame.ndim != 3 or frame.shape[2]!=3:
        raise ValueError('需要 uint8 BGR 三通道画面')
    if not 0 <= strength <= 1:
        raise ValueError('强度范围为 0 到 1')
    def mask(m):
        m=np.asarray(m,dtype=np.float32)
        if m.shape != frame.shape[:2] or not np.isfinite(m).all() or m.min()<0 or m.max()>1:
            raise ValueError('遮罩应与画面等大，取值 0 到 1')
        return m[...,None]
    lo,hi,sat,mid,g,n=LOOKS[look]
    g=g if bloom is None else bloom
    n=n if grain is None else grain
    if not 0<=g<=1 or not 0<=n<=10:
        raise ValueError('柔光范围 0 到 1，颗粒范围 0 到 10')
    if not -0.3 <= contrast <= 0.3:
        raise ValueError('contrast 范围为 -0.3 到 0.3')
    if not 0 <= vignette <= 0.6:
        raise ValueError('vignette 范围为 0 到 0.6')
    x=frame.astype(np.float32)
    y=cv2.cvtColor(x,cv2.COLOR_BGR2GRAY)[...,None]
    t=y/255
    # 在极亮处收敛，避免白衣和灯字染色
    tint=(1-t)*np.float32(lo)+t*np.float32(hi)
    z=y+(x-y)*sat+4*mid*t*(1-t)+tint*np.minimum(1,(1-t)*5)
    # 用暖色色域近似保护肤色，不能代替人物分割
    cr,cb=cv2.split(cv2.cvtColor(x/255,cv2.COLOR_BGR2YCrCb))[1:]
    warm=np.exp(-((cr-.59)/.085)**2-((cb-.43)/.08)**2)[...,None]
    z=x+(z-x)*(1-.55*warm)
    if g:
        area=1 if light_mask is None else mask(light_mask)
        bright=x*np.clip((y-165)/85,0,1)*area
        halo=cv2.GaussianBlur(bright,(0,0),max(1,min(frame.shape[:2])*.014))
        z+=g*halo*(1-t)*area
    if n:
        z+=fx.grain(np.full_like(frame,128),n,seed=index).astype(np.float32)-127.5
    if contrast:
        # 中间调 S 曲线，两端不过冲
        z=z+contrast*255*np.sin(2*np.pi*(np.clip(z,0,255)/255-.5))
    if vignette:
        h,w=frame.shape[:2]
        yy,xx=np.mgrid[0:h,0:w].astype(np.float32)
        r=np.sqrt(((xx-w/2)/(w/2))**2+((yy-h/2)/(h/2))**2)/np.sqrt(2)
        z=z*(1-vignette*np.clip((r-.5)/.5,0,1)**1.5)[...,None]
    mix=strength if protect is None else strength*(1-mask(protect))
    return np.clip(np.rint(x+mix*(z-x)),0,255).astype(np.uint8)
