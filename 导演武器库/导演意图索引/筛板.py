"""日常探索的候选重排。只提出阅读建议，不改正式检索的分数或采用权限。"""
from collections import Counter, defaultdict
from functools import lru_cache
from math import log

from 检索单 import Request

# 稳妥、跨维、待核、现场分别设上限。常规只取直接命中，缺可用解才提示待核。
LIMITS = {'常规': (3,0,3,0), '重点': (2,2,2,2), '核心': (4,5,3,4)}
BUCKETS = ('稳妥贴合','跨维破局','潜力待核','现场机会')


@lru_cache(maxsize=1)
def site_index(lib):
    """以用法为单位反查。序列包含备选路径，召回后还要验证本次实际选用的路径。"""
    index=defaultdict(set)
    empty=Request({},lib)
    for code,card in lib.cards.items():
        for option in lib.usages(code):
            key=code,option['键']
            deps=set(option['条件'])
            for tool in option['手段']:
                deps.update(lib.deps(tool))
            if card['层']=='L3':
                for step in lib.scene(code,empty)['逐镜']:
                    for path in step['路径']:
                        deps.update(path['依赖'])
            for cond in deps:
                index[cond].add(key)
    return index


def verified(req):
    # 题设、模拟和文字线索可用于原查询，不能据此宣称有真实现场红利。
    return {name for name,value in req.conditions.items()
            if value['状态']=='具备' and any(
                req.refs[ref]['类别'] in ('现场实测','图片证据','音轨')
                for entry in value['记录'] if '被更正' not in entry and entry['有效状态']=='具备'
                for ref in entry['有效依据'])}


def site_matches(req,key,row,known,index):
    hits={c for c in known.intersection(row['依赖']) if key in index[c]}
    # 逐镜证据可覆盖场级证据，备选路径的条件不能算给选中路径。
    if row.get('逐镜'):
        selected=set()
        for step in row['逐镜']:
            point=req.shots.get((key[0],step['镜次']),req)
            for path in step['路径']:
                if path['键']==step['选用']:
                    selected.update(verified(point).intersection(path['依赖']))
        hits.intersection_update(selected)
    return sorted(hits,key=lambda c:(len(index[c]),c))


def distinctive(lib,hits):
    """超过一成用法都依赖的通用条件，只给已有命中加分，不能单独触发反查。"""
    return any(len(site_index(lib)[c])*10<=len(lib.effective) for c in hits)


def pending_type(row):
    notes=' '.join(row['待核'])
    if not notes:
        return ''
    if '仅全文线索' in notes:
        return '全文线索'
    if '仅现场线索' in notes:
        return '现场线索'
    if '仅辅助' in notes:
        return '仅辅助'
    if any(t in notes for t in ('知情','视点','时点','当事人','信息要求','首次可辨')):
        return '信息权限'
    if '机位' in notes:
        return '机位证据'
    if '剧情前提' in notes:
        return '剧情前提'
    return '现场条件' if set(row['待核'])<=set(row['依赖']) else '适用前提'


def production_notes(row):
    deps=set(row['依赖'])
    notes=[]
    if deps.intersection(('透明隔层','反射面','反射通路')):
        notes.append('核透射与倒影的揭示时点')
    if deps.intersection(('可交接道具','一端仍托住','原支撑脱离')):
        notes.append('交接断点避开接重瞬间')
    if '可见细节' in deps and any(t in row['做法'] for t in ('字','消息','屏幕')):
        notes.append('核字形可读时长，必要时后贴')
    return '、'.join(notes)


# 原戏片段可能不完整。缺少这些具体事件时只降低初读顺序，保留原查询和待核状态。
CONTEXT = (
    (('屏幕','屏显','翻扣'),('手机','消息','屏','翻扣')),
    (('人群','一群人'),('人群','众人','一群','围观','群众')),
    (('跟跑','追者','追逐'),('追','跑','冲刺','喘息')),
    (('险些脱手','擦空','接应落点'),('险','滑','脱手','接应','擦空','接不住')),
    (('一方离场','人出画'),('走','离','出画','远去','不在','空位')),
    (('接话','发言者'),('说','问','答','话','：','“','"')),
)


def context_gap(row,text):
    if not text:
        return ''
    description=row['做法']+' '+str(row.get('前提',''))+' '+' '.join(row['依赖'])
    for terms,clues in CONTEXT:
        if not any(c in text for c in clues):
            for term in terms:
                if term in description:
                    return term
    return ''


def features(lib,key,row,req,normalize):
    """用实际手段、信息时点、观看权限和动作描述近似衡量两案的差异。"""
    code,branch=key
    option=next(b for b in lib.usages(code) if b['键']==branch)
    tools=set(option['手段'])
    for step in row.get('逐镜',[]):
        for route in step['路径']:
            if route['键']==step['选用']:
                tools.update(route['实际单项'])
    directions={lib.cards[t]['路径'].split()[1].removesuffix('库') for t in tools}
    labels=lib.labels_for(req,code,branch)-lib.auxiliary('@'.join(key),req)
    cues={p for p in labels if p[0] in ('perspective','information_control','spatial_relationship','rhythm')}
    words=set(normalize(' '.join(str(option.get(t,'')) for t in ('名称','触发','揭示','声画'))))
    return directions,tools,cues,words


def similarity(left,right):
    def overlap(a,b):
        return len(a & b)/len(a | b) if a or b else 0
    return sum(w*overlap(a,b) for w,a,b in zip((.25,.15,.30,.30),left,right))


def slate(lib,args,req,results,scores,site,rarity,normalize,film):
    recent=Counter(lib.resolve(v) for v in args.近场)
    echo={lib.resolve(v) for v in args.呼应}
    limits=dict(zip(BUCKETS,LIMITS[args.深度]))
    top=max(scores.values(),default=0)
    candidates={}
    gaps={}
    for key,row in results.items():
        if row['状态']=='排除' or row['冲突']:
            continue
        kind=pending_type(row)
        # 单个常见二元词即可命中全文。只留相对靠前的线索，不用它们填满各桶。
        if not row['得分'] and not site.get(key) and not film and scores.get(key,0)<top*.45:
            continue
        if kind=='仅辅助' and not site.get(key) and not req.pins:
            continue
        if not row['得分'] and site.get(key) and not film:
            missing=set(row['待核']).intersection(row['依赖'])
            if len(missing)>2 and scores.get(key,0)<=0:
                continue
        if not film and not req.pins:
            gap=context_gap(row,args.自由描述)
            if gap:
                gaps[key]=gap
        candidates[key]=row
    if not candidates:
        return []

    # 两路全局 RRF 只用于探索，避免不同状态各自排第一后失去可比性。
    relevance=Counter()
    for source in ({k:r['得分'] for k,r in candidates.items() if r['得分']},scores):
        rank=0
        previous=None
        for i,k in enumerate(sorted(candidates.keys() & source.keys(),key=lambda k:(-source[k],k)),1):
            if previous!=source[k]:
                rank=i
                previous=source[k]
            relevance[k]+=61/(60+rank)
    peak=max(r['得分'] for r in candidates.values()) or 1
    vectors={}
    for key,row in candidates.items():
        vectors[key]=features(lib,key,row,req,normalize)
        code=key[0]
        value=.30*row['得分']/peak+.14*relevance[key]+.18*bool(row.get('主目的命中'))
        value+=min(.05,rarity(row)*.008)-min(.16,.035*len(row['待核']))
        if top:
            value+=.18*scores.get(key,0)/top
        if site.get(key):
            value+=min(.16,sum(.025*log(1+len(lib.effective)/len(site_index(lib)[c])) for c in site[key]))
        if code not in echo:
            value-=min(.10,.05*recent[code])
        if key in gaps:
            value-=.30
        relevance[key]=value

    chosen=[]
    used=set()
    counts=Counter()
    similarity_max=Counter()
    def choose(bucket,eligible):
        pool=[k for k,r in candidates.items() if k[0] not in used and eligible(k,r)]
        if bucket=='跨维破局':
            pool=[k for k in pool if k not in gaps]
        if not pool:
            return False
        # MMR。破局桶更强调与已选处理的差异，完全相同的手段不换卡号重推。
        strength=.50 if bucket=='跨维破局' else .23
        def rank(k):
            # 现场桶优先展示只靠主目的找不到的处理。其状态始终是待核。
            site_only=bucket=='现场机会' and not candidates[k]['得分']
            return (not site_only,not ready(k,candidates[k]),strength*similarity_max[k]-relevance[k],k)
        key=min(pool,key=rank)
        row=candidates[key]
        code=key[0]
        item=dict(桶=bucket,用法='@'.join(key),层=lib.cards[code]['层'],方向=sorted(vectors[key][0]),
                  做法=row['做法'],状态=row['状态'],待核类型=pending_type(row),待核=row['待核'],
                  现场命中=site.get(key,[]))
        notes=production_notes(row)
        if notes:
            item['制作提醒']=notes
        if key in gaps:
            item['情境提醒']='核原戏是否有'+gaps[key]
        if code in recent:
            item['近场']='有意呼应' if code in echo else '近期已用'
        if film:
            item['片例']=row['片例']
        chosen.append(item)
        used.add(code)
        counts[bucket]+=1
        for other in candidates:
            similarity_max[other]=max(similarity_max[other],similarity(vectors[key],vectors[other]))
        return True

    def ready(k,r):
        return r['状态'] in ('可用','替代可用')
    def pending(k,r):
        return r['状态']=='待核' and (r['得分'] or not distinctive(lib,site.get(k,()))) and k[0] not in ready_codes
    def different(k,r):
        direct=r.get('主目的命中') or any(m['维度']=='intention' and m['方式'] in ('标准','同义') for m in r['命中'])
        checkable=pending(k,r) and direct and len(r['待核'])<=2 and pending_type(r)=='现场条件'
        return chosen and (ready(k,r) or checkable) and similarity_max[k]<.60 and all(
            vectors[k][0]!=set(v['方向']) for v in chosen)
    def onsite(k,r):
        return distinctive(lib,site.get(k,())) and (ready(k,r) or k[0] not in ready_codes)
    ready_codes={k[0] for k,r in candidates.items() if ready(k,r)}
    # 先保证直达解有代表，再分轮选不同处理。数量是上限，不扩词凑数。
    for _ in range(max(limits.values())):
        for bucket,eligible in zip(BUCKETS,(ready,different,pending,onsite)):
            if counts[bucket]>=limits[bucket]:
                continue
            if args.深度=='常规' and bucket=='潜力待核' and ready_codes:
                continue
            choose(bucket,eligible)
            if args.数量 and len(chosen)>=args.数量:
                return chosen
    return chosen
