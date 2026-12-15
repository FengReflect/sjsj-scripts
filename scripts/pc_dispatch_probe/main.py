# @name 拍卖会
# @version 1.3.0
# @author 风兮
# @api 1
# @desc 验证分发
# @entry run
# 发布包由 神将世界助手 · 脚本市场生成（风兮）

from auction_handler import CHANNEL_NAMES, STATUS_NAMES, fmt_time, bid_state


def _member_names(ctx):
    """军营成员 playerId -> 名字（军营场用来显示谁挂的/谁出的价）。失败返回空表。"""
    try:
        r = ctx.godcamp_members(timeout=6)
        if r.get("ok"):
            return {m["playerId"]: m["name"] for m in r.get("members") or []}
    except Exception:
        pass
    return {}


def _who(g, names, is_camp):
    pid = int(g.get("pricePlayerId") or 0)
    if not pid:
        return "-"
    if is_camp:
        return names.get(pid, "ID:%d" % pid)
    return "ID:%d" % pid  # 世界场拿不到玩家名字，只显示 ID


def _show(ctx, items, names, is_camp, title):
    """把商品列表打到日志，序号 = 当前展示列表里的位置（1 起）。"""
    ctx.log("【%s】共 %d 件" % (title, len(items)))
    lines = ["%-4s %-14s %-8s %-10s %-8s %-8s %-8s %-10s %s"
             % ("序号", "商品", "状态", "出价人", "起拍价", "当前价", "一口价", "结束时间", "拍卖ID")]
    for i, g in enumerate(items, 1):
        lines.append("%-4d %-14s %-8s %-10s %-8s %-8s %-8s %-10s %s" % (
            i, str(g.get("name"))[:14], bid_state(g), _who(g, names, is_camp),
            g.get("initPrice") or "-", g.get("price") or 0,
            g.get("oncePrice") or "-",
            fmt_time(g.get("endTime")), g.get("id")))
    ctx.log("\n".join(lines))


def _pick_and_bid(ctx, items, names, is_camp):
    """从当前展示列表选商品出价。位置只作用于展示列表，出价按商品 id 提交，不会错位。"""
    opts = []
    for i, g in enumerate(items, 1):
        opts.append("%d. %s｜%s｜起拍 %s｜竞拍 %s｜一口 %s｜%s" % (
            i, g.get("name"), bid_state(g), g.get("initPrice") or "-",
            g.get("price") or 0,
            g.get("oncePrice") or "无", _who(g, names, is_camp)))
    idx = ctx.select("选择要出价的商品（序号同上）", opts, default=0)
    if idx < 0 or idx >= len(items):
        return False
    g = items[idx]
    if bid_state(g) != "可竞价":
        if not ctx.confirm("提示", "该商品当前状态：%s\n确定仍要尝试出价？" % bid_state(g)):
            return True
    ways = ["一口价 %s（直接买走）" % (g.get("oncePrice") or "无"),
            "竞拍价（手动输入，需高于当前价 %s）" % (g.get("price") or 0)]
    w = ctx.select("出价方式", ways, default=0)
    if w < 0:
        return False
    if w == 0:
        bp = int(g.get("oncePrice") or 0)
        if bp <= 0:
            ctx.alert("拍卖会", "该商品没有一口价")
            return True
        price, one = bp, True
    else:
        s = ctx.input("输入竞拍价", hint="需高于当前价 %s" % (g.get("price") or 0),
                      default=str(int(g.get("price") or 0)), password=False)
        if s is None:
            return False
        try:
            price, one = int(s.strip()), False
        except ValueError:
            ctx.alert("拍卖会", "价格必须是整数")
            return True
        if price <= 0:
            ctx.alert("拍卖会", "价格必须大于 0")
            return True
    if not ctx.confirm("确认出价", "商品：%s\n拍卖ID：%s\n方式：%s\n价格：%d 银两"
                       % (g.get("name"), g.get("id"), "一口价" if one else "竞拍价", price)):
        return False
    r = ctx.auction_bid(g.get("id"), price, one_price=one)
    ctx.log("出价结果：%s（%s 价 %d，拍卖ID %s）"
            % (r.get("msg"), "一口" if one else "竞拍", price, g.get("id")))
    ctx.toast(r.get("msg") or "已提交")
    return True


def _do_share(ctx):
    """领取每日分红银两分支。"""
    ctx.log("=== 每日分红银两 ===")
    ctx.log("（每晚10点后可领，参与过军营活动才有分红）")
    r = ctx.auction_share_list()
    if not r.get("ok"):
        ctx.alert("分红银两", r.get("msg") or "查询失败")
        return
    items = r.get("items") or []
    if not items:
        ctx.alert("分红银两", "当前没有分红记录\n（可能拍卖会尚未开启，或今日无需参与）")
        return
    ctx.log("共 %d 条分红，其中 %d 条可领取" % (len(items), r.get("canClaimCount", 0)))
    for s in items:
        tag = "✓可领" if not s.get("hasShared") else "已领"
        ctx.log("  ID=%s  adventureId=%s  预计%d~%d银两  分享时间=%s  %s"
                % (s["id"], s["adventureId"], s["minMoney"], s["maxMoney"],
                   fmt_time(s.get("shareTime")), tag))
    if r.get("canClaimCount", 0) == 0:
        ctx.alert("分红银两", "没有可领取的分红了\n（要么还没到时间，要么今日没有参与资格）")
        return
    mode = ctx.select("分红领取", ["一键领取全部（推荐）", "逐条查看领取"], default=0)
    if mode < 0:
        return
    if mode == 0:
        ctx.log("正在一键领取全部可领的分红...")
        cr = ctx.auction_claim_all_shares()
        ctx.log("结果：%s" % cr.get("msg"))
        ctx.alert("分红银两", cr.get("msg") or "")
        return
    # 逐条
    for s in items:
        ctx.check_stop()
        if s.get("hasShared"):
            continue
        if not ctx.confirm("领取分红",
                           "ID=%s adventureId=%s\n预计 %d~%d 银两\n分享时间=%s\n\n「确定」领取，「取消」跳过"
                           % (s["id"], s["adventureId"], s["minMoney"], s["maxMoney"],
                              fmt_time(s.get("shareTime")))):
            continue
        cr = ctx.auction_claim_share(s["id"])
        ctx.log("领取 ID=%s: %s" % (s["id"], cr.get("msg")))
        ctx.toast(cr.get("msg") or "")


def run(ctx):
    ctx.require_online()

    # 主菜单：选择功能
    choice = ctx.select("拍卖会脚本",
                        ["拍卖会浏览/出价",
                         "领取每日分红银两（推荐每晚10点后用）"],
                        default=0)
    if choice < 0:
        return
    if choice == 1:
        _do_share(ctx)
        return

    ctx.toast("拍卖会脚本已启动")
    ctx.log("=== 拍卖会 ===")

    st = ctx.auction_status()
    if not st.get("ok"):
        ctx.alert("拍卖会", st.get("msg") or "状态获取失败")
        return
    ctx.log(st.get("msg"))
    if not st.get("is_auction"):
        ctx.alert("拍卖会", "拍卖会尚未开启\n" + (st.get("msg") or ""))
        return

    ch_idx = ctx.select("选择拍卖场次", ["军营拍卖", "世界拍卖"], default=0)
    if ch_idx < 0:
        return
    channel = ch_idx + 1
    is_camp = channel == 1
    names = _member_names(ctx) if is_camp else {}
    if is_camp:
        ctx.log("军营成员名录 %d 人（用于显示出价人）" % len(names))

    while True:
        ctx.check_stop()
        r = ctx.auction_list(channel=channel)
        if not r.get("ok"):
            ctx.alert("拍卖会", r.get("msg") or "列表获取失败")
            return
        all_items = r.get("items") or []
        for g in all_items:
            g.setdefault("name", "商品#%s" % g.get("goodsId"))
        if not all_items:
            ctx.alert("拍卖会", "%s 当前没有商品" % CHANNEL_NAMES.get(channel, channel))
            return

        mode = ctx.select("查看方式（共 %d 件）" % len(all_items),
                          ["查看全部商品", "搜索商品名匹配"], default=0)
        if mode < 0:
            return
        if mode == 1:
            kw = ctx.input("搜索商品名", hint="输入名称关键字，如：神军石", default="")
            if kw is None:
                return
            kw = kw.strip().lower()
            items = [g for g in all_items if kw in str(g.get("name")).lower()] if kw else all_items
            if not items:
                ctx.alert("搜索结果", "没有名称包含「%s」的商品" % kw)
                continue
            title = "%s·搜索「%s」" % (r.get("channelName"), kw)
        else:
            items = all_items
            title = r.get("channelName")

        # 展示：序号就是当前列表里的位置，出价按 id 提交，搜索过滤后也不会错位
        _show(ctx, items, names, is_camp, title)
        if not ctx.confirm("拍卖会", "共 %d 件商品（详见日志）。\n「确定」选择商品出价，「取消」刷新/重新搜索。" % len(items)):
            continue
        if not _pick_and_bid(ctx, items, names, is_camp):
            if not ctx.confirm("拍卖会", "继续浏览/出价？"):
                return
