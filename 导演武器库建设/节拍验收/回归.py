"""本地实调逐拍检查和导演交稿。临时副本隔离反例，原戏和证据只读。"""
import json
import os
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
SKILL=ROOT/'.agents/skills/ai-director'
BEAT=SKILL/'scripts/节拍.py'
MAIN=SKILL/'scripts/director.py'
DATA=HERE/'戒盒'
base=json.loads((DATA/'场七.json').read_text())
out=[]
env={k:v for k,v in os.environ.items() if k not in ('AI_DIRECTOR_LIBRARY','AI_DIRECTOR_TRACE')}

def write(p,v):
    p.write_text(v if isinstance(v,str) else json.dumps(v,ensure_ascii=False,indent=2),encoding='utf8')

def check(title,args,word='',ok=True):
    p=subprocess.run([sys.executable,'-B',*args],capture_output=True,text=True,env=env,timeout=100)
    log=p.stdout+p.stderr
    passed=(p.returncode==0 if ok else p.returncode!=0) and word in log and 'Traceback' not in log
    if args[1]=='cuts' and not ok:
        passed=passed and not p.stdout
    try:
        result=json.loads(p.stdout)
        note=result.get('错误') or result.get('结论')
    except ValueError:
        result={}
        note=log[:180] if ok else log[-220:]
    out.append(dict(用例=title,命令=[str(a).replace(str(ROOT)+'/','').replace(str(tmp),'临时') for a in args],
        退出码=p.returncode,核对词=word,期望成功=ok,符合预期=passed,反馈=note,输出摘要=sha256(log.encode()).hexdigest()))
    print(title,p.returncode,'符合预期' if passed else log[-350:],file=sys.stderr,flush=True)
    return result

def copy(name):
    d=tmp/name
    shutil.copytree(DATA,d)
    return d

def local(d,action='核对',tool=BEAT):
    a=[tool,action,d/'场七.json','--原戏',d/'原戏.md']
    return a+(['--稿件',d/'四镜试排.md'] if action=='核对' else [])

def proof(d,n):
    return d/'.场七-实查'/next(p.name for p in (DATA/'.场七-实查').glob(n+'-*.json')
        if json.loads(p.read_text())['现场']==base['现场'])

def cases():
    d=copy('建单')
    args=[BEAT,'建单',d/'新.json','--原戏',d/'原戏.md','--场','场七','--分界','夏宁："你也试试。"']
    check('原句分界',args,'2 拍')
    check('建单保护已填内容',args,'',False)
    check('两拍完整',local(d),'通过')
    check('只重查折返',local(d,'检索')+['--只查','B02'],'SOUND_009')
    check('不能局部签收',local(d)+['--只查','B01'],'全部节拍',False)
    for name,word in [
        ('错维','未映射'),('第一拍只查摘要','没有正文'),('第二拍只有专业页','缺本拍实查'),
        ('删除整拍','原戏覆盖不全'),('更改现场','缺本拍实查'),('跨拍复制','重放不符'),
        ('修改卡文','重放不符'),('未展开即引用','未在本拍展开'),('待核冒用','不得当成已核'),
        ('单一方案','至少比较'),('伪造引文','准确的原文'),('漏分支','缺少具体的用法摘录'),
        ('稿面不一致','落稿原句'),('无比较只读专业','没有用本拍正文'),('检索单拼错','未'),
        ('沿用掩盖新决定','有新决定'),('无效沿用','只可沿用')]:
        d=copy(name)
        path=d/'场七.json'
        obj=json.loads(path.read_text())
        a,b=obj['节拍']
        one,two=proof(d,'B01'),proof(d,'B02')
        args=local(d)
        if name=='错维':
            a['检索单']['directorial_intent']['intention']['主目的']='观众先知'
            a['回退技法']='听者带动说者'
            args=local(d,'检索')+['--只查','B01']
        elif name=='第一拍只查摘要':
            data=json.loads(one.read_text())
            data.update(正文={},进程=data['进程'][:2])
            write(one,data)
        elif name=='第二拍只有专业页':
            two.rename(d/'仅留原存档.json')
            b['降级理由']='已读专业资料'
        elif name=='删除整拍':obj['节拍'].pop()
        elif name=='更改现场':obj['现场']+='门被封死。'
        elif name=='跨拍复制':shutil.copyfile(one,two)
        elif name=='修改卡文':
            data=json.loads(two.read_text())
            data['正文']['SOUND_009@单项']['原文']+='随意改动'
            write(two,data)
        elif name=='未展开即引用':a['比较'][0]['用法']='POV_002@单项'
        elif name=='待核冒用':a['比较'][0]['判断'],a['比较'][-1]['判断']='采用','舍弃'
        elif name=='单一方案':b['比较']=b['比较'][-1:]
        elif name=='伪造引文':a['比较'][0]['原文摘录']='凭空发明的摘录'
        elif name=='漏分支':a['比较'][2].pop('用法摘录')
        elif name=='稿面不一致':b['落稿']='不存在的第三人在场'
        elif name=='无比较只读专业':b['比较']=[dict(用法='直拍',方案='全景',判断='舍弃',理由='过远'),b['比较'][-1]]
        elif name=='检索单拼错':
            b['检索单']['intnent']='拼错字段'
            b['回退技法']='听者带动说者'
            args=local(d,'检索')+['--只查','B02']
        elif name=='沿用掩盖新决定':b.update(沿用='B01',沿用理由='漏查')
        elif name=='无效沿用':obj['节拍'][0]=dict(编号='B01',原戏=a['原戏'],沿用='B02',沿用理由='尚未查过')
        write(path,obj)
        check(name,args,word,False)
    d=copy('普通延续')
    obj=json.loads((d/'场七.json').read_text())
    obj['节拍'].append(dict(编号='B03',原戏='鞋声继续远去。',沿用='B02',沿用理由='延续同一声源走远，人物和听点未变。',落稿='过了刚才停步的位置还不停'))
    write(d/'场七.json',obj)
    write(d/'原戏.md',(d/'原戏.md').read_text()+'鞋声继续远去。')
    check('普通延续有出处',local(d),'通过')

def fallback():
    d=copy('缺库')
    tool=tmp/'单装/ai-director/scripts/节拍.py'
    shutil.copytree(SKILL,tool.parents[1])
    p=d/'场七.json'
    obj=json.loads(p.read_text())
    b=obj['节拍'][1]
    obj['节拍']=[b]
    write(d/'原戏.md',b['原戏'])
    b.update(回退技法='听者带动说者',降级理由='独立包没有外部知识库，用专业资料核对听者能否看到信号。',
        比较=[dict(用法='专业资料',方案='靠夏宁停步时的眼神带出问句',判断='舍弃',理由='顾渺没有回头，不能读到她的眼神。',原文摘录='背对的人不能读到无声动作'),b['比较'][-1]])
    b.pop('精读')
    write(p,obj)
    check('未取证不能降级',local(d,tool=tool),'缺本拍实查',False)
    check('独立包缺库实读专业页',local(d,'检索',tool),'专业正文')
    check('降级明确列示',local(d,tool=tool),'降级交付')
    check('外库恢复需重查',local(d),'重放不符',False)

def delivery():
    d=tmp/'交稿'
    shutil.copytree(HERE/'交稿',d)
    src=d/'01-导演版可拍剧本.md'
    audit=[MAIN,'audit',d,'--mode','full','--source',src]
    script=[MAIN,'audit',src,'--mode','script','--source',src]
    cuts=[MAIN,'cuts',d,'--source',src]
    plan=d/'.导演核对/场七.json'
    real=plan.read_text()
    plan.rename(d/'备存.json')
    check('只看旧稿结构',audit+['--仅结构'],'未签收')
    check('禁止降为结构导出',cuts+['--仅结构'],'仅结构不能',False)
    for name,cmd in [('剧本',script),('整稿',audit),('导出',cuts)]:
        check(name+'日常免签收',cmd)
        cmd.append('--verify-beats')
        check(name+'缺清单',cmd,'缺节拍清单',False)
    check('原镜提取',[MAIN,'extract',d,'场七','04'],'顾渺')
    check('初看',[MAIN,'view',d,'1'],'温禾')
    check('映射',[MAIN,'map',d],'场七')
    write(plan,real)
    record=proof(plan.parent,'B02')
    record.rename(d/'第二拍备份.json')
    check('结构合格但漏查第二拍',audit,'B02 缺本拍实查',False)
    check('漏查第二拍禁止输出剪辑单',cuts,'B02 缺本拍实查',False)
    (d/'第二拍备份.json').rename(record)
    obj=json.loads(real)
    del obj['节拍'][0]['镜头']['2']
    write(plan,obj)
    check('少一镜',audit,'未核镜次 2',False)
    write(plan,real)
    check('独立剧本',script,'结构通过')
    check('整稿逐镜',audit,'4 镜')
    check('剪辑导出',cuts,'成片 32 秒')
    shot=d/'逐场导演稿/场七.md'
    write(shot,shot.read_text().replace('鞋跟两声渐远','鞋跟两声变近'))
    check('稿变未更新落点禁止导出',cuts,'镜 4 缺实际',False)
    write(shot,shot.read_text().replace('这么快？','怎么了？'))
    check('原对白保护',audit,'对白第',False)

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as folder:
        tmp=Path(folder)
        cases()
        fallback()
        delivery()
    print(json.dumps(out,ensure_ascii=False,indent=2))
    sys.exit(int(not all(x['符合预期'] for x in out)))
