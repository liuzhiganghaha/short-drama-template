"""只核定轴直移的平面净空。机身不旋转，机身中心沿标线。不能替代带人、带设备复查。"""
from decimal import Decimal
import re
from math import isfinite
from 编目 import need,words

STRAIGHT={'前移通道','后退通道'}
RIG=('行程厘米','机身宽厘米','机身长厘米')
CLEARANCE=('左厘米','右厘米','前厘米','后厘米')


def site_statement(source,key,state):
    """把委托中已经给定的空间，和摄影组想要的距离分开。未分栏的普通说法只识别明确供给。"""
    if source.get('场地说明')=='只述需求':
        return False
    if source.get('场地说明')=='给定条件':
        return True
    if key not in STRAIGHT:
        return True
    direction='(?:机后|后方|退路|退机|后退|直退|向后|后移)' if key=='后退通道' else '(?:机前|前方|进路|前进|前移|直推|向前|推进)'
    text=source['内容']
    if state=='不具备':
        if re.search('只能原地|只可原地|机位固定不能移动|禁止移动机位|脚架不能挪|脚架不许挪',text):
            return True
        if key=='后退通道' and re.search('机后贴墙|机后紧靠|机器背后就是墙|机后无路|退不了|不能退机|不可后退|不许退机',text):
            return True
        return bool(re.search('(?:无路|无空间|禁止|不许|没有|不具备|不能|不可|无法|不够).{0,5}'+direction+
                              '|'+direction+'.{0,5}(?:禁止|贴墙|受阻|不通|被堵|不足|不可用|没有空间|不够|不具备)',text))
    for clause in re.split('[，,。；;！!?？\\n]',text):
        if not (key in clause or re.search(direction,clause)):
            continue
        if re.search('不能|不可|不许|无法|未核|未见|未确认|未给|未明|未量|不确定|待核|没有|不够|不足|不具备|不通|不明|未知|无路|不一定|有无|能否|是否|不知|只要|假如|如果|希望|想要|所需|需要|至少要|打算|必须|要求|应当|能不能|可能|需退|需向|才够',clause):
            continue
        if key in clause and re.search('具备|已核|畅通|可用|可通|足够|留出|已留|已有|有一条',clause):
            return True
        if re.search(direction+r'.{0,9}(?:畅通|足够|能走|可走|可退|可移|已量|已留|留有|留出|有路|净宽|净深|净长|可用|空出|无遮挡|无障碍|实测|有\s*\d)',clause):
            return True
        if re.search(r'(?:可以|可|能|允许|可供|有足够空间|实测|已量|确认).{0,4}'+direction,clause):
            return True
    return False


def obstruction(source,key):
    # 正面证明全程能走需要完整覆盖。否定时，可直接证明一处必经位置被实体横断。
    if key not in STRAIGHT or source.get('可见性',{}).get(key)!='可见':
        return False
    text=source['内容']
    if re.search('未见阻|可能|无法判断|未确定|不确定|未挡|未横跨|没有横跨|不一定|似乎|疑似|假如|假设',text):
        return False
    coverage=source.get('覆盖') or ''
    at_required=coverage=='必经处横断' or re.search('(?:必经|中段|起点|终点|中途|起步处).{0,4}(?:受阻|横断|堵死|封闭)',coverage)
    # 必须能指出哪一段路被截断。“前景挡住镜头”或“栏杆在路外”不算。
    if not at_required:
        return False
    barrier='(?:挡住|截断|横断|封住|封死|堵住|堵死|阻断|横跨)'
    route='(?:中线|轴线|全宽|整条通道|必经点|唯一入口|必经路段|退机路线|前移路线|整条退路)'
    return bool(re.search(barrier+'[^。；，、]{0,4}'+route+'|'+route+'被[^。；，、]{0,7}'+barrier,text))


def measure(entry,refs,valid):
    """在检查证据类别、机位、覆盖和尺度后调用。结果只可收紧，不能授权一项待核或禁用的条件。"""
    key=entry['条件']
    rule=entry['直线复核']
    need(key in STRAIGHT and entry.get('机位'),'直线复核限有机位的前移通道或后退通道')
    need(isinstance(rule,dict) and set(rule)=={'需求','净空'},'直线复核要分别列需求和净空')
    need(isinstance(rule['需求'],dict) and set(rule['需求'])==set(RIG)|{'依据'},'需求须写依据、行程厘米、机身宽厘米、机身长厘米')
    need(isinstance(rule['净空'],dict) and set(rule['净空'])<=set(CLEARANCE)|{'依据'},'净空以相对起点的左、右、前、后厘米表示')
    wanted=rule['需求']
    have=rule['净空']
    design=words(wanted.get('依据'),'需求依据')
    field=words(have.get('依据'),'净空依据')
    need(design and field and set(design).isdisjoint(field),'直线复核须分开列需求来源和场地净空来源')
    need(set(field)<=set(entry.get('依据',[])),'净空依据应列在本行条件依据中')
    need(all(refs[k].get('机位',entry['机位'])==entry['机位'] for k in design),'需求与核查机位不符')
    def number(v,name):
        need(type(v) in (int,float) and v>=0 and (type(v) is int and v.bit_length()<1024 or type(v) is float and isfinite(v)) and (name not in RIG or v>0),name+' 须填有限的厘米数，需求须大于零')
        return Decimal(str(v))
    distance,width,length=(number(wanted[k],k) for k in RIG)
    need(all(refs[k]['类别']!='未知条件' for k in design),'未知条件不能代定直移需求')
    target={side:width/2 for side in CLEARANCE[:2]}
    target.update(前厘米=length/2,后厘米=length/2)
    target['后厘米' if key=='后退通道' else '前厘米']+=distance
    need(all(isfinite(float(v)) for v in target.values()),'直移总长超出可表示范围')
    measured={k:number(have[k],k) for k in CLEARANCE if have.get(k) is not None}
    reliable=all(k in valid and refs[k].get('机位')==entry['机位'] and
                 (refs[k]['类别'] in ('图片证据','模拟证据','现场实测','排演') or
                  refs[k]['类别']=='用户要求' and refs[k].get('场地说明')=='给定条件') for k in field)
    margins={k:v-target[k] for k,v in measured.items()} if reliable else {}
    missing=[k for k in CLEARANCE if k not in margins]
    lack=[k for k,m in margins.items() if m<0]
    state='不足' if lack else '待核' if missing else '覆盖'
    return dict(机位=entry['机位'],结果=state,所需={k:float(x) for k,x in target.items()},
                余量={k:float(x) for k,x in margins.items()},不足方向=lack,缺证方向=missing,
                范围='从起始机身中心量至两侧最窄处及前后边界。只核固定朝向矩形的平面包络，人员、线缆、承重、刹停和上方净空仍须另核。')

