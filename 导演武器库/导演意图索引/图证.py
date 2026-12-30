"""仅在明确提供本地图片路径时核对文件。画面范围和机位判断留给读图者。"""
from collections import defaultdict
from pathlib import Path

from 编目 import digest, need


def manifest(paths):
    try:
        from PIL import Image, UnidentifiedImageError
    except ImportError as exc:
        raise ValueError('登记图档需 Pillow。也可直接按画面填写图片证据并保留未核图档状态。') from exc
    entries=[]
    for i,path in enumerate(paths,1):
        p=Path(path)
        need(p.is_file(),'未找到图档 '+p.name)
        try:
            with Image.open(p) as img:
                kind=img.format
                w,h=img.size
                img.verify()
            # 复开后解码一帧，避免只认可解析的文件头。
            with Image.open(p) as img:
                img.load()
        except (OSError,UnidentifiedImageError,Image.DecompressionBombError,ValueError) as exc:
            raise ValueError(p.name+' 未完整解码，请用可读取的现场照片') from exc
        name='图'+str(i)
        entries.append(dict(编号=name,来源='图片证据',图号=name,文件名=p.name,文件摘要=digest(p),
                            原图像素=[w,h],编码=kind,内容=None,可见区域=None,可见性={},
                            机位=None,覆盖=None,尺度=None))
    return dict(版本='1.0',依据=entries,条件=[])


def compare(refs,paths):
    """按显式传入的文件复算。检索单中的文件名不会被当作磁盘路径执行。"""
    images=[r for r in refs.values() if r['类别']=='图片证据']
    need(images,'没有图片证据，模拟记录和文字推断不可核成实图')
    registered=manifest(paths)['依据']
    by_digest={v['文件摘要']:v for v in registered}
    found=defaultdict(list)
    numbers=set()
    output=[]
    for v in images:
        key=v['编号']
        tag=v['图号'].strip()
        need(tag not in numbers,key+' 图号重复')
        numbers.add(tag)
        sha=v.get('文件摘要')
        need(isinstance(sha,str) and sha in by_digest,key+' 缺文件摘要或与本次图档不符')
        f=by_digest[sha]
        for label in ['原图像素','编码']:
            if label in v:
                need(v[label]==f[label],key+' 的'+label+'不符')
        found[sha].append(tag)
        output.append(dict(编号=key,图号=tag,文件名=f['文件名'],文件摘要=sha,原图像素=f['原图像素'],编码=f['编码']))
    need(set(found)==set(by_digest),'另有图档尚未填写图片证据')
    dup=[v for v in found.values() if len(v)>1]
    return dict(记录=output,不同图档=len(found),同一文件多图号=dup,
                范围='仅比对文件与图号。同图重复标注不能充当另一机位。像素数不能证明现场尺度、拍摄方位、读图结论或实景真伪。')
