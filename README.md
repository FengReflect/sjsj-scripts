# 神将世界助手 · 脚本市场索引仓库

所有开发者都可以往这里发布脚本；客户端公告版仅从本仓库的 `index.json` 读取列表。

> 当前阶段：**仅调试版可用**。发布版（Release）里市场入口与接口整体禁用，由 `release_policy.is_release()` 统一拦截。

## 目录结构

```
index.json                     唯一索引，客户端只认这个文件
scripts/<脚本ID>/main.py       脚本正文（UTF-8，必须含元信息头）
tools/validate_index.py        本地/CI 校验脚本
```

## 发布方式（两种任选）

### 方式一：PR（推荐，可自动校验）

1. fork 本仓库；
2. 在 `scripts/<你的脚本ID>/main.py` 放脚本，脚本头必须写全 `@name / @version / @author / @api / @desc / @entry`；
3. 在 `index.json` 的 `scripts` 数组里加一条，`sha256` 用 `tools/validate_index.py --fix` 自动回填；
4. 提 PR。CI 会校验格式、哈希、危险调用，通过后由维护者合并。

### 方式二：Issue（门槛最低）

在 Issues 里选择「提交脚本」模板，贴脚本正文或仓库链接。维护者审完后代为合入，合并后你会在 Issue 里收到回复。

## index.json 字段

| 字段 | 必填 | 说明 |
|---|---|---|
| `id` | 是 | 脚本唯一标识，小写字母/数字/下划线，与目录名一致 |
| `name` | 是 | 展示名 |
| `author` | 是 | 作者署名 |
| `version` | 是 | 语义化版本，如 `1.0.3`，更新脚本必须递增 |
| `desc` | 是 | 一句话说明，客户端列表直接展示 |
| `tags` | 是 | 字符串数组，客户端搜索依赖它 |
| `file` | 是 | 相对路径，必须 `scripts/<id>/main.py` |
| `sha256` | 是 | 脚本正文的 sha256 小写十六进制 |
| `featured` | 否 | `true` 时进入客户端「推荐」分类（老索引没有此字段时按标签「推荐/精选/官方」兜底） |
| `downloads` | 否 | 累计下载次数，客户端「热门」按它倒序排；维护者合入时手动加一即可 |

## 客户端联调（仅调试版）

调试版可以用 data 目录下的 `market_source.txt` 覆盖索引源（一行一个地址，`#` 注释），
方便自建镜像或本地 `python -m http.server` 联调，不改代码也不发版；删掉该文件即恢复默认源。

```powershell
# 本机起个源，模拟器用 adb reverse 打通
cd scripts-market
python -m http.server 8765 --bind 127.0.0.1
adb reverse tcp:8765 tcp:8765
adb shell "run-as com.sjsj.bot sh -c 'echo http://127.0.0.1:8765/index.json > files/market_source.txt'"
```

## 审核红线

以下内容一律拒绝合入：

- 使用 `subprocess`、`socket`、`ctypes`、`os.system`、`os.popen`、`shutil.rmtree` 或直接读写任意文件路径；
- 绕过 `ctx` 直接构造并发送协议包（请用宿主提供的接口）；
- 未经用户确认就消耗点券、元宝、行酒令等付费/稀缺资源的循环操作；
- 收集、外传账号密码或角色数据；
- 混淆代码、动态 `exec`/`eval` 生成的字符串。

## 校验

```bash
python tools/validate_index.py          # 只检查
python tools/validate_index.py --fix    # 自动回填 sha256
```

CI（`.github/workflows/validate.yml`）在 PR 时自动执行同一脚本，失败即拦截。
