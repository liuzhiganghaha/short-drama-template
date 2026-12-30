"""从项目根执行。只在临时目录建单、取证、修改反例和签收，输出 JSON。"""
from copy import deepcopy
import json
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
S=ROOT/'.agents/skills/ai-director/scripts'
A=HERE.parent/'节拍验收'
BEAT=S/'节拍.py'
SAMPLE=A/'自然委托'
ENV={k:v for k,v in os.environ.items() if k not in ('AI_DIRECTOR_LIBRARY','AI_DIRECTOR_TRACE')}
checks=[]


def check(name,value):
    if not value:
        raise AssertionError(name)
    checks.append(name)


def run(*args,ok=True,env=ENV):
    p=subprocess.run([sys.executable,'-B',*args],capture_output=True,text=True,env=env,timeout=120)
    if (p.returncode==0)!=ok or 'Traceback' in p.stderr:
        raise AssertionError(str(args)+' '+p.stdout[-360:]+' '+p.stderr[-360:])
    return json.loads(p.stdout)


def save(path,d):
    path.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf8')


def verify(temp):
    path=temp/'场七.json'
    folder=temp/'.场七-实查'
    source=SAMPLE/'原戏.md'
    draft=SAMPLE/'交稿.md'
    sample=json.loads((HERE/'场七示例.json').read_bytes())
    def call(verb,*extra,ok=True,env=ENV):
        args=['--稿件',draft] if verb=='核对' else []
        return run(BEAT,verb,path,'--原戏',source,*args,*extra,ok=ok,env=env)

    subprocess.run([sys.executable,'-B',BEAT,'建单',temp/'新单.json','--场','场七','--原戏',source],
                   env=ENV,check=True,capture_output=True)
    check('建单默认整场', '整场' in json.loads((temp/'新单.json').read_bytes()))
    auto=deepcopy(sample)
    for b in auto['节拍']:
        b.pop('精读',None)
    save(path,auto)
    preview=call('预览')
    check('预览无证明文件',not folder.exists() and '原文集' not in preview)
    check('首拍跨层且动态选读',len(preview['节拍'][0]['建议精读']) in range(5,9)
          and any(k.startswith('MIX_') for k in preview['节拍'][0]['建议精读']))
    check('第三拍三层同选',len({k.split('_')[0] if k.startswith(('MIX_','SEQ_')) else '基础'
                        for k in preview['节拍'][2]['建议精读']})==3)
    check('预览不得交稿','缺本拍实查' in str(call('核对',ok=False)['错误']))
    save(path,sample)
    start=time.perf_counter()
    evidence=call('检索')
    elapsed=time.perf_counter()-start
    check('全场与八拍分别实查',len(list(folder.glob('*.json')))==9 and len(evidence['节拍'])==8)
    check('十六方向完整',len({x['方向'] for x in evidence['方向检查']})==16)
    check('结构有镜序与组合',{k.split('_')[0] for k in evidence['整场']['结构参考']}=={'SEQ','MIX'})
    check('尊重明确精读',evidence['节拍'][0]['实读']==sample['节拍'][0]['精读'])
    check('只有一个命中不凑数',len(evidence['节拍'][4]['实读'])==1)
    check('声音联想可追溯',any(x['方向']=='声音设计' and x['触发原句'] in sample['节拍'][-1]['原戏']
          and x['线索'] for x in evidence['节拍'][-1]['联想']))
    check('否定不生视角线索',not any(x['方向']=='视角' for x in evidence['节拍'][4]['联想']))
    refs=[item for row in [evidence['整场'],*evidence['节拍']] for item in row['正文'].values()]
    check('正文按卡去重，分支独立',len(evidence['原文集'])<len(refs) and all(
        item['原文见'] in evidence['原文集'] and '原文' not in item and item.get('选定用法') for item in refs))
    report=call('核对')
    check('完整签收与呼应',report['结论']=='通过' and len(report['重复提醒'])==2)
    first=temp/'签收.json'
    save(first,report)
    def reject(name,why,change):
        new=deepcopy(sample)
        change(new['节拍'][0])
        save(path,new)
        result=call('核对',ok=False)
        check(name,why in str(result['错误']))
    reject('重要揭示不足三案','三套方案',lambda b:b['比较'].pop(0))
    reject('重复手段不算三案','主要手段须有区别',lambda b:b['比较'][0].update(主要手段=b['比较'][1]['主要手段']))
    reject('缺少删减检验','删减检验',lambda b:b.pop('删减检验'))
    idea=evidence['节拍'][0]['联想'][0]['线索'][0]['用法']
    reject('联想不可直接采用','未在本拍展开',lambda b:b['比较'][0].update(用法=idea))
    reject('等级变化要求重查','缺本拍实查',lambda b:b.update(等级='高潮'))
    save(path,sample)
    allproof={f.name:f.stat().st_mtime_ns for f in folder.glob('*.json')}
    local=call('检索','--只查','B06')
    check('只重查受影响节拍',len(local['节拍'])==1 and all(f.stat().st_mtime_ns==allproof[f.name]
          for f in folder.glob('*.json') if not f.name.startswith('B06-')))
    whole=next(folder.glob('整场-*.json'))
    raw=whole.read_bytes()
    edited=json.loads(raw)
    edited['正文'].clear()
    save(whole,edited)
    check('结构参考篡改被拒','没有正文' in str(call('核对',ok=False)['错误']))
    whole.write_bytes(raw)
    # 同一素材改场号，专测跨场记录和提示，不作为两场独立创作。
    sample['场']='场八'
    save(path,sample)
    second=call('检索','--前场',first)
    check('前场记忆可见','声音设计·鞋声标记距离' in second['前场已用'])
    second=call('核对','--前场',first)
    check('跨场提示不阻止母题',any(x['上次'][0]=='场七' and x['本次'][0]=='场八'
                                 for x in second['跨场盘点']['重复提醒']))
    secondfile=temp/'第二场.json'
    save(secondfile,second)
    stats=run(S/'选法.py',first,secondfile)
    check('全库盘点不重复累计',len(stats['未命中卡'])+len(stats['卡片'])==277 and
          stats['分库']['声音设计']['命中']==2*report['统计']['分库']['声音设计']['命中'])
    kitchen=json.loads((A/'递面皮/厨房.json').read_bytes())
    kitchen['整场']=dict(构思='重复递面皮，接应落空才看空座。',重点=['场面调度'],
                       检索单=dict(directorial_intent=dict(intention=dict(主目的='表现缺席'))))
    kitchen['节拍'][0].update(删减检验='去掉停手再切，会在动作落空之前先看见空座。')
    kp=temp/'厨房.json'
    save(kp,kitchen)
    src=A/'递面皮/原戏.md'
    run(BEAT,'检索',kp,'--原戏',src)
    accepted=run(BEAT,'核对',kp,'--原戏',src,'--稿件',A/'递面皮/试排.md')
    check('替代分支采用计数',accepted['统计']['卡片']['MIX_007']['采用']==1)
    # 同一角色动作可触发声场和光影联想，但负面限制仍然生效。
    idea_plan=deepcopy(kitchen)
    idea_plan.pop('底单',None)
    idea_plan['场']='试查'
    idea_plan['节拍']=[dict(编号='B01',原戏='她在窗边继续切菜，关上门。',问题='如何留住余情？',
              检索单=dict(依据=[],directorial_intent=dict(intention=dict(主目的='留有余韵'))))]
    short=temp/'原戏.md'
    short.write_text(idea_plan['节拍'][0]['原戏'],encoding='utf8')
    save(kp,idea_plan)
    result=run(BEAT,'检索',kp,'--原戏',short)
    probes=result['节拍'][0]['联想']
    check('空依据表可重放',not result['错误'])
    check('声音光影转场独立触发',{'声音设计','光影','转场'}<={r['方向'] for r in probes})
    idea_plan['节拍'][0]['检索单']['禁用']=['TRANS_004','TRANS_005']
    save(kp,idea_plan)
    filtered=run(BEAT,'预览',kp,'--原戏',short)
    check('联想继承禁用',not any(i['用法'].startswith(('TRANS_004@','TRANS_005@'))
             for r in filtered['节拍'][0]['联想'] for i in r['线索']))
    idea_plan['节拍'][0]['检索单']['检索范围']=['L2']
    save(kp,idea_plan)
    scoped=run(BEAT,'预览',kp,'--原戏',short)['节拍'][0]
    check('正式与联想都尊重限层',scoped['候选索引'] and all(k.startswith('MIX_') for k in scoped['候选索引'])
             and all(i['用法'].startswith('MIX_') for r in scoped['联想'] for i in r['线索']))
    delivery=temp/'交稿'
    shutil.copytree(A/'交稿',delivery)
    dp=delivery/'.导演核对/场七.json'
    project=json.loads(dp.read_bytes())
    project['整场']=sample['整场']
    project['节拍'][0]['删减检验']='去掉眼神会让观众认出盒子却读不到接收者。'
    project['节拍'][1]['删减检验']='去掉回步就没有顾渺先听见的依据。'
    save(dp,project)
    script=delivery/'01-导演版可拍剧本.md'
    run(BEAT,'检索',dp,'--原戏',script)
    for action in ('audit','cuts'):
        command=[sys.executable,'-B',str(S/'director.py'),action,str(delivery),'--verify-beats','--source',str(script)]
        if action=='audit':
            command.extend(['--mode','full'])
        result=subprocess.run(command,capture_output=True,text=True,env=ENV,timeout=60)
        check(action+' 整集盘点与制作输出分离',result.returncode==0 and '全稿武器库' in result.stderr
              and '全稿武器库' not in result.stdout)
    # 独立安装模拟，无外库时保留专业资料回退。
    standalone=temp/'单装'
    shutil.copytree(S.parent,standalone)
    fallback=standalone/'scripts/节拍.py'
    kitchen['节拍'][0].update(回退技法='听者带动说者')
    save(kp,kitchen)
    missing=run(fallback,'检索',kp,'--原戏',src)
    check('缺库仍有降级及专业正文',missing['节拍'][0]['状态']=='缺库' and missing['节拍'][0]['专业正文'])
    ext=run(fallback,'检索',kp,'--原戏',src,env=dict(ENV,AI_DIRECTOR_LIBRARY=str(ROOT/'导演武器库')))
    check('外库恢复独立取证',ext['节拍'][0]['状态']=='实查' and ext['原文集'])
    return dict(通过=len(checks),项目=checks,场七检索秒=round(elapsed,4),结构参考=evidence['整场']['结构参考'],
                各拍实读=[len(x['实读']) for x in evidence['节拍']],含整场展开次数=len(refs),
                独立正文=len(evidence['原文集']),方向检查=evidence['方向检查'],
                联想试查次数=sum(len(x['联想']) for x in evidence['节拍']),
                分库=report['统计']['分库'],重复提醒=report['重复提醒'])


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(verify(Path(tmp)),ensure_ascii=False,indent=2))
