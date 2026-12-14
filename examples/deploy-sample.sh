#!/bin/bash
# NBU 新增备份策略 · 三段部署命令
# 环境：NetBackup master server，root 执行
# 模板：TPL-SYS_198.51.100.65_TPL-ASSET_aps_file_full
# 规模：7 台客户端 / 7 条策略（SYS-A01 示例 5 条 + SYS-B01 示例 2 条）

# ============================================================
# (1) hosts 写入 —— 7 台资产解析
# ============================================================
cp -p /etc/hosts /etc/hosts.bak.$(date +%Y%m%d_%H%M%S)
cat >> /etc/hosts <<'EOF'
192.0.2.11   ASSET-A01
192.0.2.12   ASSET-A02
192.0.2.21  ASSET-A03
192.0.2.22  ASSET-A04
192.0.2.23  ASSET-A05
198.51.100.11  ASSET-B01
198.51.100.12  ASSET-B02
EOF

# ============================================================
# (2) 复制策略 —— 以模板复制出 7 条新策略
# ============================================================
bppolicynew  A_SYS-A01_ASSET-A01_192.0.2.11_lan_file_full              -sameas TPL-SYS_198.51.100.65_TPL-ASSET_aps_file_full
bppolicynew  A_SYS-A01_ASSET-A02_192.0.2.12_lan_file_full              -sameas TPL-SYS_198.51.100.65_TPL-ASSET_aps_file_full
bppolicynew  A_SYS-A01_ASSET-A03_192.0.2.21_lan_file_full             -sameas TPL-SYS_198.51.100.65_TPL-ASSET_aps_file_full
bppolicynew  A_SYS-A01_ASSET-A04_192.0.2.22_lan_file_full             -sameas TPL-SYS_198.51.100.65_TPL-ASSET_aps_file_full
bppolicynew  A_SYS-A01_ASSET-A05_192.0.2.23_lan_file_full             -sameas TPL-SYS_198.51.100.65_TPL-ASSET_aps_file_full
bppolicynew  A_SYS-B01_ASSET-B01_198.51.100.11_lan_db-postgresql_full     -sameas TPL-SYS_198.51.100.65_TPL-ASSET_aps_file_full
bppolicynew  A_SYS-B01_ASSET-B02_198.51.100.12_lan_db-postgresql_full     -sameas TPL-SYS_198.51.100.65_TPL-ASSET_aps_file_full

# ============================================================
# (3) 更新客户端 —— TPL-ASSET 改成各自资产编号
# ============================================================
bpplclients A_SYS-A01_ASSET-A01_192.0.2.11_lan_file_full                -rename TPL-ASSET    ASSET-A01
bpplclients A_SYS-A01_ASSET-A02_192.0.2.12_lan_file_full                -rename TPL-ASSET    ASSET-A02
bpplclients A_SYS-A01_ASSET-A03_192.0.2.21_lan_file_full               -rename TPL-ASSET    ASSET-A03
bpplclients A_SYS-A01_ASSET-A04_192.0.2.22_lan_file_full               -rename TPL-ASSET    ASSET-A04
bpplclients A_SYS-A01_ASSET-A05_192.0.2.23_lan_file_full               -rename TPL-ASSET    ASSET-A05
bpplclients A_SYS-B01_ASSET-B01_198.51.100.11_lan_db-postgresql_full       -rename TPL-ASSET    ASSET-B01
bpplclients A_SYS-B01_ASSET-B02_198.51.100.12_lan_db-postgresql_full       -rename TPL-ASSET    ASSET-B02

# ============================================================
# (4) 发起备份策略测试 —— 手动触发，验证策略能否跑通
# ============================================================
bpbackup -i -p  A_SYS-A01_ASSET-A01_192.0.2.11_lan_file_full
bpbackup -i -p  A_SYS-A01_ASSET-A02_192.0.2.12_lan_file_full
bpbackup -i -p  A_SYS-A01_ASSET-A03_192.0.2.21_lan_file_full
bpbackup -i -p  A_SYS-A01_ASSET-A04_192.0.2.22_lan_file_full
bpbackup -i -p  A_SYS-A01_ASSET-A05_192.0.2.23_lan_file_full
bpbackup -i -p  A_SYS-B01_ASSET-B01_198.51.100.11_lan_db-postgresql_full
bpbackup -i -p  A_SYS-B01_ASSET-B02_198.51.100.12_lan_db-postgresql_full

# ============================================================
# (5) 核对 —— 策略是否建出来 + 备份作业结果
# ============================================================
bpplinfo -L | grep -E 'A_(SYS-A01|SYS-B01)_' || echo "注意：未匹配到新策略名，请手工核对"
bpdbjobs -most_columns | head -20
bperror -backstat -hoursago 1
