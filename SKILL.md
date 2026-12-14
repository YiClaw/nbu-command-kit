---
name: nbu-command-kit
description: NetBackup 运维命令台。覆盖三类日常需求：①按意图查命令（语法、常用选项、示例、风险等级）；②按状态码查含义与排查步骤；③按运维场景反查该敲哪些命令，包括备份策略批量部署与改名。内置 177 条命令，其中 163 条抽取自 Veritas 官方《NetBackup 10.5 命令参考指南》（含官方大纲语法、选项说明、86 条官方示例、原文印刷页码），另 14 条为手册未收录的索引；157 个状态码（全部抽取自官方《NetBackup 10.5 状态码参考指南》，含官方消息/说明/建议操作与原文页码）、84 个真实场景，全部离线检索、不连 NBU 服务器、不接收任何凭证。用于备份策略新增/复制改名、作业失败排查、介质与磁盘池管理、恢复演练、目录库维护等场景。关键词：NetBackup、NBU、命令速查、状态码、备份失败、bpplinfo、bpdbjobs、bperror、bpbackup、bprestore、nbdevquery、vmquery、策略生成、灾备。
metadata:
  agent_created: true
  version: 2.0.0
  author: YiClaw
---

# NBU Command Kit（NetBackup 命令台）

一个离线可查的 NetBackup 运维命令台。**先查再动手**：任何 NBU 操作前，用本地数据确认命令语法、风险等级和执行位置，不凭记忆敲。

核心原则：**命令语法来自 Veritas 官方 10.5 文档重写，风险分级来自运维视角；未实测的项必须标注，高危命令必须先讲后果。**

## 1. 四类入口，按用户意图分流

| 用户说 | 走哪条 | 工具 |
|---|---|---|
| "bpbackup 怎么用" "vmquery 有什么参数" | **查命令** | `nbu_lookup.py cmd <命令>` |
| "状态码 58 什么意思" "作业 196 报错" | **查状态码** | `nbu_lookup.py code <码>` |
| "重删池满了怎么办" "备份一直卡住" | **查场景** | `nbu_lookup.py scene <关键词>` |
| "这批机器要加备份策略" | **生成部署命令** | `gen_deploy_commands.py` |

拿不准用哪个就先全库搜：`nbu_lookup.py search <关键词>`。

## 2. 查命令 / 查状态码 / 查场景

```bash
python3 scripts/nbu_lookup.py cmd bpbackup          # 单条命令完整信息
python3 scripts/nbu_lookup.py code 58               # 状态码含义+排查步骤
python3 scripts/nbu_lookup.py scene 重删             # 场景反查命令
python3 scripts/nbu_lookup.py search 磁带            # 命令+状态码+场景一起搜
python3 scripts/nbu_lookup.py risk                  # 21 条高危命令清单
python3 scripts/nbu_lookup.py risk --medium         # 含 11 条中危
python3 scripts/nbu_lookup.py group                 # 分组与数量概览
python3 scripts/nbu_lookup.py group 存储             # 某分组下全部命令
python3 scripts/nbu_lookup.py stats                 # 收录完整度：完整/部分/索引各多少条
```

数据在 `data/`：`commands.json`（177 条）、`status-codes.json`（157 条，官方手册抽取）、`scenarios.json`（84 条）。检索纯本地，不联网。

### 数据来源与完整度（必须先讲清楚）

177 条中 **163 条抽取自 Veritas 官方《NetBackup 10.5 命令参考指南》**，语法、选项说明、示例均为原文，页码为原文印刷页：

| 来源 | 条数 | 输出表现 |
|---|---|---|
| 官方手册抽取 | 163 | 官方「大纲」语法（163）+ 选项说明（153）+ 官方示例（86）+ 印刷页码 |
| 手册未收录 | 14 | 只有名称/分组/风险/页码，输出标「收录程度: 索引条目 —— 语法与示例未收录」 |

手册未收录的 14 条是 NBDB 工具（`nbdb_backup`/`nbdb_restore`/`nbdb_move`/`nbdb_admin` 等 8 条）、目录库工具（`cat_export`/`cat_import`/`cat_convert`）与 `vwcp_manage`/`resilient_clients`/`nbdeployutil`，它们在另外的手册里。

查到的若是索引条目，**如实告诉用户「这条只有官方页码，语法请按页码查手册」**，不要凭印象补一段语法。`nbu_lookup.py stats` 可随时自证这组数字。

### 输出可信度标注（必须向用户保留）

- **来源 P.X**：官方手册原文印刷页码，可翻页回溯核对。
- **【高】/【中】**：风险分级，见第 4 节。
- **收录程度**：只有「官方手册抽取」与「手册未收录」两种；后者**不得**被描述成"能查到语法"。
- 语法/选项/示例**原文照搬，不改写、不概括**；官方未给示例的命令就是空，不要替它补例子。

## 3. 生成备份策略部署命令（原有能力，保留）

零散备份需求 → 7 列清单 → 五段命令（hosts → 复制策略 → 改名 → 备份测试 → 核对）。

```bash
# 工单/邮件正文 → 7 列清单
python3 scripts/parse_intake_text.py --text 需求.txt --out 清单.csv \
  --detail 明细.csv --template <模板策略名> --old-client <旧客户端名>

# 校验（有 ERROR 先修数据）
python3 scripts/gen_deploy_commands.py --csv 清单.csv --check

# 生成可粘贴命令
python3 scripts/gen_deploy_commands.py --csv 清单.csv --out 部署命令.sh
```

`bppolicynew`/`bpplclients`/`bppldelete` 的官方大纲现在可直接用 `cmd` 查到（来自手册 P.344/P.264/P.274）；但**执行位置、段间一致性、真实踩坑只有下方手册里有**，两者一起看。

**产物形态是硬约束**：纯命令行清单，不含变量、函数、`set -e`、循环判断——最终由运维逐条目视核对后粘贴。语法、命名规则、真实踩坑与未实测项见 [策略批量部署手册](references/policy-deploy.md)。

### 执行前必须核实的四件事

| # | 事项 | 不核实的后果 |
|---|---|---|
| 1 | 模板策略的 policy type 与目标同类 | `-pt` 建后不可改，会建出跑不了备份的策略 |
| 2 | 模板里客户端数量 | 多客户端时 `-rename` 只改一个，其余残留并被一起备份 |
| 3 | 新客户端已在 NBU 注册且可通信 | hosts 只解决解析，客户端未装/未授权会直接失败 |
| 4 | 每段命令的执行位置 | 策略类只在 master；hosts 需 master + 各 media 各一次 |

## 4. 风险分级（这是本工具最重要的部分）

命令库按运维后果分三级。**执行任何【高】命令前，必须先向用户说明不可逆后果并取得确认。**

| 级别 | 含义 | 典型命令 |
|---|---|---|
| **【高】** | 删除数据/介质/数据库记录，或不可逆变更 | `vmdelete` `bpexpdate` `bpcatrm` `bpstudel` `nbdb_move` `bplabel` `cat_convert` `vlteject` |
| **【中】** | 改配置或影响面较大，需停服务/影响后续作业 | `bpdbjobs`（写操作）`bpsetconfig` `nbsetconfig` `bpconfig` `nbstlutil` `tpunmount` `nbreplicate` |
| **无标注** | 只读查询或常规操作 | `bppllist` `bpimagelist` `bpdbjobs`（只读）`bpps` `bpgetconfig` `nbdevquery` |

完整清单：`python3 scripts/nbu_lookup.py risk --medium`。

### 高危命令的共同特征

- **改了记不回来**：`bpexpdate` 提前过期映像、`bpcatrm` 删目录库记录，删掉后只能靠已有备份恢复。
- **动了介质库**：`vmdelete`/`vmchange` 直接改 EMM 卷记录，写错卷号会让整盘磁带变成"未知介质"。
- **换了数据库位置**：`nbdb_move` 移动 NBDB 后若服务未正确重启，整个 NBU 起不来。

## 5. 执行位置（NBU 最容易踩的坑）

| 命令类别 | 在哪执行 |
|---|---|
| 策略类（`bppolicynew`/`bpplclients`/`bpplinfo`/`bpbackup`） | **仅 master server**，root |
| 介质/设备类（`vm*`/`tp*`/`bpmedia`） | master 或对应 media server，视对象归属 |
| hosts 写入 | master + **每台需要解析客户端名的 media 各一次** |
| 客户端侧（`bpplclients` 之外的客户端命令） | 对应客户端本地 |

**位置错的表现**：命令成功退出但对象没变（在错误服务器上操作了同名但不同的对象）。

## 6. 输出与交付

- 查命令/状态码：直接把结果贴进对话，保留 `来源 P.X` 与风险标注。状态码的「建议操作」是官方原文步骤，**不要压缩成一句概括**；含日志样例的条目照原样保留，便于比对现场日志。
- 生成策略命令：**命令块直接贴进对话**，不只给文件路径；同时列出需人工确认的风险项。
- 涉及【高】命令时，先给"会发生什么 + 不可逆在哪 + 回滚方式"，再给命令。

## 7. 诚实边界

- 命令语法与状态码文本出自 Veritas 官方 NetBackup 10.5《命令参考指南》/《状态码参考指南》抽取，**未在真实 NBU 生产环境逐条实测**。
- **状态码 157 条全部来自官方手册**：`消息`→标题、`说明`→含义（叙述段）+ 常见原因（项目符号）、`建议操作`→步骤，页码为原文印刷页。逐字校验标题 3421/3421、步骤首段 7209/7209 命中；不增删不改写。
- **语法来自官方手册抽取**：163/177 条有官方「大纲」，其中 86 条附官方示例（`nbu_lookup.py stats` 可核验）；剩余 14 条是 NBDB/Catalog 工具，不在本手册内，只有名称与页码。
- 抽取只做**格式清洗**（跨行合并、剥离页眉页码与平台路径说明），不改写语句；抽查与原文逐字一致。
- 标注"未实测"的参数形态，执行前用 `man <命令>` 在目标版本核对。
- 所有脚本测试均使用本地文件与 stub，**从未连接任何真实 NBU 服务器**、不接收也不存储任何凭证。
- 数据里带页码是为了让用户能回溯官方原文，**不以本工具替代官方文档**：版本差异以 `man` 与官方手册为准。
- 本工具只**查和生成命令**，不执行 NBU 操作、不修改生产 hosts、不承担执行结果。

## 8. 配套资源

- [策略批量部署手册](references/policy-deploy.md)：7 列清单、命名规则、五段命令语法与执行位置、真实踩坑表、一机多对象边界、未实测清单。
- `data/commands.json` / `data/status-codes.json` / `data/scenarios.json`：结构化命令库，可直接程序化检索。
- `assets/intake-template.csv`：7 列清单样例（已脱敏）。
- `examples/deploy-sample.sh`：五段命令产物样例。
