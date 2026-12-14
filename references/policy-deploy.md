# 策略批量部署：清单、命名与命令

配套 `scripts/parse_intake_text.py` + `scripts/gen_deploy_commands.py` 的行为约定。

命令的官方大纲（含 `-sameas` / `-renameto` / `-rename` 三种形态）已收进 `data/commands.json`，可用 `nbu_lookup.py cmd bppolicynew` 直接查（来源 P.344）；本文档补的是**命令库里没有的那部分**：执行位置、(2)(3)(4) 之间的依赖顺序、段间一致性、真实踩坑与未实测项。

可信度标注：**Verified** = Veritas 官方命令参考指南明确有此形式；**Likely** = 按官方语义推断，本环境未实测；**未实测** = 语法出自文档但本环境版本没跑过。

## 一、清单：7 列，顺序不可改

`gen_deploy_commands.py` 依赖列序（也兼容英文表头）。样例见 `assets/intake-template.csv`。

| # | 列名 | 必填 | 校验 |
|---|---|---|---|
| 1 | 系统编码 | 是 | 内部只用 `-`；用 `_` 会把策略名分段切错 |
| 2 | 所属系统 | 否 | 仅人读 |
| 3 | 资产编号 | 是 | **同时是主机名、NBU 客户端名、新策略名字段来源** |
| 4 | IP地址 | 是 | 严格 IPv4，逐条校验 |
| 5 | 新策略名称 | 是 | 缺省由 `--kind` 生成，见第二节 |
| 6 | 模板策略名 | 是 | 被复制的源策略，须在 NBU 中真实存在 |
| 7 | 旧客户端名 | 是 | `bpplclients <模板> -L` 可查 |

提取规则：

- **一行 = 一台客户端 = 一条策略**。多台机器多行，不合并。
- 缺字段留空，脚本报缺交人工补——**不猜、不套默认值**。
- 同资产多 IP、同 IP 多资产 → 冲突即停，不自行取舍。
- 「临时备份任务」「备份恢复与演练」类需求不生成常规策略，单独标出交人工。
- 排除目录、特殊备份窗口、前置脚本一律标「需人工确认」，**不自动写进命令**。

## 二、策略命名

```
A_ <系统编码> _ <资产编号> _ <IP> _ <网络域>_<类型>_<周期>
A_ SYS-A01      ASSET-A01    192.0.2.11  lan_file_full
```

按 `_` 切分固定位：`[0]` 前缀 `[1]` 系统 `[2]` 资产 `[3]` IP `[4:]` 类型。系统与资产内部只用 `-`，切分才安全。

**模板策略结构不同，不可套用同一套解析**——会把类型后缀截断（`aps_file_full` → 丢掉 `aps_`）：

```
<系统编码> _ <IP> _ <资产编号> _ <类型>
TPL-SYS       198.51.100.65  TPL-ASSET   aps_file_full
```

判定方式：第 2 段是否为合法 IPv4。

命名校验：允许字母、数字、`+ - _ .`；不得以 `-` 开头、不含空格；名字内嵌的资产/IP/系统须与同行字段一致（防复制粘贴串行）；超 128 字符提醒。

## 三、后缀是命名约定，不决定 policy type

`bppolicynew -sameas` 复制出的策略，policy type 完全继承模板，且**建完之后不能修改**。

| 目标后缀 | 模板是 | 结果 |
|---|---|---|
| `lan_file_full` | 文件型 `aps_file_full` | 可创建，实际做文件级备份，符合预期 |
| `lan_db-postgresql_full` | 文件型 `aps_file_full` | **能建但跑不了库级备份**，只是普通文件备份 |

后缀与模板类型不一致时脚本只给汇总警告、不阻断，是否继续由人判断。真要数据库代理备份，必须换同类型模板。

## 四、五段命令（语法与执行位置）

顺序不可调换：**hosts → 复制策略 → 改名 → 备份测试 → 核对**。

### (1) hosts 写入

```bash
cp -p /etc/hosts /etc/hosts.bak.$(date +%Y%m%d_%H%M%S)
cat >> /etc/hosts <<'EOF'
192.0.2.11   ASSET-A01
EOF
```

- 位置：master server，以及需要解析客户端名的每台 media server 各一次。
- 必须用 `>>`；写成 `>` 会覆盖整个 `/etc/hosts`。
- 必须用 `$(...)`；写成 `(...)` 时 bash 报 `syntax error near unexpected token '('`，而 **zsh 不报错但生成文件名带空格**、每次覆盖同一份，看起来成功实则错。
- 无去重，重复执行会写重。要幂等先加哨兵：`grep -qE "[[:space:]]HOSTNAME([[:space:]]|$)" /etc/hosts && exit 0`。

### (2) 复制策略 — Verified

```bash
bppolicynew <新策略名> -sameas <模板策略名>
```

- 位置：master server，root。clients / files / schedules / attributes 一并复制。
- **active 状态随模板继承**（Likely）：模板若激活，副本当晚就撞备份窗口。需要先挂起加 `bpplinfo <策略> -modify -inactive`（**未实测**，版本不识别就删掉该行，不影响其他命令）。
- `-reason "工单号 说明"` 可写入审计记录。

### (3) 改名客户端 — Verified

```bash
bpplclients <新策略名> -rename <旧客户端名> <新客户端名>
```

- 必须在 (2) 之后，策略不存在时无法改名。
- **只在策略内仅有一个客户端时等价于「替换」**；模板含多客户端时只改指定的那个，其余残留并被一起备份——执行前 `bpplclients <模板> -L` 确认数量。
- hosts 只解决名字解析，客户端未安装/未授权仍会失败。

### (4) 发起备份测试 — Verified

```bash
bpbackup -i -p <策略名> [-s <schedule>] [-h <host>] [-w hh:mm:ss]
```

- 位置：master server，root。`-i` = 立即手动备份。
- 不带 `-h` 时备份策略内**所有**客户端。模板含多 schedule（FULL + INCR）时触发哪个不确定，应显式 `-s`，名字从 `bpplsched <模板> -L` 取。
- **提交即返回，不返回完成状态**。要前台等用 `-w`。这是真实备份，会写存储占空间，不是演练。

### (5) 核对

```bash
bpplinfo -L | grep -E 'A_(SYS-A01|SYS-B01)_'
bpdbjobs -most_columns | head -20
bperror -backstat -hoursago 1     # 参数名各版本有差异（未实测），报错就改用 bpdbjobs
```

单条策略详情：`bpplinfo <策略> -L`、`bpplclients <策略> -L`、`bpplinclude <策略> -L`。

## 五、回滚

```bash
bppldelete <策略名>                     # 删策略，不删已有备份镜像
cp -p /etc/hosts.bak.<时间戳> /etc/hosts
```

`bppldelete` 部分版本要求 `-M <master>` 或交互确认，**未实测**，执行前 `man bppldelete` 核对。

## 六、真实踩过的坑

| 现象 | 根因 | 处理 |
|---|---|---|
| `OLD\xef: unbound variable` | 变量紧跟中文全角逗号，bash 在 UTF-8 下把后续字节并入变量名 | 变量后接中文一律 `${VAR}` |
| 备份「都成功」但备的是旧机器 | `bpplclients -rename` 失败未检查，(4) 仍按策略名发起，策略里还是旧客户端 | 逐条确认 (3) 返回码，或先 `-L` 核对 |
| 策略建出来跑不了备份 | 用了类型不匹配的模板；`-pt` 建后不可改 | 换同类型模板，删掉重建 |
| 同一天多次备份 hosts 只剩一份 | `+当天日期` 里的 `+` 不展开 `date`，且只到日期粒度 | 用 `$(date +%Y%m%d_%H%M%S)`，精确到秒 |

**段间一致性（最容易出的错）**：五段共用同一批策略名，生成器对 `new_pol == ren_pol == bak_pol` 做逐一字符串比对。改清单后整份重新生成，不要手改其中一段。

| 错位处 | 后果 |
|---|---|
| (2) 与 (3) 名不一致 | 改名失败，策略仍指向旧客户端 |
| (3) 失败但 (4) 照发 | 备份**旧客户端**，跑出「成功」却测错对象 |
| (1) 主机名与 (3) 新客户端名不一致 | 客户端解析不到，作业失败 |

## 七、边界：一台机器多个备份对象

工单里一台 Windows 机器常同时写 `os目录路径：ALL_LOCAL_DRIVES`、`文件目录路径：D:\`、`数据库类型：Oracle 11g`——这是**三类备份对象**。但本模型是「一行 = 一台客户端 = 一条策略」，`-sameas` 只继承一个模板的 policy type。因此：

- 产出策略的类型后缀按主导对象给一个，**不代表覆盖了全部备份对象**。
- 交付时必须附「未覆盖备份对象」缺口表，列出还需另建数据库代理/OS 全盘策略的机器，并索要对应类型的模板策略名。
- 绝不因为明细里有 Oracle 路径就自动加 `bpplinclude` 或改 policy type。

同类风险：模板与新客户端跨网段（`aps`/`192.0.2.*` 模板用于 `203.0.113.*` 客户端）时，存储单元与网络域可能不适用；模板 client OS 类型与混合客户端是否兼容也需实测。

## 八、工单正文解析

`parse_intake_text.py` 的处理：`详情信息\s*[：:]` 切块，一块 = 一台客户端，首个块之前是全局头；块内 `([^\s：:；\n]+)\s*[：:]\s*([^；]*)` 抽字段，兼容 `系统编码：：SYS-C01` 双冒号；`D:\`、`ALL_LOCAL_DRIVES`、`/` 原样进明细 CSV，`无` 视作空值；类型后缀默认「无 DB → `lan_file_full`，有 DB → `lan_db-<db>_full`」，可用 `--kind` / `--kind-file` / `--kind-db` 覆盖；模板与旧客户端由 `--template/--old-client` 传入，不传则两列留空交下游报缺。

**明细 CSV 只给人看，不是命令输入**：OS 全盘、文件目录、数据库路径、保存期限、备份窗口都只做记录，不自动写进命令。

## 九、未实测清单

`bpplinfo -modify -inactive`、`bppldelete` 的参数形态、`bperror -backstat -hoursago` 的参数名——执行前用 `man <命令>` 在目标版本核对。`bpbackup -i -p` 从 7.x 起形态稳定，风险较低，仍以 `man bpbackup` 为准。

生成器与全部测试只在本机 stub 命令 + 临时 hosts 上执行，**从未触碰任何真实 NBU 服务器**。
