## 这次提交做了什么

<!-- 一句话说明 -->

## 检查清单

- [ ] 脚本头写全了 `@name / @version / @author / @api / @desc / @entry`
- [ ] `index.json` 里加了对应条目，`file` 为 `scripts/<id>/main.py`
- [ ] 已跑过 `python tools/validate_index.py --fix` 回填 sha256
- [ ] 只通过 `ctx` 接口操作，没有 `subprocess` / `socket` / `ctypes` / `os.system`
- [ ] 更新已有脚本时递增了 `version`

## 运行前提

<!-- 需要什么等级/道具/体力，会不会消耗稀缺资源 -->
