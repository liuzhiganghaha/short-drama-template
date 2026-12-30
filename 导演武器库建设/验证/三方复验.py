"""只读冻结样本，按声明重建检索参数。不会执行存档中的命令或脚本。"""
import json
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile
from collections import Counter
from hashlib import sha256

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
INDEX=ROOT/'导演武器库/导演意图索引'
sys.path.insert(0,str(INDEX))
from 拍法库 import Library
from 检索单 import revise
from 拍法 import compare


def tasks(archive):
    read=lambda f:json.loads(archive.read(f))
    for f in sorted(archive.namelist()):
        if re.fullmatch('条件/(自由)?[A-F][0-9]{2}.json',f):
            yield '条件',Path(f).stem,read(f),None,[],0
    for line in archive.read('反查/命令.jsonl').decode().splitlines():
        row=json.loads(line)
        args=row['命令']
        which=lambda opt:read('反查/'+Path(args[args.index(opt)+1]).name)
        yield '反查',row['例'],which('--查询'),which('--基于') if '--基于' in args else None,[
            t for t in args if t=='--仅已核实'],int(args[args.index('--数量')+1]) if '--数量' in args else 3
    for name,v in read('语义/命令实证.json').items():
        args=shlex.split(v['命令'])[3:]
        lex=[t for t in args if '=' in t]
        raw=v['标准输入'] or dict(检索词=lex)
        yield '语义',name,raw,None,[t for t in args if t in ('--全匹配','--扩展')],int(args[args.index('--数量')+1])


def run(live=False):
    result={}
    checks={}
    lib=Library()
    def cli(raw,prior,flags,n,tmp):
        command=[sys.executable,'-B',str(INDEX/'拍法.py'),'--查询','-','--调试','--数量',str(n),*flags]
        if prior is not None:
            p=Path(tmp)/'原单.json'
            p.write_text(json.dumps(prior,ensure_ascii=False))
            command+=['--基于',str(p)]
        r=subprocess.run(command,input=json.dumps(raw,ensure_ascii=False),capture_output=True,text=True,cwd=ROOT)
        assert r.returncode in (0,2),r.stderr[:250]
        return json.loads(r.stdout if not r.returncode else r.stderr)
    def direct(raw,prior,flags,n):
        def search(query,**options):
            params={f[2:]:True for f in flags if f!='--仅已核实'}
            return lib.lookup_request(dict(query,**params),limit=n,debug=True,strict='--仅已核实' in flags,**options)
        try:
            if prior is None:
                return search(raw)
            first=search(prior,keep=True)
            patch=revise(prior,raw)
            second=search(patch,previous=lib.previous)
            assert {k:v for k,v in second.items() if k!='复用条件核对'}==search(patch),'增量复用不等价'
            second['变化']=compare(first,second)
            second['修订后检索单']=patch
            return second
        except (ValueError,TypeError,KeyError) as e:
            return {'错误':str(e)}
    def table(o):
        return [r for arr in o.get('核对',{}).values() for r in arr]
    archive=HERE/'独立复核/三方冻结实证.zip'
    with ZipFile(archive) as z, tempfile.TemporaryDirectory() as tmp:
        for group,n,raw,prior,flags,limit in tasks(z):
            out=direct(raw,prior,flags,limit)
            if live:
                tested=cli(raw,prior,flags,limit,tmp)
                assert out=={k:v for k,v in tested.items() if k!='受影响镜次'},(group,n,'命令行与程序结果不符')
                out=tested
            checks[group,n]=out
            report=result.setdefault(group,{})
            if '错误' in out:
                report[n]=dict(拒收=out['错误'])
                continue
            t=table(out)
            assert all((r['状态']=='排除')==bool(r['冲突']) and
                       (r['状态']=='待核')==bool(r['待核'] and not r['冲突']) for r in t)
            if '--仅已核实' in flags:
                assert all('待核' not in g for g in out['分层'].values())
            for row in t:
                for step in row.get('逐镜',[]):
                    best=next(v for v in step['路径'] if v['键']==step['选用'])
                    assert not best['冲突'] or row['冲突']
                    assert not best['待核'] or row['待核']
            report[n]=dict(计数=dict(Counter(r['状态'] for r in t)),
                           重点=[r['编号']+'@'+r['用法']+' '+r['状态'] for r in t[:6]],
                           整单冲突=out['冲突'],待核=out['待导演核对'])
            if out.get('受影响镜次'):
                report[n]['受影响镜次']=out['受影响镜次']
        # 冻结原题保持不动。复核后须有正证再放行，同时保留旧问的负结果。
        probes={}
        import copy
        for group,n,raw,prior,flags,limit in tasks(z):
            if group=='条件' and n=='A05':
                for state in ['具备','不具备']:
                    q=copy.deepcopy(raw)
                    q['依据'].append(dict(编号='戏',来源='剧情事实',内容='测试假设，确讯打断原动作 '+state))
                    q['条件'].append(dict(条件='确讯打断动作',状态=state,依据=['戏']))
                    probes['A05'+state]=(q,None)
            if group=='反查' and n in ('C10','C11'):
                # 冻结 C11 故意沿用握手的叙述，仅反转检索词。先保留原问，再换成有对应动作的实证。
                for fact in ['应邀握住','伸手后撤回']:
                    q=copy.deepcopy(raw)
                    written='两位摊主先各守一侧，右边的人听见左边打招呼却主动转开了脸。后来左边的人把手伸到中间，'+('另一人伸手握实。' if fact=='应邀握住' else '未等碰到对方，先将手缩回自己身前。')
                    q['依据'][0]['内容']=written
                    q['条件']+= [dict(条件=key,状态='具备',依据=['剧']) for key in ('多人在场','前场参照','先前回避回应',fact)]
                    probes[n+fact]=(q,None)
            if group=='反查' and n in ('I2','I5'):
                q=copy.deepcopy(raw)
                q['依据'][1]['内容']+='前镜起咳，连续的气声可接到说话者入画。'
                q['条件'].append(dict(条件='前镜有声',状态='具备',依据=['声']))
                probes[n+'有声尾']=(q,None)
            if group=='反查' and n=='G16':
                bottom=copy.deepcopy(prior)
                patch=dict(raw,范围=dict(镜次=bottom['范围'].pop('镜次')))
                probes['G16底单条件全场有效']=(patch,bottom)
        extra={}
        for key,(raw,base) in probes.items():
            out=direct(raw,base,[],3)
            if live:
                actual=cli(raw,base,[],3,tmp)
                assert out=={k:v for k,v in actual.items() if k!='受影响镜次'}
                out=actual
            extra[key]=out
    if '--检查' in sys.argv:
        for (s,n),o in checks.items():
            if s=='语义':
                if n in ['叙事=倒计时','交代交接','心理列表带检索词','心理人物项带检索词']:
                    print(n,result[s][n])
                continue
            rows=table(o)
            if s=='反查' and not (n.startswith(('F','G','C','K','H','B','I')) or n=='M8'):
                continue
            if s=='条件' and n.startswith('自由'):
                continue
            if s=='反查':rows=[r for r in rows if r['状态'] in ['可用','替代可用']]
            print(s,n,o.get('错误',''),' '.join(r['编号'][-3:]+r['用法']+r['状态'][0]+''.join('→'+t['选用'] for t in r.get('逐镜',[]) if t['选用']!='默认') for r in rows[:6]))
        return
    verified=verify(checks,table,live,extra)
    result['追加对照']={key:[{k:x.get(k) for k in ('编号','用法','状态','待核','冲突')} for x in table(out)] for key,out in extra.items()}
    result['追加输入']={key:dict(检索单=a,底单=b) for key,(a,b) in probes.items()}
    print(json.dumps(dict(档案SHA256=sha256(archive.read_bytes()).hexdigest(),方式='命令行与函数逐项比对' if live else '函数复验',
                          请求={s:len(m) for s,m in result.items() if s!='追加输入'},判据=verified,复测=result),ensure_ascii=False,indent=2))


def verify(checks,table,live,extra):
    passed=[]
    def check(ok,title):
        assert ok,title
        passed.append(title)
    def find(s,n,k=None,use=None):
        rows=table(checks[s,n])
        return [r for r in rows if k in (None,r['编号']) and use in (None,r['用法'])]
    def good(s,n,k=None,use=None):
        return [r for r in find(s,n,k,use) if r['状态'] in ('可用','替代可用')]
    def step(s,n,num):
        return next(x for r in find(s,n) for x in r.get('逐镜',[]) if x['镜次']==num)
    c,r,m='条件','反查','语义'
    check(Counter(t for t,n in checks)=={c:75,r:104,m:76},'检索样本数与三份原始命令相符')
    check({(s,n) for (s,n),v in checks.items() if '错误' in v}=={(r,n) for n in ('F1','F4','F5','F6','G11','G12')},'无图号、用布尔值代替尺度及越界请求被拒收，其余有结构化返回')
    for n in ('A01','A02','A03','A04','A06','A07','B02','B04','B05','C01','C03','C04','C05','C07','C08','C10','C11','C12','C14','C15','C17','D09','E06','F01','F02','F04','F06','F10','F12','F13','F14','F16'):
        check(find(c,n) and not good(c,n),'条件 '+n+' 不放行证据不足或与目标相反的方案')
    for n in ('B01','B03','D01','D02','D03','D04','D05','D06','D07','D08','F07','F08','F17'):
        check(good(c,n),'条件 '+n+' 不因未使用的组件或未取镜次误排')
    for n in ('A01','A02','A03','A04','A07','B02','B04','B05'):
        k=find(c,n)[0]['编号']
        check(not good(c,'自由'+n,k),'自由检索同样不放行 '+n+' '+k)
    check(good(c,'自由B01','SEQ_034') and good(c,'自由B03','SEQ_003'),'取段检索能找回保留身份和方位仍未知的前段')
    check(not good(c,'A05') and '确讯打断动作' in find(c,'A05',use='默认')[0]['待核'],'可见面部细节不独证发生认知冲击')
    def approved(key):
        return [r for r in table(extra[key]) if r['状态'] in ('可用','替代可用')]
    check([x['用法'] for x in approved('A05具备')]==['默认'] and not approved('A05不具备'),'认知冲击须有确讯打断动作，局部对照不能替代')
    for n,branch in [('E07','当场判定')]:
        check(not good(c,n,use=branch) and good(c,n),'区分可用主项与失去原意图的 '+branch)
    check('透视对位' in find(c,'A08',use='默认')[0]['待核'] and good(c,'A08',use='侧面实距'),'近手威胁按轮廓对齐判断，未强制远置相机')
    for n,i,branch in [('C02',3,'对位跳时'),('C06',3,'定机确认接触'),('C09',3,'斜侧数落点'),('C13',3,'举手切侧面'),('C16',3,'切离交接'),('E02',4,'切回'),('F09',2,'侧脸分切'),('F11',3,'分段对时'),('F15',3,'双手不借线'),('F18',3,'分段对时')]:
        check(good(c,n) and step(c,n,i)['选用']==branch,'条件 '+n+' 激活 '+branch)
    check(find(c,'F13')[0]['状态']=='待核' and '可切回原构图' in find(c,'F13')[0]['待核'],'对位未证实不做跳时')
    for n,i,why in [('D05',5,'可辨色物'),('D06',2,'声音通路')]:
        check(why in str(step(c,n,i)['原可选']['冲突']),'只排除原可选的 '+why)
    for n,use in [('E01','切回'),('E04','同步'),('E05','近机位')]:
        check(good(c,n,use=use),'条件 '+n+' 可采用 '+use)
    check(good(r,'C5','MIX_006') and not good(r,'C6','MIX_006') and not good(r,'C7'),'由近到远与反向变化不同，混填不放行')
    def probe(n,k,use):
        return next(v for v in table(extra[n]) if v['编号']==k and v['用法']==use)
    for n,use,other,yes,no in [('C10','越界接住','单项','应邀握住','伸手后撤回'),
                               ('C11','单项','越界接住','伸手后撤回','应邀握住')]:
        q=find(r,n,'COMP_008',use)[0]
        check(q['状态']=='待核' and {'多人在场',yes}<=set(q['待核']) and not find(r,n,'COMP_008',other),n+' 变化方向相应，只有分隔线不能认定双方的动作')
        check(probe(n+yes,'COMP_008',use)['状态'] in ('可用','替代可用'),n+' 明确双方动作后可用 '+yes)
        check(probe(n+no,'COMP_008',use)['状态']=='排除',n+' 不能根据情绪替换原动作 '+no)
    changed=find(r,'G16','SEQ_011')[0]
    check(changed['状态']=='待核' and [s['镜次'] for s in changed['逐镜'] if s['选用']!='默认']==[4]
          and (not live or [v['镜次'] for v in checks[r,'G16']['受影响镜次']]==[4]),'G16 只换第4镜，4的单镜条件不许可邻镜')
    full=next(r for r in approved('G16底单条件全场有效') if r['编号']=='SEQ_011')
    check([s['镜次'] for s in full['逐镜'] if s['选用']!='默认']==[4],'全场已给依据，局部禁用只换4且可直接取用')
    for n in ['G7','G8']:
        check(good(r,n,'SEQ_011') and [v['镜次'] for v in good(r,n,'SEQ_011')[0]['逐镜'] if v['选用']!='默认']==[4]
              and (not live or [v['镜次'] for v in checks[r,n]['受影响镜次']]==[4]),n+' 局部禁用仅改第4镜')
    check(all(len(v['逐镜'])==1 for v in good(r,'G9','SEQ_011')) and good(r,'G9','SEQ_011'),'片段只核本镜')
    check(not good(r,'G14','MIX_007','默认'),'空修订不能消除前次禁令')
    check(all(not good(r,n) for n in ['F9','F14','F15']) and good(r,'F10','MIX_007','切回'),'与图注相反的可见性声明不能支持采用')
    check(checks[r,'F2']['条件']['后退通道']['状态']=='待核','单张正面图不确认机后通路')
    check(not good(r,'J1') and good(r,'J2','MIX_013','止于反应'),'静帧不能证声，音轨可核来源')
    check(good(r,'K7','MIX_016') and good(r,'K8','MIX_016'),'可读证据能回查同步比对，不当作人物已经理解')
    check(good(r,'M8','MIX_044','同读明文') and not good(r,'M8','MIX_044','默认'),'同读嘴形与明文不采用遮字')
    sound=find(r,'I2','SOUND_001')[0]
    check(sound['状态']=='待核' and sound['待核']==['前镜有声'] and not good(r,'I2','SOUND_008') and not good(r,'I5'),'禁卡与禁止先声效果分别处理，画外有声并不保证有可用声尾')
    check(probe('I2有声尾','SOUND_001','单项')['状态']=='可用' and probe('I2有声尾','SOUND_008','声先')['状态']=='排除',
          '声尾能跨镜，禁用画外声卡仍可用声音桥')
    check(not any(v['状态'] in ('可用','替代可用') for v in table(extra['I5有声尾'])),'禁止先声效果时补齐声尾仍不可用')
    check(all(checks[r,n]['偏好处理'][0]['说明'] for n in ('B2','B4','E8','I4')),'偏好是否进入计分可查')
    for n,k,key in [('叙事=倒计时','MIX_024','取消倒数'),('叙事=和解','MIX_018','仍站着'),
                    ('叙事目的=权力易手','MIX_005','坐站'),('叙事目的=寻找声源','MIX_013','止于反应'),
                    ('叙事目的=看清证物','SHOT_SIZE_007','单项'),('叙事目的=重排观看位置','MIX_051','等转脸直推'),
                    ('叙事目的=色彩关联','MIX_034','以物留人'),('叙事目的=色彩关联','MIX_035','看纸边')]:
        check(not find(m,n,k,key),'语义 '+n+' 不回收 '+k+'@'+key)
    check(find(m,'叙事目的=真相揭露')==find(m,'叙事目的=揭示真相') and find(m,'叙事目的=真相揭露'),'真相类别称同义')
    check(find(m,'叙事目的=铺垫','VIS_003') and not find(m,'叙事目的=预告','VIS_003'),'埋下可回收细节不等于提前预告')
    check(find(m,'叙事目的=先声后画','MIX_049','声音引路') and not find(m,'叙事目的=先声后画','EDIT_007'),'先声需实际提前起音')
    check(find(m,'心理人物项带检索词')==find(m,'心理列表带检索词') and find(m,'心理列表带检索词'),'人物内嵌与心理列表读词相同')
    check({(e['维度'],e['标准词']) for e in checks[m,'心理被包在情绪人物项']['词义']}=={('psychology','警觉'),('emotion','平静')},'主体的心理与感受分开')
    check(not any(find(m,'人物警觉与观众领先',k) for k in ('MIX_014','SEQ_002')),'不能推断未察觉者已经在防备同一危险')
    for w in ('警觉','恐惧'):
        q='情绪='+w+' 心理='+w
        check(find(m,q)==find(m,q+' --扩展'),'全匹配的两维证据不以关联分重复计算 '+w)
    return passed


if __name__=='__main__':
    run('--命令行' in sys.argv)
