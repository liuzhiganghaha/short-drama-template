"""不执行单元格里的 shell 文本。逐格取底表，白名单命令用参数数组复跑并核对。"""
from pathlib import Path
import hashlib
import json
import re
import shlex
import subprocess
import sys
from xml.etree import ElementTree as ET
from zipfile import ZipFile

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
ROOT=BASE.parent
BOOK=BASE/'建设与验收台账.xlsx'
OLD='导演武器库/导演意图索引/检索.py'


def sheets():
    out={}
    with ZipFile(BOOK) as z:
        strings=[''.join(s.itertext()) for s in ET.fromstring(z.read('xl/sharedStrings.xml'))]
        for i,node in enumerate(ET.fromstring(z.read('xl/workbook.xml')).find('{*}sheets'),1):
            rows=out[node.get('name')]=[]
            sheet=ET.fromstring(z.read('xl/worksheets/sheet%d.xml'%i))
            for row in sheet.find('{*}sheetData'):
                values=[]
                for cell in row.findall('{*}c'):
                    n=ord(cell.get('r')[0])-65
                    v=cell.findtext('{*}v','')
                    values+=['']*(n-len(values))
                    values.append(strings[int(v)] if cell.get('t')=='s' else v)
                rows.append(values)
    return out


def old_run(row):
    code,subject,amount,expected,ref,note,line,*_=row
    args=shlex.split(line)
    if args[:3]!=['python3','-B',OLD] or '--更新索引' in args:
        raise ValueError('非只读指令 '+line)
    result=subprocess.run([sys.executable,*args[1:]],cwd=ROOT,text=True,capture_output=True)
    raw=(result.stdout+result.stderr).strip()
    ids=re.findall(r'^L\d ([A-Z_]+_\d+)',raw,re.M)
    okay=result.returncode==int(expected)
    if amount.isdigit():
        count=re.search(r'找到 (\d+) 项',raw)
        okay=okay and bool(count) and count[1]==amount and ids==re.findall(r'[A-Z_]+_\d+',ref)
    elif amount=='展开':
        okay=okay and all(''.join(t.split()) in ''.join(raw.split()) for t in ref.split(' / '))
    else:
        okay=okay and '未知标签维度' in raw
    return dict(编号=code,问题=subject,参数=args[3:],退出=result.returncode,命中=ids,
                输出摘要=hashlib.sha256(raw.encode()).hexdigest(),原始输出=raw,符合=okay)


if __name__=='__main__':
    report=[old_run(r) for r in sheets()['命令实测'][3:]]
    failures=[r['编号'] for r in report if not r['符合']]
    print(json.dumps(dict(复现=len(report)-len(failures),差异=failures,命令=report),ensure_ascii=False,indent=2))
    sys.exit(int(bool(failures)))
