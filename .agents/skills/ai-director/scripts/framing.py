"""用米制草图粗核站位和构图。36×24 毫米参考画幅，按方向旋转、居中裁切。"""
import argparse
import math
import re


def positive(value):
    n=float(value)
    if not math.isfinite(n) or n<=0:
        raise ValueError("尺寸、距离及焦距须为正的有限数")
    return n


def gate(aspect):
    w,h=map(positive,re.split(r"[:∶：/]",aspect))
    width,height=(36,24) if w>=h else (24,36)
    return min(width,height*w/h),min(height,width*h/w)


def field(aspect,metres,lens):
    return tuple(v*positive(metres)/positive(lens) for v in gate(aspect))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("aspect",help="成片比例，如 16:9")
    p.add_argument("metres",type=positive,help="观察点到主体平面垂距，米")
    p.add_argument("lens",type=positive,nargs="+",help="全画幅参考焦距，可比较多个毫米数")
    p.add_argument("--span",type=positive,nargs=2,metavar=("宽","高"),help="同一深度要纳入的宽高，含留边，米")
    p.add_argument("--depth",type=positive,nargs="+",help="其他平面到观察点垂距，米")
    a=p.parse_args()
    try:
        w,h=gate(a.aspect)
    except (ValueError,OverflowError):
        p.error("画幅请写成两个正数之比，如 16:9")
    print(f"草图估算，参考成像区域 {w:.2f} × {h:.2f} 毫米。按直线投影、正对平面计算。")
    for f in a.lens:
        print(f"\n{f:g} 毫米")
        for z in [a.metres]+(a.depth or []):
            fw,fh=field(a.aspect,z,f)
            print(f"距机位 {z:g} 米，取景约宽 {fw:.2f} 米 × 高 {fh:.2f} 米，同尺寸物体相对主平面像高 {a.metres/z:.2f} 倍")
        if a.span:
            need=max(length*f/g for length,g in zip(a.span,(w,h)))
            status="能容纳" if a.metres+1e-9>=need else "容不下"
            print(f"主平面{status}，所需距离至少约 {need:.2f} 米。仍须核遮挡和边缘余量。")
    print("只验取景。真实透视、畸变、对焦与 AI 画面须另核。")


if __name__=="__main__":
    main()
