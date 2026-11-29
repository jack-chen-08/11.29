# 证据链规格（复现范围与边界）

本文件定义三个子仓（`2532-sop-form` / `1981-sd-items` / `1968-academy-sync`）交付时附带的证据链：
**买方或审核方在干净机器上照抄一条命令，应得到与我们提交时一致的结果。**

## 一、一条命令复现

```bash
# 前置：docker 可用；Python 3.12；子仓 requirements.txt 已装
bash tools/repro.sh 2532-sop-form sop2532 8055 sop.main:app
bash tools/repro.sh 1981-sd-items sd1981 8056 sd.main:app
bash tools/repro.sh 1968-academy-sync acad1968 8057 academy.main:app
```

脚本做八件事：起 PG16 容器（已存在则复用）→ 建库 → `alembic downgrade base` → `upgrade head`
→ `pytest` → 起 uvicorn → 跑验收探针 → HTTP 冒烟 → 写 `docs/evidence/*` 与 `manifest.sha256`。

**判定标准**：脚本最后打印 `FAIL=0` 且 `pytest` 全 passed，即与我们的证据包一致。

## 二、证据件与它证明什么

| 文件 | 证明什么 | 由谁生成 |
|---|---|---|
| `env.txt` | 复现环境（机器、Python、依赖版本、PG 版本、镜像 digest、git commit） | repro.sh |
| `alembic_pg16.txt` | 迁移链可逆可重建：`downgrade base` 成功、`upgrade head` 成功、`current` 在 head、`check` 无漂移 | repro.sh |
| `schema_pg16.txt` | 表/列/可空性/索引数 —— 与模型一致，且**由迁移建出**（不是 create_all） | repro.sh |
| `pytest_pg16.txt` | 全部用例在真 PG16 上的原始输出 | repro.sh |
| `smoke_pg16.txt` | 真实进程 + 真实 HTTP：健康检查、OpenAPI 路径清单 | repro.sh |
| `audit_probe_before.txt` | 修复前的验收探针输出（FAIL 行即问题清单，可对照） | 人工一次性，随交付保留 |
| `audit_probe_after.txt` | 同一探针、同一命令在修复版上的输出（应 0 FAIL） | repro.sh |
| `manifest.sha256` | 上述文件哈希，防篡改/防替换 | repro.sh |

完整性自检：

```bash
cd docs/evidence && sha256sum -c manifest.sha256
```

## 三、验收覆盖（以 2532 为例，AC 原文逐条对应）

| AC | 证据位置 |
|---|---|
| AC1 十种字段类型各有合法与非法测试 | `pytest_pg16.txt`（`tests/test_field_types.py`）+ `audit_probe_after.txt` 的 `AC1 …` 23 行 |
| AC2 字典外取值与已停用取值都返回字段级错误 | 同名文件 `AC2 字典外` / `AC2 已停用` 两行 |
| AC3 错误响应为 field、code、message 三字段 | `AC3 字段错误三键` + `AC3 请求体类型错误也走三键` 两行 |

另含自审回归（买方未要求、我们主动补的 6 类）：`R1` 非有限浮点不 500、`R2/R3` 不适用约束在定义层拒绝、
`R4` 跨租户隔离、`R5` 重复提交 409 —— 对应 `audit_probe_before.txt` 的 9 条 FAIL 与 `after` 的 0 FAIL。

## 四、边界：证据链不覆盖什么

明写在这里，避免把「没测」误读成「已保证」：

1. **不做性能/并发压测**：吞吐、延迟、连接池上限均未测，不在本单范围。
2. **不做前端渲染实测**：只保证接口与数据结构，渲染器（S3-SOP-022）的展示不在本单。
3. **真实依赖为桩**：`TaxonomyStore`（S2-TAX）、`FileStore`（S3-SOP-021 上传）、`ObjectStore`（S2-OBJ）、
   `X-Actor-Id`/`X-Org-Id`（S2-IAM）四处是进程内桩，替换签名与注入点在 README 第六节；
   **与真实服务的联调不在本单**，桩的行为不等于线上行为。
4. **数据库只验证 PostgreSQL 16**：未覆盖其他版本/其他引擎；SQLite 不作为支持目标。
5. **附件正向路径**只能在进程内注入（无上传端点），证据包里只覆盖「不存在/跨实例」的拒绝分支，
   正向分支由 `tests/test_api.py` 的注入式用例证明。
6. **不承诺数据迁移**：无历史数据搬迁场景。

## 五、与提交正文的对应

提交正文里引用的三行硬指标，均可在证据包中直接查到：

- `pytest`：`pytest_pg16.txt` 末行 `50 passed`
- 验收探针：`audit_probe_after.txt` 末行 `合计 36 条，FAIL=0`
- 迁移健康：`alembic_pg16.txt` 中 `No new upgrade operations detected`
- 代码版本：`env.txt` 中的 git commit（提交正文同时给出短 sha）
