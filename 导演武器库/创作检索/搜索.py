"""多路检索。明确约束先取交集，排序只在通过的用法之间进行。"""

import json, re, sqlite3
import 情境
from collections import Counter, defaultdict
from 跨拍 import actions, eligible, load_actions, windows
from 索引 import DB, LEX, CATS, rows, tokens, signature

ALIASES = {
    "目的": "叙事目的",
    "信息": "信息分配",
    "信息控制": "信息分配",
    "技术": "技术类别",
    "情绪": "情绪体验",
    "动作": "人物动作",
    "关系": "人物关系",
    "心理": "心理表现",
    "场景": "场景空间",
    "事件": "剧情事件",
    "风格": "视觉风格",
    "节奏": "时间与节奏",
    "空间": "空间关系",
    "元素": "可利用元素",
    "视角": "叙事视角",
}
NEG = r"(?:不要|不许|不能|不得|不想|不可|不用|不准|不做|禁止|避免|别|无须|不)(?:再|使用|采用|用|做|给|拍|切到|切|要|让镜头|让摄影机)?"
LIMITS = [
    ("推镜|推近|推入|推进|推摄|向前推|推拉|前移", "CAM_MOV_001 CAM_MOV_023", "前移通道"),
    ("后退|往后退|拉远|退机|后移|拉镜|推拉", "CAM_MOV_002 CAM_MOV_024", "后退通道"),
    ("特写|大特写|极特写|切近", "SHOT_SIZE_007 SHOT_SIZE_008 LENS_004", ""),
    ("移焦|转焦|拉焦|换焦", "FOCUS_003", ""),
    ("跟拍|跟随", "", "随行通道"),
    ("环绕|绕拍", "", "环行通道 弧形通道"),
    ("横移", "", "横移通道"),
    ("声音|音效|配音|声响", "声音", ""),
    ("运镜|移动镜头|移动摄影机|动镜头|动机位|让机位移动|移动机位", "活动机位", ""),
    ("切镜|剪辑|切换镜头|分切|切换机位", "剪辑 转场", ""),
    ("逆光", "LIGHT_001", ""),
    ("倒影|镜子|反射", "SPECIAL_007", "反射面"),
    ("正反打", "EDIT_010", ""),
    ("手持", "CAM_MOV_020 CAM_MOV_029", ""),
]
LEADS = ("观众领先", "人物领先", "同步发现", "持续未知")
DANGER = r"危险|刀|枪|凶手|杀手|歹徒|威胁|身后有人|追兵|尾随|背后有人"
AUD = r"(?:观众|我们|观者|看客)"
SEE = r"(?:看到|看见|发现|知道|知晓|知情|听见|察觉|看清|认出|看出|看到|见到|得知|意识到|明白|看|知|见)"
NOT = r"(?:没(?:有)?|未(?:曾)?|不(?:能|要|让|许|可|曾)?|不得|别)"
SPLIT = r"[，。；,;！\n]"


def facts(q):
    out = dict(须有=[], 禁用=[], 不可用=[], 信息=[], 人物=[], 待辨=[], 优先=[], 时序=[])
    # 将同一否定词支配的技术清单展开，遇到新的句子或动词便停止。
    tool_names = "(?:" + "|".join(x for x, _, _ in LIMITS) + "|" + "|".join(CATS) + ")"
    clause = NEG + tool_names + "(?:[、和及或]" + tool_names + ")+"
    q = re.sub(clause, lambda m: re.sub("[、和及或]", "、禁止", m[0]), q)

    def match(pattern):
        return re.search(pattern, q)

    for expr, tools, deps in LIMITS:
        if match(NEG + "(?:" + expr + ")"):
            out["禁用"] += tools.split()
            out["不可用"] += deps.split()
    if match(
        "退不开|没.{0,4}(退路|后退空间|退机空间)|机后.{0,4}(墙|不够)|身后是墙|后面是墙|背后是墙|无后退"
    ):
        out["不可用"].append("后退通道")
    if match("固定机位|锁死机位|只能定机|机位不动|镜头不动|摄影机不动|固定镜头"):
        out["禁用"].append("活动机位")
    if match("一镜到底|一个镜头完成|不切镜|不分切|一镜完成|单镜头"):
        out["禁用"] += ["剪辑", "转场", "多镜"]
    if match("没(有)?镜子|无反射面"):
        out["不可用"].append("反射面")
    for cat in CATS:
        if match("(?:只用|仅用|限定|必须用|只靠)" + cat):
            out["须有"].append("技术类别=" + cat)
        elif cat in q and not match(NEG + cat):
            out["优先"].append("技术类别=" + cat)
        if match(NEG + cat) and cat != "运镜":
            out["禁用"].append(cat)
    # 看见的否定属于具体主体，不能删掉整句其他人的“看见”。
    ahead = match(
        AUD
        + r"(?:比.{1,6})?(?:先于.{1,6}|领先|先行|(?:更早|先|提前|早已|已经|率先|最先|先一步|一早就|事先)"
        + SEE
        + r")"
    )
    behind = match(
        r"(?:人物|角色|主角|她|他|女主|男主|听者).{0,2}(?:领先|先知|先行)|"
        + AUD
        + r".{0,4}(?:才|晚|后知|后看|随后|稍后|后发现|慢半拍|晚一步)|"
        + AUD
        + r".{0,3}"
        + NOT
        + SEE
        + r"|"
        + NOT
        + r"让"
        + AUD
        + r".{0,2}"
        + SEE
    )
    sync = match(
        r"同步发现|同时(?:才)?"
        + SEE
        + r"|一起"
        + SEE
        + r"|一同"
        + SEE
        + r"|同一刻|同时吃惊|同时揭晓|同一瞬间|一起吓"
    )
    # “同时看清眼睛和手”描述两处可读，“观众与人物同时看到”才改变信息次序。
    if (
        sync
        and not match("同步发现|观众|角色和|人物和|主角和|我们|一起吓|同时吃惊|同时揭晓")
        and match("眼|手|肩|嘴|脸|同框|画面|构图|焦点|腰侧")
    ):
        sync = None
    secret = match(
        r"始终|一直|到底|全程|至尾|段末仍|到最后也|只闻其声|不见其人|永远|直到结束|始终未知|持续未知"
    )
    sound = match("声|响|听|闻|动静|敲门|只闻其声")
    hide = match(
        "隐藏身份|身份保留|不露(正?脸|身份)|(?:不能|别|不许|不要|不该|不应).{0,10}(?:是谁|身份|谁来了)|看不清.{0,4}(谁|脸)|不让.{0,5}认出|身份保密|不知.*是谁|认不出.*谁|不暴露身份|不揭.*身份"
    )
    no_show = match(
        r"(?:不|没|未|别|禁止|不能|不许|不准)(?:给|让|要|许|能|可)?(?:观众)?(?:看见|看到|见到|露出|拍到|见|露|揭开|揭示|交代|显示|给出|看清|发现|知道|确认|切向|出现|露脸|揭晓|入画)|看不见|看不到|不出现|不入画|不见其人|保持未知"
    )
    no_show = no_show or match(
        r"(?:不|别).{0,6}(?:观众|我们).{0,3}(?:看到|看见|知道|看清|发现|认出)|不接反打"
    )
    unknown_end = secret and no_show and not hide and not ahead
    if (
        sound
        and (no_show or match("只听|只闻"))
        and (
            secret
            or match("只听|只闻|不见其人|不露来人|不交代|不出现|不入画|不露面|看不见来人|不切向|不展示")
        )
    ):
        out["信息"].append("持续未知")
    elif unknown_end:
        out["信息"].append("持续未知")
    elif sound and match(
        "(?:再|然后|接着|最后|稍后|随后).{0,5}(?:看见|找到|切到|摇到|看到|看清|交代|揭开|显示|出现|揭示|给出).{0,7}(声源|发声|来源|人|谁|响|物)"
    ):
        out["信息"].append("先声后画")
    elif sync:
        out["信息"].append("同步发现")
    elif ahead:
        out["信息"].append("观众领先")
    elif behind or match(
        "反应先行|先(?:看|给|拍|留|见).{0,5}(?:反应|神情|表情)|先给反应|先拍反应|先见反应|先看反应|先看人物反应|先拍表情|先给表情"
    ):
        out["信息"].append("人物领先")
    elif match(
        "(?:身后|背后).{0,70}(?:完全没有察觉|仍不知|毫不知情|浑然不知|没有发觉|没发现|没注意|毫无察觉|并未察觉|全然不知)"
    ):
        out["信息"].append("观众领先")
    elif match(
        "观众.{0,4}"
        + SEE
        + ".{0,22}(?:还没|不知|未察觉|毫无|没发现)|只有观众|人物不知情|观众知情|观众先知道|观众先见|观众先发现"
    ):
        out["信息"].append("观众领先")
    if hide and "持续未知" not in out["信息"]:
        out["信息"].append("身份保留")
    if match("(?:不让|别让|禁止|不要让|不能让)观众先|观众不能先|观众不得先"):
        ahead = False
        if match("人物先|角色先|主角先") and "人物领先" not in out["信息"]:
            out["信息"].append("人物领先")
        out["信息"] = [x for x in out["信息"] if x != "观众领先"]
        out["禁用"].append("信息分配=观众领先")
    if (
        "人物领先" in out["信息"]
        and hide
        and "持续未知" not in out["信息"]
        and match("(?:不能|不让|不得).{0,9}(?:身份|是谁)")
        and not match("主角先|人物先|角色先")
    ):
        out["信息"].remove("人物领先")
    if match("先让观众(?:看到|看见|知道|发现)|先给观众看") and not out["信息"]:
        out["信息"].append("观众领先")
    if ahead and behind and match("人物先|角色先|主角先") and match("观众先") and not sync:
        out["待辨"].append("同一段出现两种先后，请按信息点分拍查询")
    for x, y in re.findall(
        r"([\u4e00-\u9fffA-Za-z]{1,6}?)(?:先|已经|早已|能)?(?:看见了?|看到了?|发现了?|认出了?)([\u4e00-\u9fffA-Za-z]{1,5})(?=[，。；,;！\n]|$)",
        q,
    ):
        if not re.search("没|不|未|别|观众|让|才|直到", x) and re.search(
            SPLIT + re.escape(y) + r".{0,4}(?:没|不|未|毫无)", q
        ):
            out["人物"].append([x, "看见", y])
            out["人物"].append([y, "未察觉", x])
    if "→" in q or match("先.+(?:然后|再|接着|最后|才)"):
        out["时序"] = [
            v.strip()
            for v in re.split(r"→|然后|接着|最后|再|才|先(?!生)", q)
            if len(v.strip(" ，。")) >= 2
        ][:8]
    for k in ("禁用", "优先", "须有", "不可用"):
        out[k] = sorted(set(out[k]))
    return out


class Search:
    def __init__(self, path=DB, vector=True):
        self.con = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
        self.meta = json.loads(self.con.execute("SELECT data FROM meta").fetchone()[0])
        if self.meta["摘要"] != signature():
            raise ValueError("知识源已变，请执行 --重建")
        self.docs = {i: json.loads(r) for i, r in self.con.execute("SELECT rowid,body FROM doc")}
        self.ids = defaultdict(set)
        self.vocab = defaultdict(dict)
        self.post = defaultdict(set)
        for i, r in self.docs.items():
            k = r["编号"]
            for name in (k, k.split("@")[0], *r.get("旧号", {})):
                self.ids[name].add(i)
            for tag in r["标签"]:
                d, v = tag.split("=", 1)
                self.vocab[d][v] = v
            for t in r["手段"]:
                self.post[t].add(i)
        for d, table in self.meta["词典"].items():
            for v, row in table.items():
                for alias in [v, *row["别称"]]:
                    self.vocab[d][alias] = v
        for d, table in LEX.items():
            for t, names in table.items():
                for a in names:
                    self.vocab[d].setdefault(a, t)
        self.action_tests = load_actions(self.ids)
        情境.check_refs(self.ids)
        self.rules = []
        for r in rows("剧情线索.tsv"):
            keys = r["优先比较"].split()
            goals = r["可联想目的"].split()
            if any(k not in self.ids for k in keys) or any(v not in self.meta["上位"] for v in goals):
                raise ValueError("无效剧情线索 " + str(r))
            self.rules.append((re.compile(r["剧情表达"]), r["解释"], keys, goals))
        self.encoder = None
        self.mode = "词典与全文"
        if vector and self.meta["向量"]:
            try:
                from 本地向量 import Encoder

                model = Encoder()
                self.matrix = model.np.stack(
                    [
                        model.np.frombuffer(b, dtype="<f4")
                        for (b,) in self.con.execute("SELECT vec FROM doc ORDER BY rowid")
                    ]
                )
                self.examples = model.np.stack(
                    [
                        model.np.frombuffer(b, dtype="<f4")
                        for (b,) in self.con.execute("SELECT vec FROM motif ORDER BY rowid")
                    ]
                )
                self.encoder = model
                self.mode = "本地语义、词典与全文"
            except (ImportError, ValueError, OSError) as e:
                self.mode += "（语义未启用，" + str(e) + "）"

    def lookup(self, tag):
        return {i for (i,) in self.con.execute("SELECT i FROM tag WHERE t=?", (tag,))}

    def filt(self, expr):
        m = re.fullmatch(r"([^!=]+)(!=|=~|=)(.+)", expr)
        if not m:
            raise ValueError("条件格式应为 维度=词 或 维度!=词")
        d, op, vals = m.groups()
        d = ALIASES.get(d, d)
        ids = set()
        for v in vals.split("|"):
            if d == "手段":
                k = self.meta["别名"].get(v, v)
                if k not in self.meta["分类"]:
                    raise ValueError("未知手段 " + v)
                ids.update(self.post[k])
            elif d == "条件":
                if v not in self.meta["条件"]:
                    raise ValueError("未知依赖 " + v)
                ids.update(i for i, r in self.docs.items() if v in r["依赖"])
            elif d in ("分库", "类型"):
                if d == "分库" and v == "案例参考":
                    ids.update(i for i, r in self.docs.items() if r.get("原案例") or r.get("片例"))
                elif d == "分库" and v == "拍法":
                    ids.update(i for i, r in self.docs.items() if r["类型"] != "完整镜序")
                else:
                    group = {i for i, r in self.docs.items() if r[d] == v}
                    if not group:
                        raise ValueError("未知分库或类型 " + v)
                    ids.update(group)
            else:
                dim = "上位目的" if d == "叙事目的" and v in self.vocab["上位目的"] else d
                term = self.vocab.get(dim, {}).get(v)
                if not term:
                    raise ValueError("无法识别条件 " + d + "=" + v)
                ids.update(self.lookup(dim + "=" + term))
        return op == "!=", ids

    def full(self, q):
        grams = list(dict.fromkeys(tokens(q).split()))
        best = {}
        for n in range(0, len(grams), 180):
            clause = " OR ".join('"' + w + '"' for w in grams[n : n + 180])
            for i, score in self.con.execute(
                "SELECT rowid,-bm25(search,4,2,1,0.6) FROM search WHERE search MATCH ? ORDER BY 2 DESC LIMIT 120",
                (clause,),
            ):
                best[i] = max(best.get(i, 0), score)
        return best

    def order(self, parts, r):
        if not parts or not r.get("镜次"):
            return []
        results = []
        for i, m in enumerate(r["镜次"], 1):
            line = m["任务"] + m["声画"] + m["信息"]
            words = set(tokens(line).split())
            score = [len(set(tokens(t).split()) & words) for t in parts]
            for j, s in enumerate(score):
                if s:
                    results.append((j, i, s))
        # 最大保序匹配，单个镜次不重复消费。
        chains = [[]]
        for j, i, s in results:
            prev = max(
                (c for c in chains if not c or (c[-1][0] < j and c[-1][1] < i)),
                key=lambda c: (len(c), sum(z[2] for z in c)),
            )
            chains.append(prev + [(j, i, s)])
        return [i for j, i, s in max(chains, key=lambda c: (len(c), sum(z[2] for z in c)))]

    def candidates(self, q, filters, f, contexts=None):
        """原文和导演表单共用候选边界。先执行全部硬限制，再允许各路排序。"""
        hits = actions(q, self.action_tests)
        ids = set(self.docs)
        contexts = contexts if contexts is not None else [情境.analyze(q)]
        for ctx in contexts:
            for code in 情境.incompatible(ctx):
                ids -= self.ids[code]
            if ctx["原位"]:
                ids = {i for i in ids if not {"行走通路", "随行通道"}.intersection(self.docs[i]["依赖"])}
        if q and not q.startswith("《"):
            for code in eligible(q, hits):
                ids.difference_update(self.ids[code])
        for expr in [*filters, *f["须有"], *("信息=" + v for v in f["信息"])]:
            neg, subset = self.filt(expr)
            if neg:
                ids -= subset
            else:
                ids &= subset
        film = re.search("《([^》]+)》", q)
        if film:
            ids = {i for i in ids if film[0] in self.docs[i].get("片例", "")}
        bad = set(f["禁用"])
        cats = self.meta["分类"]
        for name, k in self.meta["别名"].items():
            if len(name) >= 2 and name in q and re.search(NEG + re.escape(name), q):
                bad.add(k)
        f["禁用"] = sorted(bad)
        for i in list(ids):
            r = self.docs[i]
            ts = set(r["手段"])
            # 明示禁词也匹配基础技法的主名、别称，防止全文和类比把禁用手段排回来。
            if (
                bad.intersection(ts | set(r["标签"]) | {cats[k] for k in ts})
                or set(f["不可用"]).intersection(r["依赖"])
                or "多镜" in bad
                and (
                    r.get("镜次")
                    or re.search("切回|直切|分切|切到|切向|切出|再切", r["执行"].get("声画", ""))
                )
                or "活动机位" in bad
                and any(cats[k] == "运镜" and k != "CAM_MOV_003" for k in ts)
            ):
                ids.discard(i)
        return ids, hits, film

    def score_original(self, q, ids, hits, f, restricted=False, analogies=True, ideas=False, context=None):
        """先给原文评分，直接检索和导演表单共用同一套规则。"""
        result = {}
        bad = set(f["禁用"])
        score = Counter()
        why = defaultdict(list)

        def reward(pool, points, note):
            for i in ids.intersection(pool):
                score[i] += points
                if note and note not in why[i]:
                    why[i].append(note)

        cues = []

        def boost(keys, note, base=60):
            for n, k in enumerate(keys):
                reward(self.ids[k], max(10, base - n * 6), note)

        ctx = 情境.analyze(q) if context is None else context
        if ctx:
            hints = {}
            for code, weight, note in 情境.references(ctx):
                for i in self.ids[code] & ids:
                    if weight > hints.get(i, (0, ""))[0]:
                        hints[i] = (weight, note)
            for i, (points, note) in hints.items():
                reward([i], points, note)
        evidence = {}
        for hit in hits:
            for i in self.ids[hit.key] & ids:
                if i in evidence:
                    continue
                evidence[i] = hit
                cues.append(hit.name)
                reward([i], hit.weight, hit.name)
        for regex, note, keys, goals in self.rules:
            if regex.search(q) and any(ids & self.ids[k] for k in keys):
                cues.append(note)
                boost(keys, note)
                for v in goals:
                    reward(self.lookup("叙事目的=" + v), 12, v)
        if re.search("隔桌|餐桌|桌子|饭桌", q) and "同处却在疏远" in cues:
            boost(["USE_008", "COMP_008"], "桌面分界", 62)
        if "事后才意识到对方离开" in cues:
            boost(["USE_007", "MIX_007"], "习惯落空", 85)
        if f["人物"]:
            boost(["USE_012"], "单向视线", 155)
        if "观众领先" in f["信息"] and re.search(
            "(?:普通|不是危险|没有危险|无害|父亲|孩子|朋友|同学|送餐|等候)", q
        ):
            boost(["USE_015"], "只透露到场", 120)
        if "人物领先" in f["信息"]:
            if re.search("文件|通知|纸|信件|检查单|消息|内容|正文", q):
                boost(["USE_014", "MIX_057@默认"], "正文保密", 95)
            boost(["VIS_007", "VIS_010"], "人物先知", 32)
        if "持续未知" in f["信息"]:
            if not re.search("声音|响|听|闻|声|动静", q):
                boost(["USE_013"], "不给反打", 125)
            boost(["MIX_013@止于反应", "USE_006", "MIX_046@隔门听声"], "不揭开来源", 38)
        if "先声后画" in f["信息"]:
            boost(["MIX_013@默认", "MIX_013@切向声源"], "听见后揭示来源", 90)
        if "观众领先" in f["信息"] and re.search(DANGER, q):
            boost(["MIX_014@默认", "MIX_014@插镜", "SEQ_002", "POV_002"], "人物未察觉", 34)
        if re.search(DANGER, q) and any(t in f["信息"] for t in ("人物领先", "同步发现")):
            boost(["MIX_014@反应先行", "MIX_014@同步"], "危险揭示时点", 110)
        if re.search("序列|镜序|一组镜头|怎么剪|镜头顺序", q):
            reward([i for i in ids if "镜次" in self.docs[i]], 55, "整段借用")
        for t in f["优先"]:
            reward(self.lookup(t), 36, t)
        for d in (
            "叙事目的",
            "上位目的",
            "空间关系",
            "情绪体验",
            "可利用元素",
            "视觉机制",
            "状态变化",
            "人物关系",
            "心理表现",
            "人物动作",
            "视觉风格",
            "剧情事件",
            "互动状态",
            "时间与节奏",
            "注意力引导",
            "叙事视角",
            "执行偏好",
            "场景空间",
            "运动条件",
        ):
            seen = set()
            for a, v in self.vocab[d].items():
                if len(a) > 1 and a in q and v not in seen and not re.search(NEG + re.escape(a), q):
                    seen.add(v)
                    reward(
                        self.lookup(d + "=" + v),
                        34 if d in ("叙事目的", "上位目的") else 9,
                        d + "=" + v,
                    )
        for name, k in self.meta["别名"].items():
            if (
                len(name) >= 2
                and name in q
                and not (name.endswith("推") and name + "开" in q)
                and not re.search(NEG + re.escape(name), q)
            ):
                reward(self.ids[k], 42, name)
                reward(self.post[k], 20, name)
        for v in LEADS:
            if v in q and "信息分配=" + v not in bad:
                reward(self.lookup("信息分配=" + v), 28, v)
        result["线索"] = cues
        for i in ids:
            if restricted or f["信息"] or f["须有"]:
                score[i] += 1
                why[i].extend(f["信息"])
        full = self.full(q)
        best = max(full.values(), default=1)
        for i in ids.intersection(full):
            reward([i], 32 * full[i] / max(best, 1e-6), "正文相近")
        if q and self.encoder:
            vec = self.encoder.query_windows(q)
            result["语义窗口"] = len(vec)
            sims = self.encoder.np.einsum("ij,kj->ki", self.matrix, vec).max(axis=0)
            for pos, idx in enumerate((-sims).argsort()[:24]):
                if sims[idx] > 0.40:
                    reward([int(idx) + 1], 24 / (1 + pos / 5), "语义相近")
        if q and self.encoder and analogies:
            similarity = self.encoder.np.einsum("ij,kj->ki", self.examples, vec).max(axis=0)
            used_cues = set()
            for idx in (-similarity).argsort()[:6]:
                title, keys, example = self.meta["类比"][idx]
                if similarity[idx] < 0.51 or len(used_cues) >= 2:
                    break
                if title in used_cues:
                    continue
                weight = (36 if not used_cues else 23) + min(15, 100 * (float(similarity[idx]) - 0.51))
                if cues:
                    weight *= 0.72
                boost(keys, "类比·" + title, weight)
                used_cues.add(title)
        ordered = {}
        for i in ids:
            path = self.order(f["时序"], self.docs[i])
            if len(path) >= 2:
                ordered[i] = path
                reward([i], 19 * len(path), "镜次顺序相符")
        if ideas:
            for i, _ in score.most_common(3):
                for k in self.docs[i]["手段"]:
                    for edge in self.meta["关系"].get(k, []):
                        if edge[0] in ("alternative_to", "compatible_with", "enhances"):
                            reward(self.ids[edge[1]], 14, "可联想 " + self.meta["名称"][k])
        return score, why, evidence, ordered, result

    def search(self, q="", filters=(), limit=5, ideas=False, global_rules=None):
        q = q.strip()
        if not q and not filters:
            raise ValueError("请给出剧情或筛选条件")
        if len(q) > 4000:
            raise ValueError("请按一场或一拍查询")
        f = facts(q)
        if global_rules:
            for k in ("须有", "禁止效果", "禁用", "不可用"):
                if k in f:
                    f[k] = sorted(set(f[k] + global_rules[k]))
        result = dict(
            输入=q, 筛选=list(filters), 解析=f, 检索=self.mode, 建议=[], 范围="创作参考，依赖需另核实"
        )
        if f["待辨"]:
            return result
        if q and not filters and (len(set(q.strip())) == 1 or not re.search("[一-鿿a-zA-Z0-9]", q)):
            result["提示"] = "线索不足，请补充动作或想表达的效果。"
            return result
        ctx = 情境.analyze(q)
        if 情境.guide(ctx):
            result["导演参考"] = 情境.guide(ctx)
        ids, hits, film = self.candidates(q, filters, f, [ctx])
        cats = self.meta["分类"]
        if not ids:
            result["提示"] = "没有同时满足约束的用法，保留所有禁止项。"
            return result
        score, why, evidence, ordered, diagnostics = self.score_original(
            q, ids, hits, f, filters or film, ideas=ideas, context=ctx
        )
        result.update(diagnostics)
        used = set()
        taken = set()
        if q and not (film or filters or f["信息"] or f["须有"]):
            score = Counter({k: v for k, v in score.items() if v >= 8})
        if q and evidence:
            # 同一段里，先比较能由多拍共同证实的结构，单拍建议照原文顺序另列。
            def passage(h):
                start = max(q.rfind(mark, 0, h.start) for mark in "。？！\n；") + 1
                end = min(
                    [v + 1 for mark in "。？！\n；" if (v := q.find(mark, h.end)) != -1] + [len(q)]
                )
                if end < len(q) and q[end] in '"”」':
                    end += 1
                return q[max(start, h.start - 48) : min(end, h.end + 48)].strip()

            if len(q) > 110 or len(evidence) >= 4:
                for i, h in evidence.items():
                    if self.docs[i].get("镜次"):
                        score[i] += 90
            result["跨拍关联"] = [
                dict(依据=h.name, 编号=self.docs[i]["编号"], 对应原文=passage(h))
                for i, h in evidence.items()
                if self.docs[i].get("镜次")
            ]
            result["逐拍线索"] = [
                dict(
                    依据=h.name,
                    编号=self.docs[i]["编号"],
                    名称=self.docs[i]["名称"],
                    对应原文=passage(h),
                    **self.docs[i]["执行"],
                )
                for i, h in evidence.items()
                if not self.docs[i].get("镜次")
            ]
        while len(result["建议"]) < limit and score:

            def priority(i):
                r = self.docs[i]
                methods = set(r["手段"])
                kinds = {cats[k] for k in methods}
                extra = 0 if not taken else (len(kinds - taken) > 0) * (24 if ideas else 8)
                return score[i] + extra - (45 if ideas else 30) * int(
                    r["编号"].split("@")[0] in used
                ), -i

            i = max(score, key=priority)
            s = score.pop(i)
            if q and not result["建议"] and s > 40:
                score = Counter(
                    {
                        k: v
                        for k, v in score.items()
                        if v >= s * (0.48 if evidence else 0.30) or k in evidence
                    }
                )
            r = self.docs[i]
            used.add(r["编号"].split("@")[0])
            taken.update(cats[k] for k in r["手段"])
            rec = dict(
                编号=r["编号"],
                名称=r["名称"],
                分库=r["分库"],
                依据=why[i],
                建议手段=[self.meta["名称"][k] for k in r["手段"]],
                待核=r["依赖"],
                **r["执行"],
                原文=r["原文"],
            )
            if i in evidence:
                h = evidence[i]
                rec["对应原文"] = passage(h)
            if r.get("片例"):
                rec["片例"] = r["片例"]
            if r.get("案例"):
                rec["案例"] = r["案例"]
            if r["类型"] == "原创迁移":
                rec["举例"] = r["原案例"]
            if r.get("镜次"):
                rec["相关镜次"] = ordered.get(i, [])
                rec["最少镜组"] = {
                    k: v
                    for k, v in r["取段"].items()
                    if i in evidence
                    or k.split("=")[1] in why[i]
                    or k in filters
                    or k.split("=")[1] in q
                }
            if f["人物"] and r["编号"].startswith("USE_012"):
                x, _, y = f["人物"][0]
                for k in ["前提", "触发", "声画", "揭示", "失效", "替代及代价"]:
                    rec[k] = re.sub("[甲乙]", lambda m: x if m[0] == "甲" else y, rec[k])
            result["建议"].append(rec)
        if not result["建议"]:
            result["提示"] = "线索不足，请补充想让观众看到的变化。"
        return result

    def scene(self, q, filters=(), limit=3, ideas=False):
        """全文保留跨拍证据，局部重新判断视角，整场的明确禁止项仍生效。"""
        report = self.search(q, filters, limit, ideas)
        global_rules = report["解析"]
        chunks = []
        for start, end in windows(q, actions(q, self.action_tests)):
            if not q[start:end].strip():
                continue
            result = (
                report
                if start == 0 and end == len(q)
                else self.search(q[start:end], filters, min(limit, 3), ideas, global_rules)
            )
            chunks.append(
                dict(范围=[start, end], 输入=q[start:end], 建议=result["建议"][:3], 解析=result["解析"])
            )
        report["分段参考"] = chunks
        return report

    def segment(self, expr):
        """展示原顺序内由给定镜组承担的功能，替换路径不混入默认镜。"""
        code, sep, ns = expr.partition(":")
        if not sep or code not in self.ids or not code.startswith("SEQ_"):
            raise ValueError("请用 --取段 SEQ_002:3,4")
        r = self.docs[next(iter(self.ids[code]))]
        picks = list(map(int, ns.replace("，", ",").split(",")))
        if not picks or picks != sorted(set(picks)) or min(picks) < 1 or max(picks) > len(r["镜次"]):
            raise ValueError("镜次须在原范围内严格递增")
        selected = [r["镜次"][i - 1] for i in picks]
        labels = {}
        missing = {}
        for k, groups in r["取段"].items():
            good = [g for g in groups if set(g) <= set(picks)]
            if good:
                labels[k] = good
            elif k.startswith(("叙事目的=", "信息分配=")):
                missing[k] = groups
        return dict(
            原卡=code,
            名称=r["名称"],
            原段前提=r["执行"]["前提"],
            取镜=selected,
            可承接=labels,
            未满足及最少镜组=missing,
            退出条件=r["执行"]["失效"],
            可选替换=[v for v in r["替换"] if v["镜次"] in picks],
            替换失效={k: v for k, v in r["替换失效"].items() if int(k.split("@")[0]) in picks},
            提醒="上述标签只对默认镜次生效。省略的铺垫须由上文建立，替换及同机条件需按具体场地复核。",
        )
