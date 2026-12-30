"""盘点项目中按文件名可辨的图像、视频及压缩包目录。只查文件名，不打开无关技能正文。"""
from pathlib import Path
from zipfile import ZipFile, BadZipFile
from collections import Counter
import json
import os
import hashlib

ROOT=Path(__file__).resolve().parents[2]
PHOTOS=set('jpg jpeg jpe jif jfif jxl png webp heic heif avif gif bmp tiff tif dng cr2 cr3 arw raf nef exr hdr psd jp2 ppm'.split())
MEDIA=set('mov mp4 m4v avi mkv webm mxf mts'.split())
OTHER=set('svg pdf'.split())


def run():
    files=Counter()
    checked=Counter()
    found=[]
    notes=[]
    def enter(path,name):
        ext=Path(name).suffix.lower().lstrip('.')
        kind='图档' if ext in PHOTOS else '视频' if ext in MEDIA else '图示或文档' if ext in OTHER else None
        if kind:
            files[kind]+=1
            found.append(dict(路径=path,类别=kind,扩展名=ext))
    for base,subs,names in os.walk(ROOT):
        subs[:]=sorted(n for n in subs if n not in ('.git','__pycache__','node_modules','.venv','.pytest_cache'))
        for name in sorted(names):
            p=Path(base)/name
            local=p.relative_to(ROOT).as_posix()
            checked['文件']+=1
            enter(local,name)
            if p.suffix.lower() in ('.zip','.xlsx','.docx','.pptx') and not p.is_symlink():
                try:
                    with ZipFile(p) as z:
                        checked['压缩包或办公文档']+=1
                        for member in z.namelist():
                            enter(local+'!'+member,member)
                except (BadZipFile,OSError):
                    notes.append(local)
    generated=[]
    models=Path(__file__).resolve().parent/'读图演练'
    source=models/'图档来源.json'
    if source.exists():
        known=json.loads(source.read_text(encoding='utf8'))['渲染图']
        for obj in found:
            file=ROOT/obj['路径']
            if obj['类别']!='图档' or not file.is_file() or file.parent not in (models,models/'换车') or file.name not in known:
                continue
            h=hashlib.sha256(file.read_bytes()).hexdigest()
            if h==known[file.name]:
                generated.append(h)
                obj.update(来源='本次自制虚拟小馆，非现场图',为链接=file.is_symlink(),摘要=h)
    return dict(自制图路径数=len(generated),自制不同图数=len(set(generated)),其他图档路径数=files['图档']-len(generated),范围='项目根目录。文件名及已识别压缩包的一层目录，不跟随目录链接，不含版本库、虚拟环境及依赖目录。未展开嵌套压缩包或正文内编码数据。',
                检查=dict(checked),图档数=files['图档'],视频数=files['视频'],图示或文档数=files['图示或文档'],
                需人工甄别=found,未读包=notes,
                限制='仅按扩展名盘点。图片存在不能代替同场及机位确认，SVG 示意图不能作现场照片。')


if __name__=='__main__':
    print(json.dumps(run(),ensure_ascii=False,indent=2))
