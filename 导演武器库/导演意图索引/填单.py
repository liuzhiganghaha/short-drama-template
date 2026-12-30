"""ai-director 在本地分步填单。不根据剧名、危险词或一张空场照片自动断言情节。"""
from 编目 import DIMS, HERE, LABELS, loads, need


def blank():
    return loads((HERE/'检索单模板.json').read_text(encoding='utf-8'))


def vocabulary(lib,dimension):
    if not dimension:
        return {'维度索引':{d:dict(中文名=name,词条=len(lib.vocab[d])) for d,name in DIMS.items()},
                **{d:list(v) for d,v in lib.data['坐标'].items()},'条件':list(lib.data['条件'])}
    if dimension=='条件':
        return lib.data['条件']
    if dimension=='全部':
        return {d:vocabulary(lib,d) for d in DIMS}
    need(dimension in LABELS,'词表维度请用十二个英文键、中文名或 全部、条件')
    dim=LABELS[dimension]
    result={}
    for t,x in lib.vocab[dim].items():
        result.setdefault(x.get('组',DIMS[dim]),[]).append(t)
    return dict(维度=dim,中文名=DIMS[dim],建议填写=blank()['directorial_intent'][dim],分类=result)


def suggest(lib,query,dimension='',limit=12):
    """候选只作填表建议。同形词同时呈现，不解析否定或抹除限定范围。"""
    q=query.strip()
    need(q,'找词需要原话或术语')
    need(not dimension or dimension in LABELS or dimension=='条件','未知找词维度')
    found=[]
    def add(d,t,names,why):
        hits=[x for x in names if x==q or len(x)>=2 and x in q or len(q)>=2 and q in x]
        if not hits:
            return
        hit=max(hits,key=lambda x:(x==q,x in q,len(x),x==t))
        match=('标准' if t==hit else '同义') if hit==q else '原话含词' if hit in q else '词含片段'
        found.append((hit!=q,hit not in q,-len(hit),dict(维度=d,标准词=t,依据=why,命中=hit,方式=match)))
    for d,terms in lib.vocab.items():
        if dimension and d!=LABELS.get(dimension):
            continue
        for t,x in terms.items():
            add(d,t,[t]+x['别称'],x['判据'])
    if not dimension or dimension=='条件':
        for t,x in lib.data['条件'].items():
            add('条件',t,[t],x['取证'])
    found.sort(key=lambda x:x[:3])
    return dict(原话=query,候选=[x[3] for x in found[:limit or None]],总数=len(found),
                说明='仅供选词。核实主体、肯否和所指事实后填单。否定项写入禁用或必守。')


def review(request):
    r=request
    slots=r.raw.get('directorial_intent',{})
    hits={d:[t for q,t in r.terms if q==d] for d in DIMS}
    advice=[]
    if not hits['intention'] and not r.pins:
        advice.append('建议先说明观众应当认出什么，或给一个具体技巧问题。')
    if not r.refs:
        advice.append('未标出处，保留剧本、用户指定、图证、推断和未知的界线。')
    if not r.conditions:
        advice.append('未提供实景条件，不能假设机位可走。')
    if not any(x.get('类别')=='图片证据' for x in r.refs.values()):
        advice.append('没有真实图证，排演、推断和模拟不能当成实图验收。')
    elif any(not item.get('文件摘要') for item in r.refs.values() if item['类别']=='图片证据'):
        advice.append('有读图标注但未登记全部图档。需要核回原图时，用 --登记图片 后按图号对应，再用 --比对图片。')
    return dict(已填=r.raw.get('请求编号',''),范围=r.raw.get('范围',{}),五问=r.raw.get('五问',{}),
                维度={d:dict(名称=DIMS[d],命中词=hits[d]) for d in DIMS},
                事实=r.facts,条件=r.conditions,依据=r.refs,待导演核对=r.pending,冲突=r.block,建议=advice,
                逐镜核查=[dict(编号=k,镜次=n,条件={t:s for t,s in v.conditions.items() if s!=r.conditions.get(t)},
                          冲突=[i for i in v.block if i not in r.block],待导演核对=[i for i in v.pending if i not in r.pending],
                          禁用=sorted(v.banned-r.banned),同镜=sorted(v.concurrent-r.concurrent))
                      for (k,n),v in r.shots.items()],
                主体取词=r.subjects,逐镜限制=r.raw.get('逐镜',[]),禁止效果=[d+'='+t for d,t in sorted(r.effects)],偏好=r.preferred,
                未映射=r.unmapped,禁止=sorted(r.banned),原文必守=r.raw.get('必守',[]),
                说明='未映射的自由描述仅保留上下文。要参与排名，把认定的标准词填进对应维度的检索词。')
