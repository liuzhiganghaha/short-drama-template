"""隔离重放光机、剪声与逐卡文本预核。无媒体或签审时不发放专业合格状态。"""
from pathlib import Path
from zipfile import ZipFile
from collections import Counter
import hashlib
import json
import sys
import subprocess

HERE=Path(__file__).resolve().parent
PRO=HERE/'专业预核'
LIB=HERE.parents[1]/'导演武器库'
sys.path.insert(0,str(LIB/'导演意图索引'))
from 拍法库 import Library
from 编目 import digest, loads


def run():
    db=Library()
    summary={'界线':'全为文本与纸面假设。设备、路线及可听性均未实测，不构成签审。'}
    frozen=loads((PRO/'原卡/记录.json').read_text(encoding='utf8'))
    table={}
    with ZipFile(PRO/'冻结资料.zip') as z:
        hashes=json.loads(z.read('全库摘要.json'))
        assert len(hashes)==442 and not z.testzip()
        for k in set(z.namelist())-{'全库摘要.json'}:
            assert hashlib.sha256(z.read(k)).hexdigest()==hashes[k]
        for part in ('单项','附加用法'):
            source='导演意图索引/决策资料/'+part+'.json'
            for code,rows in json.loads(z.read(source)).items():
                for v in rows if isinstance(rows,list) else [rows]:
                    table[code+'@'+v.get('键','单项')]=v
    assert len(table)==201
    seen=set()
    supplements={}
    delta=[]
    matched=set()
    for line in frozen['记录']:
        key=line['编号']
        row=db.cards[key]
        ref=line['依据']['主卡']
        path=ref['路径']
        assert row['层']=='L1' and row['路径']==path
        assert key not in seen and ref['文件摘要']==row['摘要']==hashes[path]==digest(LIB/path)
        seen.add(key)
        sp=line['依据']['补充卡']['路径']
        if sp not in supplements:
            supplements[sp]=loads((LIB/sp).read_text(encoding='utf8'))
            # 从当前补充卡中抽出签审时的原记录，沿原顺序、原编码比对冻结摘要。
            old_keys={item['编号'] for item in frozen['记录']}
            original={k:v for k,v in supplements[sp].items() if k in old_keys}
            raw=(json.dumps(original,ensure_ascii=False,indent=2)+'\n').encode()
            assert hashlib.sha256(raw).hexdigest()==hashes[sp],sp
            for added in supplements[sp].keys()-old_keys:
                assert db.cards[added]['库']==Path(sp).stem
                assert supplements[sp][added]['review']['status']=='待专业复核'
        review=supplements[sp][key]['review']
        assert review['status']==line['原复核状态']=='待专业复核'
        for v in line['用法核对']:
            ident=key+'@'+v['用法']
            orig=table[ident]
            assert (orig['前提'],orig['触发'],orig['声画'])==(v['明示前提'],v['触发'],v['声画']),ident
            matched.add(ident)
        for use in db.usages(key):
            ident=key+'@'+use['键']
            latest=db.data['单项'][key] if use['键']=='单项' else use
            if ident not in table:
                delta.append(dict(用法=ident,变更='冻结后新增'))
                continue
            prior=table[ident]
            diff={k:dict(原=prior.get(k),现=latest.get(k)) for k in sorted(prior.keys()|latest.keys())
                  if k not in ('可选','手段') and prior.get(k)!=latest.get(k)}
            if diff:
                delta.append(dict(用法=ident,变更=diff))
    assert len(seen)==182 and len(supplements)==16 and matched==set(table)
    summary.update(冻结索引=hashes['导演意图索引/决策索引.json'],当前索引=digest(LIB/'导演意图索引/决策索引.json'),
                   逐卡核对=len(seen),补充卡文件=len(supplements),冻结用法=len(matched),
                   单项变化=delta,当前单项=db.index['统计']['单项用法'],签审='0/182')
    tests={}
    for t in frozen['逻辑试例']:
        n=int(t['序号'][1:])
        out=db.lookup_request(t['测试输入'],debug=True,limit=0)
        v=next(x for x in out['核对']['L1'] if x['编号']==t['卡号'] and x['用法']==t['用法'])
        expected='可用' if n in (14,24,36,47) else '待核' if n in (1,2) else '排除'
        assert v['状态']==expected,(n,t['卡号'],v)
        if n in (13,14,30):
            assert v['替代核对']['冲突'],n
        if n in (1,2):
            assert set(v['待核'])=={'回忆者知情','连续动作'} and '已知前情' not in v['依赖']
        if n==36:
            assert '一方离场' not in v['依赖'] and '对方为何不在不由机位判断' in db.data['单项'][t['卡号']]['触发']
        tests[t['序号']]=dict(用法=t['卡号']+'@'+t['用法'],关注=t['应关注'],原状态=t['实得']['状态'],
                              预期=expected,复验={k:v[k] for k in ('状态','依赖','冲突','待核','替代核对') if k in v})
    assert len(tests)==47
    summary['逐例复验']=tests
    summary['逐例状态']=dict(Counter(v['预期'] for v in tests.values()))
    for group in ('光机','剪声'):
        folder=PRO/group
        roll=loads((folder/'冻结.json').read_text(encoding='utf8'))
        args=[sys.executable,'-B','-S',str(folder/'预核.py'),'--库',str(LIB)]
        obj=loads(subprocess.check_output(args,text=True,encoding='utf8'))
        field='文件摘要' if group=='光机' else '资料摘要'
        assert all(hashes[k]==v for k,v in roll[field].items())
        assert all(digest(LIB/k)==v for k,v in obj[field].items())
        if group=='光机':
            assert len(obj['十卡'])==10
            assert [t['是否提示冲突'] for t in obj['同镜复跑']]==[True]*5+[False]
            assert all(v['实际返回']['状态']=='排除' for v in obj['条件复跑']) and len(obj['条件复跑'])==6
            words=obj['按词复跑']
            assert sum(map(len,words.values()))==32
            for k,t in [('CAM_MOV_017','关系=群体'),('FOCUS_004','关系=追击'),('LENS_006','叙事=告别')]:
                assert words[k][t]['单词全匹配']['状态']=='未命中'
            assert [r['输入'] for r in obj['条件复跑']]==[r['输入'] for r in roll['条件复跑']]
            repeated=[]
            for i,test in enumerate(roll['同镜复跑']):
                raw=test['输入']
                def unit(form):
                    res=db.lookup_request(form,limit=0,debug=True)
                    return next(r for r in res['核对']['L1'] if r['编号']==form['技巧'][0] and r['用法']=='单项')
                original=unit(raw)
                assert bool(original['冲突'])==(i<5)
                # 原脚本按现版依赖自动补条件，但模拟图只能证静态信息。再以假定实测检验能否同镜。
                fixed=dict(raw,依据=[dict(编号='测',来源='现场实测',内容='仅作测试，假设这些条件均已实测成立')],
                          条件=[dict(条件=t,状态='具备',依据=['测']) for t in original['依赖']])
                ready=unit(fixed)
                assert ready['状态']==('排除' if i<5 else '可用')
                repeated.append(dict(原输入=raw,当前返回=original,补证输入=fixed,补证返回=ready))
            summary[group]=dict(理想算例组=10,同镜=6,条件=6,按词=words,冻结原单及独立补证=repeated)
        else:
            assert obj['汇总']['卡数']==9 and obj['汇总']['算例数']==53 and not obj['汇总']['与预期不符']
            items=obj['检索探针']
            assert [x['输入'] for x in items]==[x['输入'] for x in roll['检索探针']]
            assert len(items)==21
            results=[x['单项返回'] or {} for x in items]
            assert all(q['状态']=='排除' for q in results[:11])
            assert all('前场原声' in q['待核'] for q in results[11:15])
            assert '慢放素材' in results[15]['待核'] and results[2]['替代核对']['冲突']
            assert all(q.get('状态') in (None,'待核') for q in results[16:])
            summary[group]=dict(汇总=obj['汇总'],检索结果=results)
    return summary


if __name__=='__main__':
    print(json.dumps(run(),ensure_ascii=False,indent=2))
