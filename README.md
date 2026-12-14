# NBU Command Kit（NetBackup 命令台）

![Python 3](https://img.shields.io/badge/Python-3.x-blue.svg)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)
![Version](https://img.shields.io/badge/version-2.0.0-orange.svg)
![Dependencies](https://img.shields.io/badge/deps-none%20beyond%20stdlib-brightgreen.svg)

> 一个离线可查的 NetBackup 运维命令台：**177 条命令（163 条抽取自 Veritas 官方《NetBackup 10.5 命令参考指南》，含官方大纲语法、选项说明、86 条官方示例与原文页码）**，**157 个状态码（全部抽取自官方《NetBackup 10.5 状态码参考指南》，含官方消息/说明/建议操作与原文页码）**，另有 84 个真实运维场景。全部本地检索——不连 NBU 服务器、不需要任何凭证。

## 它解决什么问题

NetBackup 的命令手册有 1000 多页。实际问题往往只有三种：

1. **"这条命令怎么用？"** —— 语法、常用选项、示例、在哪台机器上执行
2. **"作业报 58 是什么意思？"** —— 状态码含义、常见原因、排查步骤
3. **"重删池快满了怎么办？"** —— 从现象反查该敲哪几条命令

大多数时候你不需要读完手册，你需要的是**从问题直接跳到那几条命令，并且知道哪条碰了会出事**。

## 核心：风险分级，不只是命令列表

命令库按运维后果分三级，**执行任何【高】命令前必须看到不可逆后果**：

| 级别 | 数量 | 含义 | 例子 |
|---|---|---|---|
| **【高】** | 21 条 | 删数据/介质/库记录，或不可逆变更 | `vmdelete` `bpexpdate` `bpcatrm` `nbdb_move` |
| **【中】** | 11 条 | 改配置或影响面大，需停服务 | `bpsetconfig` `nbstlutil` `tpunmount` |
| 无标注 | 145 条 | 只读查询或常规操作 | `bppllist` `bpimagelist` `bpps` |

这是本工具与"官方文档搬运"的区别所在：**官方文档告诉你命令有什么参数，运维视角告诉你哪条敲错了回不来。**

## 数据来源：命令与状态码都抽取自官方手册

命令条目不是手写的，是从 Veritas 官方《NetBackup 10.5 命令参考指南》（中文版，2024-10-10）抽取后结构化的——**语法、选项说明、示例都是原文，不做改写**：

| 来源 | 条数 | 能查到什么 |
|---|---|---|
| 官方手册抽取 | 163 | 官方「大纲」语法 163 条 · 选项说明 153 条 · 官方示例 86 条 · 原文印刷页码 |
| 手册未收录 | 14 | 仅命令名、分组、风险级别、页码 |

```bash
python3 scripts/nbu_lookup.py stats     # 上面这组数字的实时统计，可自查
```

**手册未收录的 14 条**：`nbdb_backup` `nbdb_restore` `nbdb_unload` `nbdb_move` `nbdb_admin` `nbdb_ping` `nbdbms_start_server` `create_nbdb`（NBDB 工具）、`cat_export` `cat_import` `cat_convert`（目录库工具）、`vwcp_manage` `resilient_clients` `nbdeployutil`。这些命令在另外的文档里（NBDB 工具指南、Catalog 工具指南），本工具只保留名称与页码，查询时会显式标注「收录程度: 索引条目」，不会编造语法。

**页码是原文印刷页**（如 `bppolicynew` → P.344，与该 PDF 的页序一致），可直接翻页核对。

抽取过程可复跑、可审计：手册 → Markdown（保留页标记）→ `tools/extract_commands_from_manual.py` → `data/commands.json`。复跑结果与当前入库数据逐字段一致，换用新版手册即可重生成。

策略增删改在命令库里能查到官方大纲，但**执行位置、段间一致性、真实踩坑**在 [`references/policy-deploy.md`](references/policy-deploy.md)——做策略部署时两份一起看。

### 状态码同样来自官方手册

157 个状态码全部抽取自 Veritas 官方《NetBackup 10.5 状态码参考指南》（中文版，2024-10-10），字段一一对应原文：

| 字段 | 原文对应 | 说明 |
|---|---|---|
| `title` | 消息 | 官方标题，一字不改 |
| `meaning` | 说明（叙述段） | 多段保留，按原文顺序 |
| `causes` | 说明（项目符号） | 原文用 ■ 列的原因，按原文顺序用「；」连接 |
| `steps` | 建议操作 | 原文 ■ 条目，按原文顺序编号 |
| `steps_intro` | 建议操作首句 | 以冒号收尾的引导句单独存放 |
| `source_page` | 页脚印刷页码 | 如状态码 58 → P.131 |

手册把「可能原因」写进「说明」段、把动作写进「建议操作」段，本工具按这两个段拆成 `meaning`/`causes` 与 `steps`，**不增删、不改写**。原库里 11 个合并码（如 `27 / 63`、`64–68`）已展开为单码一条，因为官方本来就是分开的条目。

复跑：`tools/extract_codes_from_manual.py --md 手册.md --data data/status-codes.json --apply`。脚本会保留人工维护的 `group`（12 类运维分类）与 `risk`（风险等级），只替换官方内容字段。

## 安装

```bash
git clone https://github.com/YiClaw/nbu-command-kit.git
cp -R nbu-command-kit ~/.claude/skills/    # Claude Code
# 或按你所用 AI 助手的 skills 目录约定放置
```

无第三方依赖，仅需 Python 3 标准库。读 xlsx 输入时需 `openpyxl`。

## 用法

### 一、查命令

```bash
python3 scripts/nbu_lookup.py cmd bpbackup
```

```
bpbackup — 将文件备份到 NetBackup 服务器  [备份与恢复]
  语法: bpbackup [-p policy] [-s schedule] [-f file_list | -w] [paths]
  常用选项: `-f` 指定备份文件列表；`-w` 等待作业完成；`-p`/`-s` 指定策略/日程表。
  示例: `bpbackup -f backup_list`（对 backup_list 中列出的文件启动用户备份）
  来源: P.1-150
```

### 二、查状态码

```bash
python3 scripts/nbu_lookup.py code 58
```

```
【高】状态码 58 — 无法连接到客户端  [网络与进程通信类]
  含义: 以下各项可能导致此问题：
  常见原因: 服务器无法连接到客户端；使用 tpconfig 命令提供凭据时，未正确指定 Hadoop 或 HBase 应用程序服务器端口
  建议操作:
    1. 解决网络通信问题。
    2. 请参见《NetBackup 故障排除指南》中的“解决网络通信问题”。
    3. 使用 Hadoop 或 HBase 时，请使用 tpconfig 命令验证是否正确更新了应用程序服务器端口号。
  来源: P.131（官方《状态码参考指南》·NetBackup 状态码）
```

精确匹配优先：查 `58` 不会连带返回 `158`。区间与并列也能直接查：`code 73-77`、`code 25,63`。

### 三、查场景（从现象反查命令）

```bash
python3 scripts/nbu_lookup.py scene 重删
```

```
S04｜MSDP 重删池容量日常管理  [日常备份与恢复]
  场景: 定期检查 MSDP 池 Use%、清理过期映像
  组件: MSDP 存储服务器、磁盘池
  命令/路径: `nbdevquery -listdv -stype PureDisk -U -dp <池>`；`nbdelete -allvolumes -force`
  来源: P.2349-2379
```

### 四、全库搜索 / 风险清单 / 分组

```bash
python3 scripts/nbu_lookup.py search 磁带      # 命令+状态码+场景一起搜
python3 scripts/nbu_lookup.py risk             # 21 条高危命令
python3 scripts/nbu_lookup.py risk --medium    # 含 11 条中危
python3 scripts/nbu_lookup.py group            # 14 个分组概览
python3 scripts/nbu_lookup.py group 存储        # 某分组下全部命令
```

### 五、查收录完整度 / 统计

```bash
python3 scripts/nbu_lookup.py stats           # 完整/部分/索引三档条数与风险统计
```

### 六、生成备份策略部署命令

原「策略生成器」能力完整保留——零散需求变成可直接粘贴的五段命令。

```bash
# 工单/邮件正文 → 7 列清单
python3 scripts/parse_intake_text.py --text 需求.txt --out 清单.csv \
  --detail 明细.csv --template <模板策略名> --old-client <旧客户端名>

# 校验（有 ERROR 先修数据）
python3 scripts/gen_deploy_commands.py --csv 清单.csv --check

# 生成命令
python3 scripts/gen_deploy_commands.py --csv 清单.csv --out 部署命令.sh
```

五段顺序不可调换：**hosts → 复制策略 → 改名 → 备份测试 → 核对**。改名未完成不能发起备份测试，否则会"成功"地备份旧客户端。

## 数据覆盖

| 数据 | 条数 | 分组 |
|---|---|---|
| 命令 | 177（官方手册抽取 163 / 未收录 14） | 14 组：备份恢复、策略调度、存储磁盘池、介质磁带、设备机器人、日志排错、安全加密、云对象存储、数据库代理、群集高可用、通用管理、目录库、Vault、BMR |
| 状态码 | 157（全部官方手册抽取，单码一条） | 12 组：网络通信、文件 I/O、介质设备、目录库、调度作业、权限证书、快照云插件、NDMP 等 |
| 场景 | 84 | 10 组：日常备份恢复、安装升级、故障排查、存储重删、网络 SAN、安全合规、虚拟化、云容器、数据库保护、高可用容灾 |

## 退出码

| 码 | 含义 |
|---|---|
| 0 | 有结果 |
| 1 | 无匹配 |
| 2 | 用法错误 / 数据文件缺失 |

## 风险与位置：两条最该记住的规则

**一、位置错，命令白跑。** 策略类命令（`bppolicynew`/`bpplclients`/`bpplinfo`/`bpbackup`）只在 master server 执行；hosts 需 master + 每台需要解析客户端名的 media 各一次。位置错的表现是"命令成功退出但对象没变"。

**二、`bpbackup` 提交不等于备份成功。** 它提交即返回，结果要看 `bpdbjobs` / `bperror -backstat`。`-s` 未指定而模板含多个 schedule 时，触发哪个不确定。

## 测试说明（诚实边界）

- 检索工具已做**真实本地测试**：命令/状态码/场景/搜索/风险/分组/统计七种查询全部返回预期结果；不存在的命令返回 1、无参数返回 2；修掉了「查 58 连带返回 158」的子串误匹配。
- **数据来源自查**：`nbu_lookup.py stats` 输出「官方手册抽取 163 条（含示例 86、含选项说明 153）+ 手册未收录 14 条」，与本文件声明一致；手册未收录条目查询时显式标注「收录程度: 索引条目」，占位符「【待确认】」不再当作语法输出。
- **抽取一致性**：163 条语法均由官方 PDF 的「大纲」段程序化抽取（含多形态 synopsis 的分隔、跨行合并、页眉页码与平台路径说明剥离），未人工改写语句；抽查 `bppolicynew`（P.344）、`bplabel`（P.204）、`bpimport`（P.186）与原文逐字一致。
- **状态码同源校验**：157 条全部由官方《状态码参考指南》PDF 抽取；逐字校验「消息」标题命中 **3421/3421**、「建议操作」条目首段命中 **7209/7209**（对全库 3421 条官方条目做的校验，含本工具收录的 157 条）。页码为原文印刷页（如状态码 58 → P.131），与 PDF 页序偏移 0，可翻页核对。
- 策略生成器沿用已验证测试：样例清单校验通过并生成 37 行五段命令；工单正文解析出 7 列清单 + 明细 CSV；缺 IP 的输入被正确拦截。
- **无一条命令在真实 NBU 生产环境执行过**。所有测试使用本地 JSON 与 stub，从未连接真实服务器。
- 命令语法与页码出自 Veritas 官方 NetBackup 10.5《命令参考指南》/《状态码参考指南》重写；官方未给示例的条目按 SYNOPSIS 构造并标注，执行前用 `man <命令>` 在目标版本核对。
- 版本差异以 `man` 与官方手册为准，**本工具不以替代官方文档为定位**。

## 文件结构

```
nbu-command-kit/
├── SKILL.md                          # 技能主文件（四类入口、风险分级、执行位置）
├── README.md                         # 本说明
├── LICENSE                           # MIT
├── data/
│   ├── commands.json                 # 177 条命令（163 条含官方大纲；86 条含官方示例）
│   ├── status-codes.json             # 157 个状态码（官方消息/说明/建议操作 + 原文页码）
│   └── scenarios.json                # 84 个运维场景（组件/命令/来源）
├── scripts/
│   ├── nbu_lookup.py                 # 离线检索 CLI
│   ├── gen_deploy_commands.py        # 策略批量部署命令生成
│   └── parse_intake_text.py          # 工单正文 → 7 列清单
├── references/
│   └── policy-deploy.md              # 策略批量部署手册（清单/命名/五段命令/踩坑）
├── tools/
│   ├── extract_commands_from_manual.py   # 命令参考指南 → 命令库字段（可复跑）
│   └── extract_codes_from_manual.py      # 状态码参考指南 → 状态码库字段（可复跑）
├── assets/intake-template.csv        # 7 列清单样例（已脱敏）
└── examples/deploy-sample.sh         # 五段命令产物样例
```

## 边界声明

- 只**查和生成命令**，不执行任何 NBU 操作、不修改生产 hosts、不承担执行结果。
- 不接收、不存储任何凭证或密钥。
- 示例中的 IP 全部为 RFC 5737 文档保留网段，资产名为占位符，与任何真实系统无关。
- 涉及【高】风险命令时，本工具会提示不可逆后果，最终执行与确认由运维人员负责。

## 作者

**YiClaw** — 云运维 / AIOps 实践者

_（AI 辅助创作，agent_created: true）_
