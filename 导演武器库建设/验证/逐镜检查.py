import sys,json,re,hashlib,zipfile
from pathlib import Path
from collections import Counter
from urllib.parse import unquote
from types import SimpleNamespace
from itertools import product
from 底表 import ROOT as root, sheets
lib=root/'导演武器库'
I=lib/'导演意图索引'
sys.path.insert(0,str(I))
from 编目 import loads, validate, read, FILES
from 拍法库 import Library
from 检索 import load,requirements
table=sheets()
byid={row[0]:row for row in table['逐卡核对'][3:]}
conds=read('条件')
l1=loads((I/'现场资料.json').read_text())
data={k:read(k) for k in FILES}
seq=data['序列']
frozen={k for k,r in byid.items() if r[2]=='L3'}
assert len(frozen)==39 and frozen<=seq.keys()
assert {row[0] for row in table['现场与素材'][3:]}=={k for k,v in conds.items() if v['来源']=='原库'}
assert len(byid)==271
assert len(list((lib/'L3 镜头序列库').glob('*.md')))==len(seq)
for h,path in (line.split('  ',1) for line in (root/'导演武器库建设/基线/原卡176.sha256').read_text().splitlines()): assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==h
idx=loads((I/'决策索引.json').read_text())
cards=idx['卡']
assert set(seq)=={k for k,r in cards.items() if r['层']=='L3'}
# 冻结底表保持原样，新增编号另从当前索引取路径，下面再逐镜与正文和依赖对照。
raw_cards,_,levels,supplement=load()
for k in cards.keys()-byid.keys():
 c=cards[k]
 deps=requirements(k,raw_cards,levels,supplement)
 byid[k]=[k,c['名'],c['层']]+['']*6+['、'.join(sorted(deps)) or '无已列条件',str(lib/c['路径'])]
db=Library()
ids={Path(r[-1]).resolve():k for k,r in byid.items()}
def links(source,txt,kind='techniques'):
 out=[]
 for name,rel in re.findall(r'\[([^\]]+)\]\(([^\)]+?)\)',txt):
  p=(source.parent/unquote(rel)).resolve()
  assert p.exists(),p
  if p==(lib/'电影场景库.md').resolve() and '应用案例' in source.parts:continue
  if '应用案例' in str(p):
   assert kind=='case' and p.stem.startswith(sid+' ');count['序列案例']+=1
   title=p.read_text()
   assert links(p,title.split('## 剧情前提')[0])==[sid]
   c0=links(p,title.split('## 镜头顺序')[1]);count['案例技法引用']+=len(c0)
   assert len([s for s in title.split('## 镜头顺序')[1].splitlines() if re.match(r'^\| \d\d ',s)])==len(shots)
   continue
  k=ids[p]; assert byid[k][1]==name,(sid,k,byid[k][1],name)
  out.append(k)
 return out
refs={};count=Counter();seenmix=set();defmix=set();usedl1=set();seenconds=set()
def multi(c):return set(c)-{'无已列条件'}
for sid,s in seq.items():
 assert set(s)=={'核心','退出','步骤','替换','选项边界'}
 source=Path(byid[sid][-1]);raw=source.read_text();assert raw==db.source(sid)
 assert raw.startswith('# '+sid)
 shots=[r.strip('| ').split('|') for r in raw.split('## 镜头顺序')[1].split('## 现场调整')[0].splitlines() if re.match(r'^\| \d\d ',r)]
 assert len(shots)==len(s['步骤'])==len(db.parts(sid)['镜'])
 assert s['核心'] and s['退出'] and s['选项边界'] and s['替换']
 refs[sid]=[];alltools=set()
 for i,(shot,note) in enumerate(zip(shots,s['步骤']),1):
  assert int(shot[0])==i and {'状态','信息','表演与声音'}<=set(note)<=set('状态 信息 表演与声音 另需 只取 可选另需 可选牵连 默认另需 相斥条件'.split()), (sid,i,note.keys())
  assert all(note.values()) and all(shot[2].strip() not in v for v in note.values())
  for k in ('另需','可选另需','默认另需'):
   assert len(set(note.get(k,[])))==len(note.get(k,[])) and set(note.get(k,[]))<=set(conds),(sid,i,k,note)
   seenconds.update(note.get(k,[]))
  if set(note)&{'可选另需','可选牵连'}:assert i==cards[sid]['可选镜'],(sid,i,cards[sid]['可选镜'])
  tech=links(source,shot[-1]); assert tech==cards[sid]['镜序'][i-1]
  alltools.update(tech)
  count['步骤']+=1;count['默认引用']+=len(tech)
  for key in ('另需','只取','可选另需','可选牵连','默认另需'):
   if key in note:count[key]+=1
  defmix.update(k for k in tech if k.startswith('MIX_'))
  req=set().union(*[multi(byid[k][9].split('、')) for k in tech])
  refs[sid].append(req)
 opt=links(source,raw.split('## 可选拍法')[1],'case')
 assert opt==[cards[sid]['可选号']] and set(opt)==set(re.findall(r'MIX_\d+',s['选项边界'])),(sid,opt,s['选项边界'])
 seenmix.update(opt);alltools.update(opt)
 assert set(re.findall(r'MIX_\d+',json.dumps(s,ensure_ascii=False)))<=alltools
 count['可选引用']+=len(opt)
 assert set.union(*refs[sid])==multi(byid[sid][9].split('、')),sid
 alts=set()
 for alt in s['替换']:
  n=alt['镜次'];label=alt['键']
  assert n in range(1,len(shots)+1) and (n,label) not in alts
  alts.add((n,label))
  assert set(alt)=={'镜次','键','手段','条件','前提','触发','声画','衔接','代价'}
  assert all(v for k,v in alt.items() if k!='条件')
  assert set(alt['条件'])<=set(conds)
  seenconds.update(alt['条件'])
  count['替换']+=1
  for key in alt['手段']:
   assert byid[key][2]=='L1'
   path=Path(byid[key][-1]); assert path.read_text().startswith('id: '+key+'\nname: '+byid[key][1]+'\n')
   assert set(l1[key]['requires'])==multi(byid[key][9].split('、'))
   count['替换手段引用']+=1;usedl1.add(key)
  for m in re.findall(r'第(\d+)镜',str(alt)):assert int(m) in range(1,len(shots)+1),(sid,n,alt)
for k in ('状态','信息','表演与声音'):
 dup=[v for v,t in Counter(row[k] for s in seq.values() for row in s['步骤']).items() if t>1];assert not dup,(k,dup)
original={t for sid in frozen for row in cards[sid]['镜序'] for t in row if t.startswith('MIX_')}
assert len(original)==44 and len(original|{cards[sid]['可选号'] for sid in frozen})==56
assert original<=defmix and defmix|seenmix<=data['组合'].keys()
print(count)
print('默认/含可选去重L2',len(defmix),len(defmix|seenmix),'替换不同手段',len(usedl1),'附加条件去重',len(seenconds))
print('每步状态/信息/表演与声音非空且分别无重复，步骤原声画未整段拷贝，案例反向链接、旧号、可选镜次、技法、依赖均无误')
def scene(k,steps=None,off=(),unset=(),banned=()):
 # 取与本场一致的承重状态。不能把真实坠落与仍有支撑同时设为具备。
 off=set(off)|set({'SEQ_011':['原支撑脱离'],'SEQ_022':['一端仍托住'],'SEQ_024':['原支撑脱离']}.get(k,[]))
 req=SimpleNamespace(raw={'取段':{k:steps}},conditions={c:{'状态':'具备' if c not in off else '不具备'} for c in conds if c not in unset},banned=set(banned))
 return db.scene(k,req)
beh=Counter();unreachable=[]
for k,s in seq.items():
 full=scene(k)
 assert not full['冲突'] and not full['待核'] and all(x['选用']=='默认' for x in full['逐镜']),k
 beh['条件全具备仍选默认']+=1
 for n,note in enumerate(s['步骤'],1):
  step=scene(k,[n])['逐镜'][0]
  assert step['镜次']==n
  base=step['路径'][0]
  for fact in note.get('相斥条件',{}):
   assert fact in conds and all(fact in v['相斥条件'] for v in step['路径'])
   bad=SimpleNamespace(raw={'取段':{k:[n]}},conditions={fact:{'状态':'具备'}},banned=set())
   blocked=db.scene(k,bad)
   assert blocked['冲突'] and all(v['冲突'] for v in blocked['逐镜'][0]['路径'])
   beh['本镜反证排除全部路径']+=1
  assert set(note.get('另需',[]))<=set(base['依赖'])
  if '只取' in note:assert step['只取']==note['只取']
  if '原可选' in step:
   assert set(note.get('可选另需',[]))<=set(step['原可选']['依赖'])
   if '可选牵连' in note:assert note['可选牵连'] in step['原可选']['待核']
   for cv in set(step['原可选']['依赖'])-set(base['依赖']):
    r=scene(k,[n],[cv])
    assert not r['冲突'] and r['逐镜'][0]['原可选']['冲突']
    beh['单禁原可选条件不传到默认']+=1
  for v in step['路径'][1:]:
   assert set(note.get('另需',[]))<=set(v['依赖'])
   try_off=set(base['依赖'])-set(v['依赖'])
   try_ban=set(base['手段'])-set(v['手段'])
   supported=False
   for bad in try_off:
    r=scene(k,[n],[bad]);a=r['逐镜'][0]
    if not r['冲突'] and a['选用']==v['键']:supported=True;beh['单变量条件激活替换']+=1;break
   if not supported:
    for bad in try_ban:
     r=scene(k,[n],banned=[bad]);a=r['逐镜'][0]
     if not r['冲突'] and a['选用']==v['键']:supported=True;beh['单项禁用激活替换']+=1;break
   if not supported:
    for x in try_off:
     for y in set.union(*(set(e['依赖']) for e in step['路径']))-set(v['依赖']):
      r=scene(k,[n],[x,y]);a=r['逐镜'][0]
      if not r['冲突'] and a['选用']==v['键']:supported=True;beh['双条件激活替换']+=1;break
     if supported:break
   if not supported:unreachable.append((k,n,v['键']))
  for cond in note.get('另需',[]):
   r=scene(k,[n],[cond]);assert r['冲突'],(k,n,cond)
   r=scene(k,[n],unset=[cond]);assert cond in r['待核'],(k,n,cond)
   beh['共用条件冲突及未知受限']+=1
print(beh,'尚需多条件触发的分支',unreachable)
assert not unreachable
assert scene('SEQ_011',[4],['环境底声','可切回原构图'])['逐镜'][0]['选用']=='保留余响'
assert scene('SEQ_021',[2],['出口可闭合'])['冲突']
assert scene('SEQ_022',[3],['慢放素材'])['逐镜'][0]['选用']=='常速擦空'
assert scene('SEQ_024',[3],['慢放素材'])['逐镜'][0]['选用']=='常速看两端'
assert scene('SEQ_005',[4],['广角窥孔'])['逐镜'][0]['原可选']['冲突']
assert scene('SEQ_031',[3],['连续移动亮点'])['逐镜'][0]['原可选']['冲突']
assert scene('SEQ_001',[5],['环境底声'])['逐镜'][0]['选用']=='自然气口'
assert all('SOUND_002' not in r['手段'] for r in seq['SEQ_001']['替换'])
assert not scene('SEQ_017',[1,2],['结束关系决定'])['冲突']
assert all(scene('SEQ_017',[i],['结束关系决定'])['冲突'] for i in (3,4,5))
assert scene('SEQ_003',off=['两处可能声源'])['冲突'] and scene('SEQ_003',off=['可见反馈'])['冲突']
assert [x['选用'] for x in scene('SEQ_002',[3,4],['前后层次'])['逐镜']]==['插镜','单人复接']
assert scene('SEQ_011',[4],['后退通道'])['逐镜'][0]['选用']=='切回'
assert scene('SEQ_031',[3],['全幅遮挡'])['逐镜'][0]['选用']=='对位跳时'
assert scene('SEQ_031',[5],['开阔空间'])['逐镜'][0]['选用']=='远景守来路'
assert scene('SEQ_033',[3],['已建立物件'])['逐镜'][0]['选用']=='只留撤手先后'
assert not scene('SEQ_032',off=['实体边框','前移通道','升降净空','顶部光源'])['冲突']
print('实用检索函数跨镜步骤检查通过')
validate(data,cards,False)
print('编目.validate 序列全量、全量资料兼容')
