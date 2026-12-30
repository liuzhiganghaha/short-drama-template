"""从实际文档读取并分条执行只读示例。只允许指定脚本，不启动 shell。"""
import json
import os
import re
import shlex
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
SKILL=ROOT/'.agents/skills/ai-director'
LIB=ROOT/'导演武器库/导演意图索引'
MAINT=ROOT/'.agents/skills/arsenal-maintain'
ALLOW=[SKILL/'scripts/武器库.py',SKILL/'shared/scripts/technique.py',LIB/'拍法.py',MAINT/'scripts/核验.py']


def run():
    history=[]
    images=[]
    for doc,base in [(LIB/'使用决策检索.md',ROOT),(SKILL/'references/全能导演/武器库调用.md',SKILL),
                     (MAINT/'SKILL.md',ROOT)]:
        chunks=re.findall('```sh\\n(.*?)\\n```',doc.read_text(encoding='utf-8'),re.S)
        for block in chunks:
            args={}
            lines=iter(block.splitlines())
            for line in lines:
                if not line.strip():
                    continue
                if line[:2] in ('K=','S='):
                    k,v=line.split('=',1)
                    args['$'+k]=v
                    continue
                cmd,sep,_=line.partition(" <<'JSON'")
                data=None
                if sep:
                    rows=[]
                    for row in lines:
                        if row=='JSON':
                            break
                        rows.append(row)
                    data='\n'.join(rows)
                    json.loads(data)
                for key,value in args.items():
                    cmd=cmd.replace(key,value)
                argv=shlex.split(cmd)
                assert argv[:2]==['python3','-B'] and base/argv[2] in ALLOW and '--重建' not in argv,cmd
                if '--登记图片' in argv or '--比对图片' in argv:
                    images.append(line)
                    continue
                if data is None and '--查询' in argv:
                    f=argv[argv.index('--查询')+1]
                    assert str(f).startswith('导演武器库建设/'),f
                env=dict(os.environ)
                for var in ('AI_DIRECTOR_TRACE','AI_DIRECTOR_LIBRARY'):
                    env.pop(var,None)
                p=subprocess.run([sys.executable,*argv[1:]],cwd=base,text=True,input=data or '',capture_output=True,env=env)
                assert not p.returncode and p.stdout.strip(),(line,p.stderr[:500])
                row=dict(文档=str(doc.relative_to(ROOT)),命令=cmd,退出码=p.returncode,返回字符=len(p.stdout),
                         结果摘要=sha256(p.stdout.encode()).hexdigest())
                if data:
                    row['内联单']=json.loads(data)
                if not argv[2].endswith('technique.py'):
                    r=json.loads(p.stdout)
                    if '--核对采用' in argv:
                        row['采用结论']=r['核对结果']
                        assert r['核对结果']=='引用和可用性相符'
                    if '--镜次' in argv:
                        assert r['本镜']['要合看']['intention=视觉呼应']==[[1,4]]
                    if '节奏=紧逼' in argv:
                        assert r['最少镜组']['SEQ_032']==[[1]]
                    if '--正文' in argv:
                        assert r['原文']
                    if '--案例' in argv:
                        assert r['案例正文']
                    if data and '说完却漏' in data:
                        assert any(x['用法']=='说不回原句' for x in r['分层']['L1']['待核'])
                    if data and '"SEQ_032"' in data:
                        assert r['取段辨析']['SEQ_032']['当前不足及可选的完整镜组']['rhythm=紧逼']==[[1]]
                history.append(row)
    assert len(history)>30 and len(images)==2
    return dict(实跑命令=len(history),逐条=history,需实图的示意命令=images,
                说明='手册里的正面与反向图片命令缺实际素材。合成图读档和冲突检查另见扩展单测。')


if __name__=='__main__':
    print(json.dumps(run(),ensure_ascii=False,indent=2))
