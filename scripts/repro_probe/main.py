# @name 煮酒答题
# @version 1.0.0
# @author 风兮
# @api 1
# @desc 复现未知接口用
# @entry run
# 发布包由 神将世界助手 · 脚本市场生成（风兮）

import time

DEFAULT_ANSWER = 1
MAX_RUNTIME = 1800.0

STATUS_TEXT = {0: "未开始", 1: "答题中", 2: "已作答", 3: "已结束"}


def _state_line(st):
    if not st:
        return "未收到答题状态（9007）"
    return ("状态=%s 第%s题 qId=%s 已选=%s 正确答案=%s"
            % (STATUS_TEXT.get(int(st.get("answerStatus") or 0),
                               st.get("answerStatus")),
               st.get("questionIndex"), st.get("questionId"),
               st.get("selectAnswerIndex"), st.get("answerIndex")))


def _auto_answer(ctx):
    ctx.log("=== 煮酒自动答题开始（题库 %d 条）===" % ctx.bonfire_bank_size())
    st = ctx.bonfire_state()
    if st is None:
        ctx.alert("煮酒答题", "没有收到服务器的答题状态(9007)。\n请确认当前在煮酒活动界面、且已登录。")
        return
    ctx.log(_state_line(st))

    start = time.time()
    opened = False
    answered = 0
    learned = 0
    corrected = 0
    miss = 0
    reason = ""
    last_submit = {}  # qid -> 上次提交时间

    while True:
        ctx.check_stop()
        if time.time() - start > MAX_RUNTIME:
            reason = "达到最长运行时间，自动停止"
            break

        st = ctx.bonfire_state()
        if not st:
            miss += 1
            if miss >= 6:
                reason = "连续 6 次未收到状态，已停止"
                break
            ctx.sleep(1.0)
            continue
        miss = 0

        status = int(st.get("answerStatus") or 0)
        qid = int(st.get("questionId") or 0)
        qindex = int(st.get("questionIndex") or 0)
        sel = int(st.get("selectAnswerIndex") or 0)
        ans_idx = int(st.get("answerIndex") or 0)

        if status == 3:
            reason = "答题活动已结束"
            break

        if status == 0:
            if not opened:
                opened = True
                r = ctx.bonfire_open()
                ctx.log("发送开启答题（9008 flag=1）：%s" % (r,))
            ctx.sleep(1.0)
            continue

        # 已作答：9007 会带出正确答案 answerIndex → 学习/纠正题库
        if qid > 0 and ans_idx >= 1 and ans_idx <= 4:
            old = ctx.bonfire_bank_answer(qid)
            if old != ans_idx:
                if ctx.bonfire_learn(qid, ans_idx):
                    learned += 1
                    if old:
                        corrected += 1
                        ctx.log("纠正题库 qId=%d：%d → %d（当前 %d 条）"
                                % (qid, old, ans_idx,
                                   ctx.bonfire_bank_size()))
                    else:
                        ctx.log("记录题库 qId=%d → %d（当前 %d 条）"
                                % (qid, ans_idx, ctx.bonfire_bank_size()))

        if status == 2:
            # 已作答，等服务器放出下一题（要主动查询 9006 才会推进）
            ctx.sleep(0.8)
            continue

        if status == 1 and qid > 0 and sel == 0:
            now = time.time()
            if now - last_submit.get(qid, 0.0) < 3.0:
                ctx.sleep(0.5)
                continue
            target = ctx.bonfire_bank_answer(qid)
            if target:
                ctx.log("第%d题 qId=%d → 题库答案 %d" % (qindex, qid, target))
            else:
                target = DEFAULT_ANSWER
                ctx.log("第%d题 qId=%d → 题库没有，默认选 %d"
                        % (qindex, qid, target))
            r = ctx.bonfire_answer(target)
            last_submit[qid] = now
            if r and int(r.get("result") or 0) == 0:
                answered += 1
            else:
                ctx.log("提交失败：%s" % (r,))
            ctx.sleep(1.0)
            continue

        ctx.sleep(0.8)

    msg = ("自动答题结束\n\n"
           "已作答：%d 题\n"
           "新记录答案：%d 条（其中纠正 %d 条）\n"
           "当前题库：%d 条\n"
           "停止原因：%s" % (answered, learned, corrected,
                          ctx.bonfire_bank_size(),
                          reason or "用户停止"))
    ctx.log(msg)
    ctx.alert("煮酒答题", msg)


def _import_bank(ctx):
    mode = ctx.select("导入题库", ["从剪贴板导入", "手动粘贴文本导入"])
    if mode < 0:
        return
    if mode == 0:
        text = ctx.get_clipboard()
        if not text or not text.strip():
            ctx.alert("导入题库", "剪贴板里没有文本。\n请先复制题库文件内容。")
            return
    else:
        text = ctx.input_multiline("粘贴题库内容",
                                   "支持 123: 4 或 var importMap = {...} 格式",
                                   "")
        if not text:
            return
    added = ctx.bonfire_import(text)
    msg = ("导入完成\n\n新增/更正：%d 条\n当前题库：%d 条"
           % (added, ctx.bonfire_bank_size()))
    ctx.log(msg)
    ctx.alert("导入题库", msg)


def _export_bank(ctx):
    n = ctx.bonfire_bank_size()
    mode = ctx.select("导出题库（%d 条）" % n,
                      ["保存到 下载/SJSJBot/", "复制到剪贴板", "显示内容"])
    if mode < 0:
        return
    text = ctx.bonfire_export()
    if mode == 0:
        name = "bonfire_answers_%d.txt" % n
        path = ctx.save_text(name, text)
        if path:
            msg = "已保存到：\n%s\n\n共 %d 条，可把这个文件发给别人导入。" % (path, n)
        else:
            msg = "保存失败（没有存储权限）。\n可改用“复制到剪贴板”。"
        ctx.log(msg)
        ctx.alert("导出题库", msg)
    elif mode == 1:
        ok = ctx.copy_text(text)
        msg = ("已复制到剪贴板（%d 条）。\n可直接粘贴到聊天/记事本保存。" % n) \
            if ok else "复制失败"
        ctx.log(msg)
        ctx.alert("导出题库", msg)
    else:
        ctx.alert("题库内容（%d 条）" % n, text)


def run(ctx):
    ctx.require_online()
    opts = ["开始自动答题", "导入题库", "导出题库",
            "查看题库（%d 条）" % ctx.bonfire_bank_size()]
    mode = ctx.select("煮酒答题", opts)
    if mode < 0:
        return
    if mode == 0:
        _auto_answer(ctx)
    elif mode == 1:
        _import_bank(ctx)
    elif mode == 2:
        _export_bank(ctx)
    else:
        ctx.alert("题库统计",
                  "本地题库：%d 条\n（内置 138 条 + 你自己答出来的答案）\n\n"
                  "答题时遇到没有的题会默认选 %d，答完自动记录正确答案。"
                  % (ctx.bonfire_bank_size(), DEFAULT_ANSWER))
