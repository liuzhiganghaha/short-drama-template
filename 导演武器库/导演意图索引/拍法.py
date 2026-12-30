"""按导演意图查证据、比较分支，或按编号读原卡。"""
import argparse
import json
import sys
from pathlib import Path
from 编目 import LABELS, REL, loads, maintain, need
from 检索单 import revise, Request
from 填单 import blank, suggest, vocabulary, review
from 拍法库 import Library


def get_input(name, stdin=None):
    if name=='-':
        return loads(sys.stdin.read() if stdin is None else stdin)
    return loads(Path(name).read_text(encoding='utf-8-sig'))


def compare(old,new):
    def keyed(result):
        return {(r['编号'],r['用法']):r for entries in result['核对'].values() for r in entries}
    a,b=keyed(old),keyed(new)
    return [dict(编号=k,用法=q,原=a.get((k,q)),现=b.get((k,q))) for k,q in sorted(a.keys()|b.keys())
            if a.get((k,q))!=b.get((k,q))]


def make_parser():
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument('--帮助',action='help',help=argparse.SUPPRESS)
    group=parser.add_mutually_exclusive_group()
    for flag in ('校验','重建','统计','词表','空单'):
        group.add_argument('--'+flag,action='store_true')
    for flag in ('查询','查词','关系','条件','找词','预检'):
        group.add_argument('--'+flag)
    group.add_argument('--展开',nargs='+',metavar='编号',help='一次读一个或多个 编号@用法，按输入顺序返回')
    group.add_argument('--登记图片',nargs='+',metavar='图档',help='生成待读图的依据草稿，仅登记本地显式文件')
    parser.add_argument('--比对图片',nargs='+',metavar='图档',help='与 --预检 同用，核对填写后的实际文件及编号')
    parser.add_argument('--维度',help='用于 --词表 或 --找词，可用中英文维度名')
    parser.add_argument('--基于',help='与 --查询 修订单共同使用，锁定原剧情，报告受影响的用法')
    parser.add_argument('--层',action='append',choices=['L1','L2','L3'])
    parser.add_argument('--核对采用',help='与 --查询 同用，核指定采用稿 JSON 的引用、取舍与时点证据')
    parser.add_argument('--镜次',type=int)
    parser.add_argument('--数量',type=int,help='每层每状态上限，默认 3，0 为全部。指定深度时只收紧筛板总数')
    for flag in ('案例','正文','仅已核实','调试','扩展','全匹配'):
        parser.add_argument('--'+flag,action='store_true')
    parser.add_argument('--查',help='极简探索，目的=引导注意 信息=观众领先 情绪=紧张|心虚')
    parser.add_argument('--自由描述')
    parser.add_argument('--联想',help=argparse.SUPPRESS)
    parser.add_argument('--禁止效果',action='append',default=[])
    parser.add_argument('--避开依赖',action='append',default=[])
    parser.add_argument('--稀缺度',action='store_true',help='仅在探索同分时比较直接标签频次')
    parser.add_argument('--深度',choices=['常规','重点','核心'],help='按节拍返回创意筛板，最多 3、8、16 张')
    parser.add_argument('--近场',action='append',default=[],metavar='卡号',help='最近两场已用，可重复传入')
    parser.add_argument('--呼应',action='append',default=[],metavar='卡号',help='有意复现，免除近场降权')
    parser.add_argument('词',nargs='*',help='快查可写 维度=词')
    return parser


def run(argv=None, *, lib=None, stdin=None, parser=None):
    args=(parser or make_parser()).parse_args(argv)
    if args.数量 is None:
        args.数量=0 if args.深度 else 3
    need(args.深度 or not (args.近场 or args.呼应),'近场和呼应请与 --深度 同用')
    need(not args.深度 or not (args.登记图片 or args.校验 or args.重建 or args.空单),'创意筛板请与维护命令分开')
    need(not args.比对图片 or args.预检,'比对图片与 --预检 同用')
    if args.登记图片:
        from 图证 import manifest
        return manifest(args.登记图片)
    need(args.数量>=0,'数量不能为负')
    need(not args.维度 or args.词表 or args.找词,'请与 --词表 或 --找词 同用')
    need(not args.基于 or args.查询 or args.预检,'请指定修订单')
    need(not args.词 or not any([args.预检,args.查询,args.展开,args.词表,args.找词,args.统计,args.空单,args.查词,args.关系,args.条件,args.重建,args.校验]),'快查词和其他命令请分开使用')
    if args.核对采用 is not None:
        need(args.查询 and not any([args.层,args.扩展,args.全匹配,args.仅已核实,args.调试]),
             '核对采用与 --查询 同用。层、扩展和匹配方式写入原检索单。')
    need([args.查询,args.预检,args.基于,args.核对采用].count('-')<=1,'标准输入只能用一次')
    if args.空单:
        return blank()
    if args.校验 or args.重建:
        return maintain(args.重建)
    if lib is None:
        lib=Library()
    if args.深度 or args.查 is not None or args.自由描述 is not None or args.禁止效果 or args.避开依赖 or args.稀缺度:
        need(not any([args.词表,args.查词,args.找词,args.关系,args.条件,args.预检,args.展开,args.基于,args.核对采用,
                      args.统计,args.案例,args.正文,args.镜次,args.调试]),'探索请与其他命令分开')
        from 探索 import explore
        return explore(lib,args,get_input(args.查询,stdin) if args.查询 else {})
    if args.词表:
        return vocabulary(lib,args.维度)
    if args.找词 is not None:
        return suggest(lib,args.找词,args.维度,args.数量)
    if args.统计:
        return lib.index['统计']
    if args.展开:
        if len(args.展开)==1:
            return lib.detail(args.展开[0],args.案例,args.正文,args.镜次)
        need(args.镜次 is None,'指定镜次请单独展开一张序列')
        details=[]
        seen=set()
        for name in dict.fromkeys(args.展开):
            code=lib.resolve(name.partition('@')[0])
            item=lib.detail(name,args.案例,args.正文 and code not in seen)
            if args.正文 and code in seen:
                item['原文见']=code
            details.append(item)
            seen.add(code)
        return dict(批量展开=details)
    if args.关系:
        return dict(类型=REL,关系=lib.links(lib.resolve(args.关系)))
    if args.条件:
        return lib.data['条件'][args.条件]
    if args.查词:
        title,_,word=args.查词.partition('=')
        need(title in LABELS,'查词请写 维度=词')
        return lib.word(LABELS[title],word)
    need(not (args.案例 or args.正文 or args.镜次 is not None),'请同时指定 --展开 编号')
    need(not (args.查询 and args.词),'使用检索单时请将词写在单内')
    raw={'检索词':args.词} if args.词 else get_input(args.查询 or args.预检 or '-',stdin)
    need(isinstance(raw,dict),'检索单应为对象')
    if args.基于:
        base=get_input(args.基于,stdin)
        Request(base,lib)
        raw=revise(base,raw)
    if args.核对采用 is not None:
        from 采用核对 import audit
        return audit(lib,raw,get_input(args.核对采用,stdin))
    if args.预检:
        request=Request(raw,lib)
        result=review(request)
        if args.比对图片:
            from 图证 import compare as compare_images
            result['图档比对']=compare_images(request.refs,args.比对图片)
        return result
    def search(r,**kw):
        x=dict(r)
        for field in ('扩展','全匹配'):
            if getattr(args,field):
                x[field]=True
        return lib.lookup_request(x,args.数量,args.层,args.仅已核实,args.调试 or args.基于,**kw)
    prev=search(base,keep=True) if args.基于 else None
    out=search(raw,previous=lib.previous if prev else None)
    if args.基于:
        out['变化']=compare(prev,out)
        affected=[]
        for change in out['变化']:
            code=change['编号']
            if lib.cards[code]['层']!='L3':
                continue
            def checks(field):
                return {x['镜次']:x for x in (change[field] or {}).get('逐镜',[])}
            past,now=checks('原'),checks('现')
            for n in sorted(past.keys()|now.keys()):
                if past.get(n)!=now.get(n):
                    shots=lib.parts(code)['镜']
                    def seam(i):
                        step=now.get(i)
                        if not step:
                            return None
                        path=next(x for x in step['路径'] if x['键']==step['选用'])
                        if path['冲突']:
                            return '此镜无可执行路径，先处理冲突'
                        if step['选用']=='默认':
                            return shots[i-1]['切点']
                        return next(v['衔接'] for v in lib.data['序列'][code]['替换']
                                    if v['镜次']==i and v['键']==step['选用'])
                    affected.append(dict(序列=code,镜次=n,原=past.get(n,{}).get('选用'),现=now.get(n,{}).get('选用'),
                                         接前=seam(n-1) if n in now else None,接后=seam(n)))
        out['受影响镜次']=affected
        if base.get('五问',{})!=raw.get('五问',{}):
            out['五问修订']={t:dict(原=base.get('五问',{}).get(t),现=x) for t,x in raw['五问'].items()
                             if x!=base.get('五问',{}).get(t)}
        out['修订后检索单']=raw
        if not args.调试:
            out.pop('核对')
    return out


if __name__=='__main__':
    try:
        print(json.dumps(run(),ensure_ascii=False,indent=2))
    except (ValueError,KeyError,OSError,TypeError,AttributeError,ImportError,IndexError,RecursionError) as exc:
        print(json.dumps({'错误':str(exc)},ensure_ascii=False),file=sys.stderr)
        sys.exit(2)
