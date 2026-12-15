# @name 背包
# @version 2.2.1
# @author 神猪大王
# @api 1
# @desc 弹窗版背包：物品按道具/材料/装备/五行八卦/法宝分类，关键词筛选；物品确认后使用，武魂选择槽位上阵；背包扩展查看剩余天数并按能量续费（7/14 天，仅剩余 6 天以下可续费，与游戏内规则一致）
# @entry run
# 发布包由 神将世界助手 · 脚本市场生成（风兮）

#
# 流程：
#   1. 主菜单选「物品」或「武魂」或「背包扩展」
#   2. 物品先选分类（全部/道具/材料/装备/五行八卦/法宝，带件数）
#   3. 弹出文本框，输入名称/ID关键词（留空看全部）
#   4. 弹出选择框，列出所有匹配项，点选目标
#   5. 物品：确认后使用；武魂：选择框选槽位(1~4，显示占用)，确认后上阵
#   6. 背包扩展：显示剩余天数与能量，可按 7 天(7000)/14 天(14000) 能量续费；剩余 ≥7 天不可续费

import struct
import threading
import time

SOUL_TYPE = 4
TYPE_NAMES = {0: "道具", 1: "材料", 2: "装备", 3: "五行八卦", 4: "器魂球", 5: "法宝"}

# ---------------- 背包扩展（1061/1062 查询，1065/1066 续费） ----------------
PT_EXT_QUERY = 1061
PT_EXT_INFO = 1062
PT_EXT_RENEW = 1065
PT_EXT_RENEW_RET = 1066
EXT_PLAIN_TYPE = 1        # 1062/1066 的 type：1=普通背包扩展，其它(实测 5)=时装背包扩展
ENERGY_PER_DAY = 1000     # 客户端 NEED_ENERGY=1000，即 1 天 1000 能量
RENEW_PLANS = [(7, 7 * ENERGY_PER_DAY), (14, 14 * ENERGY_PER_DAY)]
ADD_TIME_LIMIT = 7        # 对齐客户端 ExtendBackPackItem.ADD_TIME_LIMIT：剩余 6 天以下才允许续费


def _name(it):
    return it.get("name") or "%s#%s" % (TYPE_NAMES.get(it.get("type"), "物品"), it.get("itemId"))


def _label_item(it):
    n = it.get("num") or 0
    qty = " ×%d" % n if n > 1 else ""
    return "%s%s [%s]" % (_name(it), qty, TYPE_NAMES.get(it.get("type"), "?"))


def _label_soul(it):
    lv = it.get("lv")
    q = it.get("quality")
    return "%s Lv%s 评分%s" % (_name(it), "-" if lv is None else lv, "-" if q is None else q)


def _split(items):
    souls = [it for it in items if it.get("type") == SOUL_TYPE and it.get("itemId")]
    goods = [it for it in items if it.get("type") != SOUL_TYPE and it.get("itemId")]
    return souls, goods


def _match(it, kw):
    if not kw:
        return True
    k = kw.lower()
    return k in str(_name(it)).lower() or k in str(it.get("itemId"))


def _ask_keyword(ctx, title):
    kw = ctx.input(title, "输入名称/ID关键词，留空显示全部", "")
    return "" if kw is None else kw.strip()


def _pick(ctx, title, cand, label_fn):
    """选择框展示匹配列表并让用户点选，返回选中的记录或 None。"""
    if not cand:
        ctx.alert(title, "没有匹配的记录")
        return None
    shown = cand[:40]
    opts = [label_fn(it) for it in shown] + ["取消"]
    idx = ctx.select("%s（共 %d 件）" % (title, len(cand)), opts)
    if idx < 0 or idx >= len(shown):
        return None
    return shown[idx]


def _use_item(ctx, items):
    goods = [it for it in _split(items)[1] if it.get("num")]
    if not goods:
        ctx.alert("物品", "背包里没有可使用的物品")
        return
    # 按 type 分组，先选分类再筛选
    groups = {}
    for g in goods:
        t = g.get("type")
        if t in groups:
            groups[t].append(g)
        else:
            groups[t] = [g]
    known = [t for t in (0, 1, 2, 3, 5) if t in groups]
    other = [t for t in groups if t not in (0, 1, 2, 3, 4, 5)]
    order = known + other
    opts = ["全部物品（%d 件）" % len(goods)]
    for t in order:
        opts.append("%s（%d 件）" % (TYPE_NAMES.get(t, "类型%s" % t), len(groups[t])))
    opts.append("返回")
    c = ctx.select("物品分类", opts)
    if c < 0 or c > len(order):
        return
    if c == 0:
        cat, tname = goods, "物品"
    else:
        t = order[c - 1]
        cat = groups[t]
        tname = TYPE_NAMES.get(t, "物品")
    kw = _ask_keyword(ctx, "筛选" + tname)
    it = _pick(ctx, "选择要使用的" + tname, [g for g in cat if _match(g, kw)], _label_item)
    if not it:
        return
    if not ctx.confirm("使用" + tname, "确定使用「%s」？" % _label_item(it)):
        return
    r = ctx.bag_use(it.get("index"))
    ctx.alert("使用" + tname, ("✅ " if r.get("ok") else "❌ ") + str(r.get("msg")))


def _equip_soul(ctx, items):
    souls = _split(items)[0]
    if not souls:
        ctx.alert("武魂", "背包里没有器魂球")
        return
    kw = _ask_keyword(ctx, "筛选武魂")
    it = _pick(ctx, "选择要上阵的武魂", [s for s in souls if _match(s, kw)], _label_soul)
    if not it:
        return
    used = {}
    try:
        for s in (ctx.soul_list() or []):
            used[s.get("slotId")] = True
    except Exception:
        pass
    opts = ["槽位 %d%s" % (slot, "（已有武魂，将替换）" if used.get(slot) else "（空位）")
            for slot in (1, 2, 3, 4)]
    opts.append("取消")
    si = ctx.select("把「%s」上阵到哪个槽位？" % _name(it), opts)
    if si < 0 or si >= 4:
        return
    slot = si + 1
    if not ctx.confirm("武魂上阵", "把「%s」装到出战槽位 %d？" % (_name(it), slot)):
        return
    r = ctx.soul_equip(slot, it.get("index"))
    ctx.alert("武魂上阵", ("✅ " if r.get("ok") else "❌ ") + str(r.get("msg")))


def _parse_ext_pack(b):
    """解析 1062：ushort status, uint time(到期时间戳), int count, count*(ushort idx, ushort lv), ushort type"""
    if len(b) < 10:
        return None
    off = 0
    status = struct.unpack_from("<H", b, off)[0]
    off += 2
    end_time = struct.unpack_from("<I", b, off)[0]
    off += 4
    cnt = struct.unpack_from("<i", b, off)[0]
    off += 4
    if cnt < 0 or cnt > 200:
        return None
    levels = {}
    for _ in range(cnt):
        if off + 4 > len(b):
            return None
        idx, lv = struct.unpack_from("<HH", b, off)
        off += 4
        levels[idx] = lv
    if off + 2 > len(b):
        return None
    typ = struct.unpack_from("<H", b, off)[0]
    return {"status": status, "time": end_time, "count": cnt, "levels": levels, "type": typ}


def _rest_day(end_time, now=None):
    """客户端 restDay 算法：time==0 未充能 → -2；已过期 → -1；否则剩余天数。"""
    now = int(time.time()) if now is None else now
    if end_time <= 0:
        return -2
    if end_time < now:
        return -1
    return int((end_time - now) / 86400) + 1


def _fmt_time(ts):
    if ts <= 0:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))


def _query_ext(gs, timeout=4.0):
    """发 1061 收集 1062（普通+时装各一包），返回 {type: info}。"""
    packs = []
    evt = threading.Event()

    def cb(body):
        packs.append(body)
        if len(packs) >= 2:
            evt.set()

    old = gs.handlers.get(PT_EXT_INFO)
    gs.register(PT_EXT_INFO, cb)
    try:
        gs.send(PT_EXT_QUERY, b"")
        evt.wait(timeout)
    finally:
        if old is not None:
            gs.register(PT_EXT_INFO, old)
        else:
            gs.handlers.pop(PT_EXT_INFO, None)
    out = {}
    for b in packs:
        info = _parse_ext_pack(b)
        if info is not None:
            out[info["type"]] = info
    return out


def _renew_ext(gs, days, bag_type=EXT_PLAIN_TYPE, timeout=8.0):
    """发 1065(int days, int type) 续费，等 1066。返回 (新增天数, ret, type) 或 None。"""
    box = {}
    evt = threading.Event()

    def cb(body):
        box["b"] = body
        evt.set()

    old = gs.handlers.get(PT_EXT_RENEW_RET)
    gs.register(PT_EXT_RENEW_RET, cb)
    try:
        gs.send(PT_EXT_RENEW, struct.pack("<ii", int(days), int(bag_type)))
        if not evt.wait(timeout):
            return None
    finally:
        if old is not None:
            gs.register(PT_EXT_RENEW_RET, old)
        else:
            gs.handlers.pop(PT_EXT_RENEW_RET, None)
    b = box.get("b") or b""
    if len(b) < 8:
        return None
    add_days = struct.unpack_from("<I", b, 0)[0]
    ret = struct.unpack_from("<H", b, 4)[0]
    typ = struct.unpack_from("<H", b, 6)[0]
    return (add_days, ret, typ)


def _ext_state_text(info):
    """把一条扩展背包信息转成展示文案。"""
    if info is None:
        return "查询无回包"
    rd = _rest_day(info["time"])
    if rd == -2:
        head = "未开通扩展"
    elif rd == -1:
        head = "已过期（%s）" % _fmt_time(info["time"])
    else:
        head = "剩余 %d 天（到期 %s）" % (rd, _fmt_time(info["time"]))
    lv = info.get("levels") or {}
    ups = ["%d号位%d级" % (k, v) for k, v in sorted(lv.items()) if v > 0]
    lv_text = "、".join(ups) if ups else "无升级位"
    return "%s\n  扩展位：%s（共 %d 位）" % (head, lv_text, info.get("count") or 0)


def _extend_bag(ctx):
    """背包扩展：查看剩余天数 / 能量，按 7 天或 14 天续费（仅剩余 6 天以下可续费）。署名：风兮"""
    gs = getattr(ctx, "gs", None)
    if gs is None:
        ctx.alert("背包扩展", "当前未登录，无法查询。")
        return

    ctx.toast("查询背包扩展…")
    infos = _query_ext(gs)
    plain = infos.get(EXT_PLAIN_TYPE)
    fashion = None
    for t, v in infos.items():
        if t != EXT_PLAIN_TYPE:
            fashion = v
            break

    exp = int(getattr(gs, "me_exp", 0) or 0)
    max_exp = int(getattr(gs, "me_max_exp", 0) or 0)
    exp_text = ("%d / %d" % (exp, max_exp)) if max_exp > 0 else ("%d（上限未知）" % exp if exp > 0 else "未知")

    lines = ["能量：%s" % exp_text, "", "【普通背包扩展】", _ext_state_text(plain)]
    if fashion is not None and fashion.get("time", 0) > 0:
        lines += ["", "【时装背包扩展】", _ext_state_text(fashion)]
    lines += ["", "续费价格：7 天 = %d 能量，14 天 = %d 能量"
              % (RENEW_PLANS[0][1], RENEW_PLANS[1][1])]
    if exp > 0:
        can7 = "可" if exp >= RENEW_PLANS[0][1] else "不足"
        can14 = "可" if exp >= RENEW_PLANS[1][1] else "不足"
        lines.append("能否续费：7 天 %s，14 天 %s" % (can7, can14))
    opened = plain is not None and plain.get("time", 0) > 0
    rd = _rest_day(plain["time"]) if opened else -2
    block_reason = ""
    if not opened:
        block_reason = "普通背包扩展尚未开通，需先在游戏内使用「背包拓展魔卡」。"
        lines.append("提示：" + block_reason)
    elif rd >= ADD_TIME_LIMIT:
        block_reason = "剩余 %d 天，剩余 6 天以下才能续费（与游戏内规则一致，不许提前续费）。" % rd
        lines.append("提示：" + block_reason)
    else:
        rd_text = "已过期" if rd == -1 else ("未充能" if rd == -2 else "%d 天" % rd)
        lines.append("续费条件：剩余 6 天以下才能续费（当前%s，可续费）。" % rd_text)

    ctx.alert("背包扩展", "\n".join(lines))

    if block_reason:
        ctx.alert("背包扩展续费", block_reason)
        return

    opts = []
    for days, cost in RENEW_PLANS:
        opts.append("续费 %d 天（%d 能量%s）" % (days, cost, "，能量不足" if 0 < exp < cost else ""))
    opts.append("只看不改，退出")
    c = ctx.select("背包扩展续费", opts)
    if c < 0 or c >= len(RENEW_PLANS):
        return

    days, cost = RENEW_PLANS[c]
    if exp > 0 and exp < cost:
        ctx.alert("背包扩展", "能量不足：需要 %d，当前 %d。\n"
                              "能量可通过通关战魂殿和远航副本获得。" % (cost, exp))
        return
    if not ctx.confirm("背包扩展续费",
                       "续费 %d 天，消耗 %d 能量。\n当前能量：%s\n确定续费？" % (days, cost, exp_text)):
        ctx.exit("已取消续费")

    r = _renew_ext(gs, days)
    if r is None:
        ctx.alert("背包扩展续费", "未收到服务器回包（1066）。")
        return
    add_days, ret, typ = r
    if ret == 0:
        msg = "✅ 续费成功，剩余时间延长 %d 天。" % add_days
    elif ret == 2:
        msg = "❌ 能量不足，通关战魂殿和远航副本可获得能量。"
    elif ret == 1:
        msg = "❌ 续费未成功（返回 1）：服务器判定条件不满足。"
    else:
        msg = "❌ 续费失败，返回码 %d。" % ret
    ctx.log("[背包扩展] 续费 %d 天 → ret=%d type=%d\n%s" % (days, ret, typ, msg))
    ctx.alert("背包扩展续费", msg)

    # 刷新一次，展示新的剩余天数（能量扣减后 284 推送有延迟，稍等再读）
    time.sleep(2.5)
    infos2 = _query_ext(gs)
    plain2 = infos2.get(EXT_PLAIN_TYPE)
    if plain2 is not None:
        exp2 = int(getattr(gs, "me_exp", 0) or 0)
        if exp > 0 and exp2 > 0 and exp2 != exp:
            exp_text2 = "%d（本次消耗 %d）" % (exp2, exp - exp2)
        elif exp2 > 0:
            exp_text2 = "%d（扣减可能延迟，以游戏内为准）" % exp2
        else:
            exp_text2 = "未知"
        ctx.alert("背包扩展 · 最新状态",
                  "%s\n\n能量：%s" % (_ext_state_text(plain2), exp_text2))


def run(ctx):
    items = ctx.bag()
    if not items:
        ctx.alert("背包", "读取背包失败或为空（服务器无回包）")
        return
    while True:
        souls, goods = _split(items)
        c = ctx.select("背包（物品 %d 件 / 武魂 %d 个）" % (len(goods), len(souls)),
                       ["物品（查看 / 使用）", "武魂（查看 / 上阵）",
                        "背包扩展（查看剩余天数 / 能量续费）",
                        "刷新背包", "退出"])
        if c < 0 or c == 4:
            return
        if c == 3:
            try:
                items = ctx.bag() or items
                ctx.toast("背包已刷新")
            except Exception as e:
                ctx.alert("背包", "刷新失败：%s" % e)
            continue
        if c == 0:
            _use_item(ctx, items)
        elif c == 1:
            _equip_soul(ctx, items)
        else:
            _extend_bag(ctx)
            continue
        try:
            items = ctx.bag() or items
        except Exception:
            pass
