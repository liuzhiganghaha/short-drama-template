"""执行台账行为回归。只验证可执行判据，剧情与理解时点另做初看。"""
from pathlib import Path
import json
import subprocess
import sys

HOME=Path(__file__).resolve().parent
ROOT=HOME.parents[1]
TOOL=ROOT/'.agents/skills/ai-director/scripts/武器库.py'


def validate(i,out):
    rows=[r for table in out['分层'].values() for name,a in table.items() if isinstance(a,list) for r in a]
    def find(k,key=None,states=('可用','替代可用','待核')):
        return next(r for r in rows if r['编号']==k and (not key or r['用法']==key) and r['状态'] in states)
    def examine(k,key='单项'):
        return next(r for group in out['核对'].values() for r in group if r['编号']==k and r['用法']==key)
    def good(k,key=None):
        return find(k,key,('可用','替代可用'))
    def bad(k,key=None):
        # 全量排除集与排名前三分别检查。新增用法会改变不予推荐的展示顺序。
        row=next(r for layer in out['核对'].values() for r in layer
                 if r['编号']==k and (not key or r['用法']==key) and r['状态']=='排除')
        assert row['冲突']
        return row
    for r in rows:
        assert r['状态'] not in ('可用','替代可用') or not r['待核'] and not r['冲突']
    if i==1:
        r=find('MIX_007','留空')
        assert '空位' in r['揭示'] and '收回' in r['声画'] and '包' in out['依据']['剧']['内容']
        assert out['依据']['疑']['类别']=='未知条件' and '空位可见' in r['待核']
        assert '动机' in ''.join(out['待导演核对'])
    if i==2:
        r=good('MIX_007','默认')
        assert '后退通道' in r['依赖'] and '空位' in r['声画'] and not r['附加']['SOUND_006']['待核']
    if i==3:
        assert '固定' in good('MIX_007','留空')['名称']+good('MIX_007','留空')['做法']
        assert bad('MIX_007','默认')['冲突']
    if i==4:
        r=good('SEQ_011')
        assert [x['镜次'] for x in r['现场替换']]==[4]
        assert '切回' in r['现场替换'][0]['键'] and r['逐镜'][-1]['原可选']['编号']=='MIX_034'
        assert good('MIX_007','切回') and bad('MIX_007','留空') and bad('MIX_007','默认')
    if i==5:
        assert '空位可见' in find('MIX_007','留空')['待核']
        assert '已建立物件' in find('VIS_009')['待核'] and '空位可见' in find('CAM_MOV_003')['待核']
        wide=examine('COMP_003')
        assert '空位可见' in wide['待核'] and not wide['主目的命中'] and wide['状态']=='待核'
        assert not any('空位可见' in x['依赖'] and x['状态'] in ('可用','替代可用') for t in out['核对'].values() for x in t)
        assert not any('开阔空间' in x['依赖'] and x['状态']!='排除' for x in rows)
    if i==6:
        r=find('MIX_003','默认')
        assert '视线缝隙' in r['待核'] and 'COMP_006' in r['手段'] and '人流' in r['做法']
    if i==7:
        assert '身份' in find('MIX_014','插镜')['揭示'] and find('SEQ_002')
        assert bad('MIX_014','同步') and bad('MIX_014','反应先行')
    if i==8:
        assert '同一' in good('MIX_014','同步')['揭示'] and find('VIS_005')
        assert not any(r['编号']=='SEQ_002' and not r['冲突'] for r in rows)
    if i==9:
        assert good('MIX_013','止于反应') and bad('SEQ_003') and good('SOUND_008')
        assert not any(r['编号']=='MIX_013' and r['用法']!='止于反应' and not r['冲突'] for r in rows)
    if i==10:
        r=good('MIX_014','反应先行')
        assert '反应再切所见' in r['声画'] and '人物先见' in r['揭示'] and '直到切向目标才确认' in r['揭示']
        assert good('VIS_010') and bad('SEQ_002')
    if i==11:
        r=find('SEQ_001')
        assert '后退通道' not in r['依赖'] and any('后退通道' in s for s in r['逐镜'][4]['原可选']['冲突'])
        assert find('MIX_016')
    if i==12:
        assert good('BLOCK_009') and find('MIX_006')
        assert '结束关系决定' in find('SEQ_017')['待核']
    if i==13:
        meal=find('COMP_003','席间')
        assert meal==out['分层']['L1']['待核'][0] and meal['主目的命中']==['表现缺席']
        assert '碗' in meal['声画'] and '三人' in meal['前提'] and '未定' in meal['揭示']
        assert not any(r['编号'] in ('SEQ_027','SEQ_018','MIX_007') and not r['冲突'] for r in rows)
    if i==14:
        assert find('TRANS_006') and find('SOUND_008')
    if i==15:
        assert find('EDIT_009') and out['信息事项'][0]['阿庄']=='未知'
    if i==16:
        echo=find('VIS_004','单项')
        assert '换位' in echo['声画'] and echo['主目的命中']==['视觉呼应']
        support=examine('BLOCK_013')
        assert support['状态']=='待核' and not support['主目的命中'] and '共持' in support['辅助辨析']
        assert '快门声' in ''.join(echo['待核'])
    if i==17:
        reveal=find('VIS_007','人群让缝')
        assert reveal==out['分层']['L1']['待核'][0] and '才从' in reveal['声画'] and '早上才拆' in ''.join(reveal['待核'])
        assert find('BLOCK_014') and '复核首次可辨窗口' in examine('COMP_006')['待核']
        assert not any(r['编号']=='SEQ_006' and not r['冲突'] for r in rows)
    if i>=18:
        assert out['条件']['环境底声']['状态']=='待核'
        assert out['条件']['后退通道']['状态']==('待核','具备','冲突')[i-18]
        if i==20:
            assert bad('MIX_007','默认') and good('MIX_007','留空')
    return {layer:[dict(编号=r['编号'],用法=r['用法'],判断=r['状态'],分=r['得分'],待核=r['待核'],
                         首次可辨=r.get('揭示'),替换=[(s['镜次'],s['选用']) for s in r.get('逐镜',[]) if s['选用']!='默认'])
                   for r in sorted([x for t,a in table.items() if t!='排除' for x in a],
                                   key=lambda x:(bool(x['待核']),-x['得分']))[:3]]
            for layer,table in out['分层'].items()}


def main(n):
    errors=[]
    extra={}
    report={}
    for i in range(1,n+1):
        name=f'T{i:02}'
        path=HOME/'检索单'/(name+'.json')
        res=subprocess.run([sys.executable,'-B',str(TOOL),'--调试','--查询',str(path)],text=True,capture_output=True)
        if res.returncode:
            errors.append([name,res.stderr])
            continue
        try:
            report[name]=validate(i,json.loads(res.stdout))
            if i==16:
                # 一次交接和稍后换位呼应是两个问题。主目的改变，其余现场与限制保持不动。
                initial=json.loads(path.read_text())
                change=initial['directorial_intent']['intention']
                change.update(主目的='交代交接',依据=['剧'])
                proc=subprocess.run([sys.executable,'-B',str(TOOL),'--查询','-'],input=json.dumps(initial),text=True,capture_output=True)
                assert proc.returncode==0
                r=json.loads(proc.stdout)['分层']['L1']['待核'][0]
                assert r['编号']=='BLOCK_013' and '托稳' in r['声画'] and '同一只手' in r['声画']
                extra[name]=dict(所问=change,命中=r['编号'],做法=r['做法'],声画=r['声画'],待核=r['待核'])
        except (AssertionError,StopIteration,KeyError) as e:
            import traceback
            errors.append([name,traceback.format_exc()])
    print(json.dumps(dict(命令='python3 -B .agents/skills/ai-director/scripts/武器库.py --调试 --查询 导演武器库建设/验证/检索单/T编号.json',
                          范围='程序行为。T18–20 只有模拟记录，项目声画另核。',符合=len(report),失败=errors,前后分拍=extra,分层前三=report),ensure_ascii=False,indent=2))
    return int(bool(errors))


if __name__=='__main__':
    sys.exit(main(int(sys.argv[1]) if len(sys.argv)>1 else 20))
