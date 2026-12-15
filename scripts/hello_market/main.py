# @name 市场示例脚本
# @version 1.0.0
# @author 风兮
# @api 1
# @desc 脚本市场示例：只读取并打印角色名/等级，不做任何写操作。用于验证"发布 → 索引 → 下载 → 安装"整条链路是否通。
# @entry run

# 风兮：示例脚本刻意保持最小且无副作用，方便任何开发者对照格式写自己的脚本。


def run(ctx):
    """打印角色基础信息后退出，便于确认市场装下来的脚本能正常执行。"""
    ctx.require_online()
    gs = ctx.gs
    ctx.log("=== 市场示例脚本 ===")
    ctx.log("角色：%s（ID %s）" % (getattr(gs, "me_name", "?"), getattr(gs, "me_id", "?")))
    ctx.log("等级：%s" % getattr(gs, "me_level", "?"))
    ctx.log("如果你看到这三行，说明市场链路已经打通。")
