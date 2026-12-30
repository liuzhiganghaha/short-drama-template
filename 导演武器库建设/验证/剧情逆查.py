"""用独立复核者提前写好的剧情预期重放。校验可机判的边界，保留导演仍需判断的文字。"""
import argparse
from copy import deepcopy
from pathlib import Path
from collections import Counter
import json
import sys
import subprocess

HERE=Path(__file__).resolve().parent
INDEX=HERE.parents[1]/'导演武器库/导演意图索引'
sys.path.insert(0,str(INDEX))
from 编目 import loads,DIMS
from 拍法库 import Library

def accepted(o):
    return [r['编号']+'@'+r['用法'] for v in o['核对'].values() for r in v if r['状态'] in ('可用','替代可用')]
def run(live):
    lib=Library()
    cases=loads((HERE/'独立复核/反向三/剧情与预期.json').read_text())
    assert len(cases)==50
    detail={}
    checked=[]
    def check(ok,title):
        assert ok,title
        checked.append(title)
    def query(d,key):
        out=lib.lookup_request(d,debug=True)
        if live:
            call=subprocess.run([sys.executable,'-B',str(INDEX/'拍法.py'),'--仅已核实','--查询','-'],
               input=json.dumps(d,ensure_ascii=False),capture_output=True,text=True,check=True)
            other=loads(call.stdout)
            for level,table in out['分层'].items():
                theirs=other['分层'][level]
                assert '待核' not in theirs
                for kind in ('可用','替代可用','排除'):
                    assert table.get(kind)==theirs.get(kind),(key,level,kind)
        return out
    got={}
    for key,x in cases.items():
        q=x['输入']
        assert not q.get('技巧') and not q.get('已核前提')
        out=got[key]=query(q,key)
        for layer,rows in out['核对'].items():
            for r in rows:
                if '可用' in r['状态']:
                    assert r['主目的命中'] and not r['待核'] and not r['冲突']
        detail[key]=dict(预期=x['预期'],可用=accepted(out),词义=[r['标准词'] for r in out['词义']],待核=out['待导演核对'],
                         冲突=out['冲突'],分支状态=dict(Counter(r['状态'] for a in out['核对'].values() for r in a)))
    def has(key):
        return set(accepted(got[key]))
    def rows(key):
        return {r['编号']+'@'+r['用法']:r for v in got[key]['核对'].values() for r in v}
    def rejected(key,branch):
        return rows(key)[branch]['状态']=='排除'
    for t in ['轮','音']:
        check('CAM_MOV_004@单项' in has(t+'甲') and not has(t+'乙') and
              rejected(t+'乙','CAM_MOV_004@单项'),t+'　先响再摇属于禁止的结果，两种填法一致')
    check('MIX_009@净单人' in has('帐甲') and not has('帐乙'),'观察听者的首个反应不能绕开禁看反应')
    check(not has('缝甲') and has('缝乙')=={'MIX_015@手部裁切'},'独立裁手可保身份，但不能替隔墙的食客看见')
    check(got['招甲']['冲突'] and not has('招甲') and 'MIX_014@插镜' in has('招乙'),'锁在视点盲区时不能插入独立机位')
    check('CAM_MOV_004@单项' in has('钟甲') and not has('钟乙'),'限知下无反馈不能从人摇到声源')
    check('CAM_ANG_001@单项' in has('窗甲') and has('窗乙')=={'MIX_055@带回两人'},
          '无通话器不能听词反应，仍能同框看手势')
    check(not got['缆甲']['冲突'] and got['缆甲']['待导演核对'] and got['缆乙']['冲突'],'跟随第三人时核他所知，不能凭人名直接认定')
    check('MIX_014@知情者眼位' in has('警甲') and not has('警乙') and got['警乙']['冲突'],'已明示阮知道、孙落后，换依附人结论相反')
    check(has('架甲')==has('架丙')=={'MIX_014@开镜同见'},'起幅可见和同步发现同属一条事实，不互斥')
    check(all(got[k]['冲突'] and not has(k) for k in ['架乙','架丁']),'同一事实不可起幅已见又保持未知')
    check('MIX_015@手部裁切' in has('印甲') and not has('印乙') and 'MIX_015@手部裁切' in has('印丙') and not has('印丁'),
          '只确认换手，不能确认交出者身份')
    check('MIX_027@常速侧拍' in has('桥甲') and 'MIX_027@常速托住' in has('桥乙') and has('桥甲').isdisjoint(has('桥乙')),
          '失托与托底分别查证，不得据此认定再次接住')
    check({r['维度'] for r in got['茶甲']['词义']}==set(DIMS),'一拍真的能填满十二个维度并命中')
    check('BLOCK_011@只给旁人让开' in has('梯甲') and not has('梯乙'),'委屈的两种事实，拥挤不等于遭排斥')
    check('CAM_ANG_007@受阻撤手' in has('探甲') and 'CAM_ANG_007@受阻撤手' not in has('探乙'),'失望不能证明受阻')
    check(has('雨甲') and has('雨乙') and has('雨甲').isdisjoint(has('雨乙')),'同是不安，接近和疏远的拍法不同')
    check('MIX_039@完整纠正' in has('课甲') & has('课乙'),'同一纠正动作可以跨关系复用')
    check('MIX_014@默认' in has('绳甲') and 'MIX_014@默认' not in has('绳乙'),'不能根据剧名擅定知情方向，明确禁止则排除')
    check('EDIT_005@单项' in has('客乙') and not has('客甲'),'让观众听清名字与人物先听清分开')
    check(has('诊甲') and not has('诊乙') and not has('潮乙'),'主项清晰不自动清除身份与来源限制')
    extra={}
    for title,key,term,branch in [('追手','印乙','交出者独有标记','MIX_020@认回交出者'),
                                   ('二次接应','桥甲','另有接应落点','MIX_027@接在第二落点')]:
        extra[title]={}
        for status in ['具备','不具备','待核']:
            q=deepcopy(cases[key]['输入'])
            q['依据'].append(dict(编号='补',来源='剧情事实',内容='补充反向测试，'+term+status))
            q['条件'].append(dict(条件=term,状态=status,依据=['补']))
            o=query(q,title)
            x=next(r for r in o['核对']['L2'] if r['编号']+'@'+r['用法']==branch)
            extra[title][status]=dict(选项=branch,状态=x['状态'],冲突=x['冲突'],待核=x['待核'])
            check(x['状态']==dict(具备='替代可用',不具备='排除',待核='待核')[status],title+' '+status)
    return dict(共用底单=len(got),追加=6,严格命令行交叉检验=56 if live else 0,判据=checked,实测=detail,复验=extra,
                说明='回放按原输入、原预期。文字预期未写成条件时不自动确证，补条件的正反例单列。')
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--命令行',action='store_true')
    print(json.dumps(run(ap.parse_args().命令行),ensure_ascii=False,indent=2))
