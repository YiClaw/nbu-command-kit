# 命令语法、执行位置与已知陷阱

可信度标注：**Verified** = Veritas 官方 Commands Reference 明确有此形式；**Likely** = 按官方语义推断，
未在本环境实测；**未实测** = 语法出自文档但本环境版本未跑过。

## 一、五段命令

### (1) hosts 写入

```bash
cp -p /etc/hosts /etc/hosts.bak.$(date +%Y%m%d_%H%M%S)
cat >> /etc/hosts <<'EOF'
192.0.2.11   ASSET-A01
EOF
```

- 位置：master server，以及需要解析客户端名的各 media server 各执行一次。
- 必须用 `>>`。写成 `>` 会覆盖整个 `/etc/hosts`，直接失去本机解析能力。
- 命令替换必须是 `$(...)`。写成 `(...)` 时：bash 报 `syntax error near unexpected token '('`；
  **zsh 不报错但会生成一个名字为 `hosts.bak.(date +%Y%m%d_%H%M%S)` 的文件**（含空格），
  看起来成功、实际备份名错误且每次覆盖同一个文件。
- 本形态无去重逻辑，**重复执行会写重**。需要幂等时在追加前加哨兵判断：
  `grep -qE "[[:space:]]HOSTNAME([[:space:]]|$)" /etc/hosts && exit 0`。

### (2) 复制策略

```bash
bppolicynew <新策略名> -sameas <模板策略名>
```

- Verified：官方复制命令，clients / files / schedules / attributes 全部一并复制。
- 位置：master server，root。
- **active 状态随模板继承** — Likely。模板若为激活状态，复制出的策略立即生效，可能当晚就撞上备份窗口。
  需要先挂起时追加 `bpplinfo <策略名> -modify -inactive`（该形式**未实测**，若版本不识别，删掉该行不影响其他命令）。
- 可选 `-reason "工单号 说明"` 写入审计记录。

### (3) 更新客户端

```bash
bpplclients <新策略名> -rename <旧客户端名> <新客户端名>
```

- Verified：官方 synopsis 含 `bpplclients policy -rename old_client new_client`。
- 位置：master server。
- **必须在 (2) 之后**：策略不存在时无法改名。
- **只在策略内只有一个客户端时等价于「替换」**。模板含多个客户端时 `-rename` 只改指定的那个，其余残留，
  会被一起备份。执行前用 `bpplclients <模板> -L` 确认数量。
- 新客户端名必须已在 NBU 中注册且可通信。hosts 只解决名字解析，不解决客户端软件未安装 / 未授权的问题。

### (4) 发起备份测试

```bash
bpbackup -i -p <策略名>
```

- Verified：`-i` = 立即手动备份，仅 master server 管理员可用，等价 Console 里的 Manual Backup。
- 位置：master server，root。
- 不带 `-h` 时**备份策略内所有客户端**；要指定单台用 `-h <hostname>`。
- `-s` 可选。模板含多个 schedule（FULL + INCR）时，触发哪个不确定，应显式 `-s <schedule 名>`。
  schedule 名从 `bpplsched <模板> -L` 取。
- **默认后台提交即返回，不返回完成状态**。命令成功只说明作业已提交。要前台等待用 `-w [hh:mm:ss]`。
- 这是真实备份，会写入存储单元并占用空间，不是演练。

### (5) 核对

```bash
bpplinfo -L | grep -E 'A_(SYS-A01|SYS-B01)_'
bpdbjobs -most_columns | head -20
bperror -backstat -hoursago 1
```

- `bpdbjobs` 看作业状态；`bperror -backstat` 按客户端汇总。参数名在不同版本存在差异（**未实测**），
  报参数错误时改用 `bpdbjobs` 或浏览器 Console 核对。
- 单条策略详情：`bpplinfo <策略> -L`、`bpplclients <策略> -L`、`bpplinclude <策略> -L`。

## 二、回滚

```bash
bppldelete <策略名>
```

删策略不删已有备份镜像。hosts 回滚用备份文件覆盖：`cp -p /etc/hosts.bak.<时间戳> /etc/hosts`。
`bppldelete` 需确认参数形态（部分版本要求 `-M <master>` 或交互确认），**属未实测项**，执行前用 `man bppldelete` 核对。

## 三、踩过的坑（真实发生）

| 现象 | 根因 | 处理 |
|---|---|---|
| `OLD\xef: unbound variable` | shell 变量紧跟中文全角逗号，bash 在 UTF-8 下把后续字节并入变量名 | 变量后接中文一律写 `${VAR}`，不要写 `$VAR` |
| 备份命令「都成功了」但备份的是旧机器 | `bpplclients -rename` 失败后未检查，(4) 仍按策略名发起，策略里还是旧客户端 | (3) 的每条返回码逐个确认，或先 `bpplclients <策略> -L` 核对 |
| 策略建出来跑不了备份 | 用了类型不匹配的模板；`-pt` 建后不可改 | 换同类型模板，删掉重建 |
| 同一天多次备份 hosts，只剩一份 | `+当天日期` 里的 `+` 不会展开 `date`，且只到日期粒度 | 用 `$(date +%Y%m%d_%H%M%S)`，精确到秒 |
| 模板解析出的类型少了前缀 | 模板命名是 `系统_IP_资产_类型`，与新策略 `A_系统_资产_IP_类型` 结构不同 | 区分两套解析，模板先验证第 2 段是否合法 IPv4 |

## 四、诚实交代的边界

- 以上语法依据 Veritas 官方 Commands Reference，**未在真实 NetBackup 环境实测**。
- `bpplinfo -modify -inactive`、`bppldelete` 的参数形态、`bperror -backstat -hoursago` 的参数名属未实测项，
  执行前用 `man <命令>` 核对当前版本。
- `bpbackup -i -p` 从 7.x 起形态稳定，风险较低，但版本差异仍需以 `man bpbackup` 为准。
- 生成器与所有测试均在本机执行（stub 命令 + 临时 hosts），**从未触碰任何真实 NBU 服务器**。
