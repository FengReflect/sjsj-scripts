# @name 下架测试探针
# @version 0.0.1
# @author 风兮
# @api 1
# @desc 仅用于验证下架链路，测完立即删除。
# @entry run


def run(ctx):
    ctx.log("takedown probe")
