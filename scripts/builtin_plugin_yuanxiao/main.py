# @name 天狗接月光
# @version 1.2.0
# @author 风兮
# @api 1
# @desc 测试
# @entry run
# 发布包由 神将世界助手 · 脚本市场生成（风兮）

# -*- coding: utf-8 -*-

"""元宵活动 · 天狗接月光（一键过关）  作者：风兮
适配 resVersion 2026121100（2026-12 新版客户端）

画面定位（游戏内 display tree dump）：
  stage/0/8/4  func.yuanxiao::YuanXiaoPanle
    └ YuanXiao_MainView_Mc
        ├ fla_txtTime     时间（如 80秒）
        ├ fla_txtScore    积分（如 0/40）
        ├ fla_mcPlayers   天狗 + 大小炸弹
        ├ fla_mcStartGame 开始游戏弹窗（fla_btnStart / fla_txtLeaveTime）
        └ fla_mcPassScore / fla_mcGetReward / fla_mcTool

协议（新版 net.protocol.fishGame.FishGameSend / FishGameCallback）：
  8416 C→S  查询活动数据（空包）
  8417 S→C  int curScore, int curPass, int hasPlayNum（分数在前、关卡在后）
  8418 C→S  int 0        开始游戏（缺这步会回 -5）
  8419 S→C  short        0=开始成功，-2=次数已达上限
  8420 C→S  int score    上报本关积分（<= 本关 MaxScore）
  8421 S→C  short ret
            0       闯关成功（发奖励，本次机会结束）
            -1      数据错误
            -2      次数已达上限
            -3      积分不够，未能通关
            -4      背包已满
            -5      请先开始游戏（本次未扣次数）
            -6      校验失败，未能通关（本次未扣次数）：开局时间不足
            1..99   通过本关，ret = 下一关关卡号
            >100    结算，ret-100 = 结束关卡

实测结论（2026-12-11，账号 3606770204 / 3606746198 / 15927239575 / litao920）：
  每次机会只有一关，上报满本关 MaxScore 即通关（返回 0），次数 -1。
  开局后立刻上报会被判定 -6（0/20/30 秒都一样），等够 40 秒必定成功；
  第 1 关 Time=80 秒，阈值正好是一半。
  -5/-6 不消耗次数，所以「先立刻上报、失败再补等」是安全的，且服务端若放宽可秒完成。
  实测奖励：第 1 关 守夜灯火 x6。
"""

import struct
import threading

# ---------------- 协议号 ----------------
PT_QUERY = 8416
PT_QUERY_RET = 8417
PT_START = 8418
PT_START_RET = 8419
PT_FINISH = 8420
PT_FINISH_RET = 8421

# 每日次数上限（风兮：实测 GP 与非 GP 都是 3 次，不再按 VIP 区分）
VIP_TIMES = 3
NORMAL_TIMES = 3

# 关卡配置：关卡号 -> (时长秒, 目标分, 单局上限, 奖励[(物品ID, 数量)])
PASS_CFG = {
    1: {"time": 80, "goal": 40, "max": 40, "reward": [(23251, 6)]},
    2: {"time": 30, "goal": 60, "max": 102, "reward": [(30093, 5)]},
    3: {"time": 30, "goal": 110, "max": 184, "reward": [(30093, 10)]},
    4: {"time": 30, "goal": 170, "max": 266, "reward": [(30093, 15)]},
    5: {"time": 30, "goal": 240, "max": 356, "reward": [(30093, 20)]},
    6: {"time": 30, "goal": 9999999, "max": 446, "reward": [(30093, 25)]},
}
ITEM_NAMES = {23251: "守夜灯火", 30093: "吉祥花钱"}

MIN_WAIT = 40            # 实测等待阈值下限（0/20/30 秒都回 -6，40 秒必通）
WAIT_MARGIN = 3          # 等待余量（秒）

RET_TEXT = {
    0: "闯关成功",
    -1: "数据错误",
    -2: "次数已达上限",
    -3: "积分不够，未能通关",
    -4: "背包已满",
    -5: "请先开始游戏（本次未扣次数）",
    -6: "校验失败（本次未扣次数）",
}


def _reward_text(pass_id):
    """返回某关的奖励文案，如「守夜灯火 x6」。"""
    cfg = PASS_CFG.get(pass_id)
    if not cfg or not cfg.get("reward"):
        return ""
    return "、".join("%s x%d" % (ITEM_NAMES.get(i, str(i)), n) for i, n in cfg["reward"])


class _Waiter(object):
    """注册一次性回调，等服务器回包。"""

    def __init__(self, gs, proto):
        self.gs = gs
        self.proto = proto
        self.evt = threading.Event()
        self.body = None
        self._old = None

    def _cb(self, body):
        self.body = body
        self.evt.set()

    def __enter__(self):
        self._old = self.gs.handlers.get(self.proto)
        self.gs.register(self.proto, self._cb)
        return self

    def __exit__(self, *exc):
        if self._old is not None:
            self.gs.register(self.proto, self._old)
        else:
            self.gs.handlers.pop(self.proto, None)
        return False

    def wait(self, timeout=5.0):
        return self.evt.wait(timeout)


def _fetch_data(gs):
    """发 8416 取活动数据，返回 dict 或 None。"""
    with _Waiter(gs, PT_QUERY_RET) as w:
        gs.send(PT_QUERY, b"")
        if not w.wait(6.0):
            return None
        body = w.body or b""
    if len(body) < 12:
        return None
    # 服务端顺序是 score, pass, played（客户端 onGetSeverData 时才交换）
    cur_score, cur_pass, played = struct.unpack_from("<iii", body, 0)
    return {"pass": cur_pass, "score": cur_score, "played": played}


def _start_game(gs):
    """发 8418(int 0) 开始游戏，返回 8419 的 short 结果（0=成功，-2=次数上限）。"""
    with _Waiter(gs, PT_START_RET) as w:
        gs.send(PT_START, struct.pack("<i", 0))
        if not w.wait(6.0):
            return None
        body = w.body or b""
    if len(body) < 2:
        return None
    return struct.unpack_from("<h", body, 0)[0]


def _start_desc(ret):
    if ret is None:
        return "未收到回包"
    if ret == 0:
        return "成功"
    if ret == -2:
        return "次数已达上限"
    return "失败(%d)" % ret


def _finish_pass(gs, score):
    """发 8420 上报本关积分，返回 8421 的 short 结果（超时返回 None）。"""
    with _Waiter(gs, PT_FINISH_RET) as w:
        gs.send(PT_FINISH, struct.pack("<i", int(score)))
        if not w.wait(6.0):
            return None
        body = w.body or b""
    if len(body) < 2:
        return None
    return struct.unpack_from("<h", body, 0)[0]


def _ret_desc(ret):
    """把 8421 返回值翻译成中文。"""
    if ret is None:
        return "未收到回包"
    if ret in RET_TEXT:
        return RET_TEXT[ret]
    if 0 < ret < 100:
        return "通过本关 → 第 %d 关" % ret
    if ret > 100:
        return "结算（结束于第 %d 关）" % (ret - 100)
    return "未知返回码 %d" % ret


def _sleep_wait(ctx, seconds):
    """可中断的等待（分片 sleep，期间响应停止）。"""
    left = float(seconds)
    while left > 0:
        ctx.check_stop()
        step = 1.0 if left > 1.0 else left
        ctx.sleep(step)
        left -= step


def run(ctx):
    ctx.require_online()
    gs = ctx.gs
    if gs is None:
        ctx.alert("天狗接月光", "当前未登录。")
        return

    # ---------------- 1. 查询并显示剩余次数 ----------------
    ctx.toast("天狗接月光·查询中")
    data = _fetch_data(gs)
    if data is None:
        ctx.alert("天狗接月光", "查询超时或回包异常（8417）。\n"
                              "可能活动未开启或服务器维护中。")
        return

    vip = int(getattr(gs, "me_vip", 0) or 0)
    total = VIP_TIMES if vip == 1 else NORMAL_TIMES
    played = int(data["played"])
    left = max(0, total - played)
    cur_pass = int(data["pass"] or 1)
    score_now = int(data["score"])
    ctx.log("当前第 %d 关，累计积分 %d；今日已玩 %d/%d 次，剩余 %d 次"
            % (cur_pass, score_now, played, total, left))

    if left <= 0:
        ctx.alert("天狗接月光",
                  "今日次数已用完。\n"
                  "当前第 %d 关，累计积分 %d\n"
                  "今日已玩 %d/%d 次，剩余 0 次"
                  % (cur_pass, score_now, played, total))
        return

    cfg = PASS_CFG.get(cur_pass) or {"time": 30, "goal": 0, "max": 446}
    wait = max(MIN_WAIT, int(cfg["time"]) // 2) + WAIT_MARGIN

    # ---------------- 2. 确认 ----------------
    if not ctx.confirm("天狗接月光",
                       "当前第 %d 关，今日剩余 %d 次。\n"
                       "开局后需等待 %d 秒（服务端强制校验），再上报 %d 分。\n\n开始？"
                       % (cur_pass, left, wait, cfg["max"])):
        ctx.exit("已取消")

    ctx.toast("天狗接月光·开始")

    # ---------------- 3. 开局 → 等够时长 → 上报 ----------------
    # 注意：开局后中途上报失败（-6）会让服务端作废本次开局（后续变 -5），
    # 所以必须开局后一次性等够再上报，不能先试探。
    ret = None
    for attempt in range(2):
        ctx.check_stop()
        st = _start_game(gs)
        if st is not None and st not in (0, -2):
            # 风兮：-1 基本是上一次开局没结算（服务端还挂着"进行中"的局）。
            # 先补一次上报把它收掉，再重开一次；补报失败也无副作用。
            ctx.log("开局返回 %d，尝试结算上一次没上报的局" % st)
            _finish_pass(gs, cfg["max"])
            st = _start_game(gs)
        ctx.log("第 %d 关开局 → %s" % (cur_pass, _start_desc(st)))
        if st != 0:
            msg = "开始游戏失败：%s" % _start_desc(st)
            ctx.log(msg)
            ctx.alert("天狗接月光", msg)
            return

        ctx.log("等待 %d 秒（服务端要求）后上报 %d 分 ..." % (wait, cfg["max"]))
        ctx.toast("等待 %d 秒后自动上报" % wait)
        _sleep_wait(ctx, wait)

        ret = _finish_pass(gs, cfg["max"])
        ctx.log("上报 %d 分 → %s" % (cfg["max"], _ret_desc(ret)))
        if ret not in (-5, -6):
            break
        # 会话失效/时长不足：重新开一局再来一次
        ctx.log("  ↺ 开局会话已失效，重新开局重试（不扣次数）")
        ctx.sleep(2.0)

    # ---------------- 4. 结果与奖励 ----------------
    if ret == 0:
        result = "闯关成功"
        reward = _reward_text(cur_pass) or "见游戏内结算面板"
    elif ret is None:
        result = "等待 8421 超时"
        reward = "未知"
    elif ret < 0:
        result = _ret_desc(ret)
        reward = "无"
    elif ret < 100:
        result = _ret_desc(ret)
        reward = _reward_text(cur_pass) or "见游戏内结算面板"
    else:
        result = _ret_desc(ret)
        reward = _reward_text(cur_pass) or "见游戏内结算面板"

    msg = "\n".join([
        "当前第 %d 关" % cur_pass,
        "结果：%s" % result,
        "获得道具：%s" % reward,
        "今日剩余次数约 %d 次" % max(0, left - (1 if ret is not None and (ret == 0 or ret > 0) else 0)),
    ])
    ctx.log(msg)
    ctx.alert("天狗接月光 · 完成", msg)
