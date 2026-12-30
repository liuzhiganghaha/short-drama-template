"""动作和重复对白的证据来自输入中的连续片段，避免按人名或单个道具推荐。"""

import re
from dataclasses import dataclass
from 索引 import rows


@dataclass(frozen=True)
class Hit:
    name: str
    key: str
    start: int
    end: int
    weight: int


def load_actions(ids):
    tests = []
    for r in rows("表演线索.tsv"):
        k = r["用法"]
        if k not in ids:
            raise ValueError("无效拍法 " + k)
        tests.append((r["观察点"], k, re.compile(r["动作与条件"], re.S), re.compile(r["反例"])))
    return tests


# 对白必须来自独立的说话行。请求中的示范字、旁白转述和连续口吃不算第二次回答。
REPLY = re.compile(
    r'(?:^|[\n。！？；”"」])\s*([一-鿿A-Za-z]{1,8})(?:（[^）]{0,26}）)?[：:]\s*[“"「]?([^”"」\n]{1,55})',
    re.M,
)
SHORT = re.compile("嗯+|好|在|我在|是|行|哎|到|听见了|听到了|知道了|可以|能|没事|收到|好啊")


def dialogue(q):
    previous = None
    turns = []
    for m in REPLY.finditer(q):
        words = re.sub(r"[\s，。、,.？?！!…~～]", "", m[2])
        turns.append((m[1], words, m.start(1), m.end()))
        if not SHORT.fullmatch(words):
            continue
        if previous is not None:
            first = turns[previous]
            between = turns[previous + 1 : -1]
            if (
                first[:2] == (m[1], words)
                and m.start() - first[3] < 220
                and len(between) == 1
                and between[0][0] != m[1]
                and not re.search("重放|复述|回放|录音|回声|重播", q[first[3] : m.start()])
            ):
                yield Hit("同一人再次短答", "SEQ_045", first[2], m.end(), 176)
        previous = len(turns) - 1


def actions(q, tests):
    found = []

    def add(name, key, a, b, points=120):
        found.append(Hit(name, key, a, b, points))

    for name, key, pattern, veto in tests:
        for m in pattern.finditer(q):
            context = m[0]
            if key == "SEQ_049":
                prefix = re.split(r"[。！？；\n]", q[max(0, m.start()-14):m.start()])[-1]
                if re.search("约定|准备|打算|计划|提议|假如|商量好|如果|明天|将要", prefix):
                    continue
            if key == "USE_023":
                # 通信故障往往在同一句的前半截交代。
                left = max(q.rfind(mark, 0, m.start()) for mark in "。！？；\n") + 1
                context = q[max(left, m.start() - 24) : m.end()]
                if not re.search("哭|哽|噎|喘|气息|抽泣|换气|呼吸|哆嗦|泣不成声", context):
                    continue
            if veto.search(context) or re.search(
                r"没有|不要|未能|并未|不许|禁止", q[max(0, m.start() - 2) : m.start()]
            ):
                continue

            add(name, key, m.start(), m.end(), 180 if key.startswith("SEQ_") else 120)
    found.extend(dialogue(q))
    for m in re.finditer(
        "(?:两次|两声|第二次|又一声|第二声).{0,10}(?:答复|应声|回答|回应|嗯|短答)|(?:应了|答了|回应了).{0,4}(?:两次|两声)",
        q,
    ):
        context = q[max(m.start() - 12, 0) : m.end() + 10]
        if not re.search("没|不再|不答|不是|无人|不应|重放|回放|不回应|没有|落空|未等到", context):
            add("重复应答", "SEQ_045", m.start(), m.end(), 145)
    if re.search("同一双手|同一只手|同一对手|两只手|同一个触点|两次触碰", q) and re.search(
        "反过来|主动方|交换|换了|轮到|反手", q
    ):
        add("触点相同，主动方改变", "SEQ_044", 0, len(q), 155)
    for m in re.finditer(
        "前场原声|原录音|原声|场一的.{0,5}声|之前的声音|先前的录音|原来的声音|旧录音|上一场的声音|旧声|早先的录音",
        q,
    ):
        start = max(0, m.start() - 90)
        part = q[start : m.end() + 65]
        if re.search(
            "延续|跨[场过到]|继续响|切去|切到|转到|另一处|另一个空间|另一空间|异地|换了地方|换了位置|覆盖|画外|另一头",
            part,
        ) and not re.search(
            "没有原声|没有录音|不使用原声|别用原声|无原声|重录|没有旧录音|没录到", part
        ):
            bridge = [h.start for h in found if h.key == "USE_028" and 0 <= m.start() - h.start <= 90]
            add("复用原声跨场", "USE_020", max(bridge, default=m.start()), m.end(), 150)
    for a, b, name, key in [
        ("USE_016", "USE_017", "触点重现，主动方改变", "SEQ_044"),
        ("USE_025", "USE_026", "松弛之后重新紧张", "SEQ_046"),
    ]:
        for latter in [v for v in found if v.key == b]:
            before = [v for v in found if v.key == a and 0 <= latter.start - v.end <= 420]
            if not before:
                continue
            first = before[-1]
            if key == "SEQ_044":
                prior = set(re.findall("[左右]手", q[first.start : first.end]))
                now = set(re.findall("[左右]手", q[latter.start : latter.end]))
                if prior and now and prior.isdisjoint(now):
                    continue
                if re.search("换了人|另一对|换了一双|另一双手|换到另一天", q[first.end : latter.start]):
                    continue
            add(name, key, first.start, latter.end, 168 if key == "SEQ_044" else 159)
    if any(h.key == "USE_020" for h in found):
        found = [
            h
            for h in found
            if h.key != "USE_028"
            or not any(v.key == "USE_020" and abs(v.start - h.start) < 120 for v in found)
        ]
    return sorted(found, key=lambda h: (h.start, h.end))


def message_evidence(q):
    # 手机是道具。只有屏幕、收发、编辑或通知动作才能支持消息分支。
    cleaned = re.sub(
        "(?:没有|没|不曾|未|并未|不|禁止|不要)(?:收到|发送|读到|发|看|展示|打开|查看|接到|响起)?(?:任何|新|一条|过)?(?:手机)?(?:微信|短信|消息|通知|来信|屏幕|信息)",
        "",
        q,
    )
    return bool(
        re.search(
            "手机消息|手机信息|微信|短信|来信|扣屏|扣下手机|扣住屏幕|输入框|聊天框|对话框|光标|退格|草稿|写了又删|删了又写|删掉.*回复|敲完.*删|输入.*删|打完.*删|没发出去|只发了|发送|屏幕内容|消息|提示音|来电显示|推送|(?:屏幕|手机屏|通知).{0,8}(?:内容|亮|弹|显示|写着|字|连|提醒|读)|(?:读|看|收到|发出|发来|跳出|弹出).{0,6}(?:屏幕|手机屏|通知|信息)",
            cleaned,
        )
    )


def eligible(q, hits):
    """不满足前提的分支也不能从全文、向量或联想绕回。"""
    seen = {h.key for h in hits}
    blocked = set()
    if not message_evidence(q) and not re.search("表现消息牵动|MIX_057", q):
        blocked.update(["MIX_057", "USE_014"])
    if not re.search(
        "目光|视线|发现|猜|注意|看[清见到向]|打量|突出|认出|反光|对戒|两枚|信物|亮边|首饰|引导|特写|强调|物件|胸针|看到",
        q,
    ):
        blocked.update(["USE_001", "USE_002", "USE_003"])
    for key in ("SEQ_044", "SEQ_045", "SEQ_046", "SEQ_047", "SEQ_048", "SEQ_049", "USE_020", "USE_023", "USE_029"):
        if key not in seen and key not in q:
            blocked.add(key)
    if re.search(
        "(?:没有|未能|没能|没|始终不|始终没|未|不再|无人|没人)(?:能|有|再|作出|得到|任何)?(?:回应|应声|开口|回答|答复|应答|睁开|睁眼|作答|答应|再应)",
        q,
    ):
        blocked.update(["SEQ_045", "USE_029", "USE_024", "USE_021"])
    if re.search("(?:没有|没|没能|未能|未|没来得及|来不及)(?:再)?(?:接住|握住|抓住|攥住)", q):
        blocked.update(["SEQ_044", "USE_017"])
    if (
        re.search("没能|没有|未能|来不及|落空|未接住|没接住|没抓住|没握住", q)
        and re.search("手|腕|指尖", q)
        and "USE_017" not in seen
    ):
        blocked.update(["SEQ_022", "MIX_027@接在第二落点"])
    return blocked


def windows(text, hits=(), size=110):
    """在相近的断点中优先保全一问一答和连续动作。远距离呼应仍由整场处理。"""
    protected = set()
    for hit in hits:
        if hit.end - hit.start <= size and hit.key not in {"SEQ_044", "SEQ_046"}:
            protected.update(range(hit.start + 1, hit.end))
    boundaries = {
        m.end(): 0 if "\n" in m[0] else 1 for m in re.finditer(r'[。！？；]["”」]?\s*|\n+', text)
    }
    start = 0
    while start < len(text):
        left = len(text) - start
        if left <= size + 32:
            yield start, len(text)
            return
        low = start + size // 3
        high = min(len(text) - 28, start + size + 36)
        candidates = [i for i in range(low, high + 1) if i in boundaries]
        if candidates:
            end = min(
                candidates,
                key=lambda i: (i in protected, abs(i - start - size) + boundaries[i] * 18, i),
            )
        else:
            end = start + size
        yield start, end
        start = end
