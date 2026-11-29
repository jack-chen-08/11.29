# 学院 · 课期报名名单与出勤统计接口（S6-ACAD-035）

会员空间平台「学院 v1」的课期名单查询与出勤统计接口，含手机号明文查看与审计留痕。

## 一、接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/admin/academy/sessions/{sid}/roster` | 名单：筛选、排序、分页 |
| GET | `/api/admin/academy/sessions/{sid}/roster/summary` | 报名数、候补数、待审核数、签到数、出勤率、非会员数 |
| POST | `/api/admin/academy/sessions/{sid}/roster/{enrollment_id}/reveal-mobile` | 查看手机号明文，每次调用写审计日志 |

名单每行返回：姓名、企业简称（非会员返回自填企业名并带「非会员」标记）、会员等级、报名来源、报名状态、签到时间、学习记录状态、是否扣权益、负责会员经理、手机号后 4 位。

筛选参数：`enroll_status`（可重复）、`is_member`、`signed_in`；排序参数：`sort=created_at|signed_in_at`、`order=asc|desc`；分页 `page`、`page_size`。

## 二、运行

```bash
# 1. 数据库（PostgreSQL 16）
docker run -d --name pg2009 -p 5433:5432 \
  -e POSTGRES_USER=academy -e POSTGRES_PASSWORD=academy_dev_pw -e POSTGRES_DB=academy \
  pgvector/pgvector:pg16

# 2. 依赖
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

# 3. 建表（只走迁移，不用 create_all）
export DATABASE_URL="postgresql+psycopg://academy:academy_dev_pw@127.0.0.1:5433/academy"
.venv/bin/alembic upgrade head

# 4. 起服务
export APP_ENV=dev
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8209
```

配置与密钥全部来自环境变量，示例见 `.env.example`；代码与仓库内不含任何连接串和口令。

## 三、测试

```bash
export DATABASE_URL="postgresql+psycopg://academy:academy_dev_pw@127.0.0.1:5433/academy"
.venv/bin/python -m pytest tests -v
```

实测结果（PostgreSQL 16.16 真实实例，建表经 Alembic 迁移）：

```
tests/test_roster.py::test_ac1_member_manager_sees_only_own_members PASSED
tests/test_roster.py::test_ac1_member_manager_summary_also_scoped PASSED
tests/test_roster.py::test_admin_sees_all_rows PASSED
tests/test_roster.py::test_ac2_reveal_mobile_writes_audit_log PASSED
tests/test_roster.py::test_ac2_reveal_denied_without_permission PASSED
tests/test_roster.py::test_reveal_without_phone_returns_404 PASSED
tests/test_roster.py::test_ac3_attendance_rate_is_70 PASSED
tests/test_roster.py::test_summary_breakdown PASSED
tests/test_roster.py::test_summary_empty_session_returns_zero PASSED
tests/test_roster.py::test_non_member_row_is_marked PASSED
tests/test_roster.py::test_mobile_only_tail_is_exposed PASSED
tests/test_roster.py::test_filters_and_sort PASSED
tests/test_roster.py::test_cross_org_session_is_404 PASSED
tests/test_roster.py::test_activity_batch_sync_updates_status PASSED
tests/test_roster.py::test_activity_failure_degrades_to_local PASSED

======================== 15 passed ========================
```

用例说明：数据库为真实 PostgreSQL 16，不用 SQLite；表结构由 Alembic 迁移建立，运行期与测试期都不调用 `metadata.create_all`，因此测试库与生产库走完全相同的建表路径。每个用例前 TRUNCATE，互不干扰。

## 四、验收标准对应

**AC1 会员经理只返回本人负责会员的行**
`_scoped_enrollment_query` 在会员经理角色下追加 `owner_manager_id = 当前用户` 条件，名单与统计接口共用同一查询构造。用例 `test_ac1_member_manager_sees_only_own_members` 断言会员经王海只能看到自己的 9 行、看不到李静名下会员；`test_ac1_member_manager_summary_also_scoped` 断言统计接口同样受限。

**AC2 调用 reveal-mobile 后审计日志新增一条查看手机号明文记录**
接口校验 `academy.roster.mobile:read` 权限，通过后写入 `acad_audit_log`，审计与业务返回在同一事务提交——留痕失败则本次查看不成立。用例断言：调用后审计条数从 0 变 1、`action=academy.roster.mobile.reveal`、`target_id` 指向该报名、审计明细中不含明文手机号；再调一次变 2 条；无权限角色返回 403 且不产生审计记录。

**AC3 10 条有效报名、7 条签到时出勤率返回 70.0**
出勤率 = 有效报名中签到数 ÷ 有效报名数 × 100，`round(..., 1)` 保留 1 位小数；有效报名只统计 `registered`，候补与待审核不计入分母。用例造 10 条有效报名、7 条签到，断言 `attendance_rate == 70.0` 且序列化带小数点；另测空课期返回 0.0 不抛除零。

## 五、与其它工单的对接点

| 依赖工单 | 本单实现 | 生产替换方式 |
|---|---|---|
| S2-IAM（身份、角色、数据范围） | `app/security.py`：角色到权限映射、会员经理范围判定；test/dev 下用请求头注入调用者（显示名支持百分号编码） | `get_principal` 改为解析 S2-IAM 签发的 JWT 并取其数据范围，`Principal` 结构不变；负责经理姓名 `resolve_display_names` 改为调 S2-IAM 批量用户查询 |
| S2-AUDIT（审计日志） | `app/audit.py` 落本地 `acad_audit_log` 表 | `write_audit` 内部改为调用 S2-AUDIT 事件接口，字段一一对应 |
| S3-MINI 活动模块（报名状态） | `app/activity.py` 的 `MockActivityClient` | 设 `ACTIVITY_CLIENT=http` 与 `ACTIVITY_MODULE_BASE_URL`，用 `HttpActivityClient`；请求/响应契约见该文件注释 |

活动模块批量校准在每次打开名单或统计时执行，未命中或调用失败的报名保留本地状态并记录告警日志，不阻断名单（用例 `test_activity_failure_degrades_to_local` 覆盖）。

## 六、数据模型

四张表，均含 `id(UUID)`、`org_id`、`site_id`、`created_at`、`created_by`、`updated_at`、`deleted_at` 统一列并支持软删除：

- `acad_session` 课期
- `crm_member` 会员主档（只读引用）
- `acad_enrollment` 课期报名（含 `external_id` 与 `last_synced_state` 用于活动模块校准）
- `acad_audit_log` 审计日志（明细存 JSONB）

## 七、本单不覆盖

- 名单导出（按需求走平台导出审批，不在本单）
- 报名与签到的写入逻辑（属活动模块与小程序侧）
- 会员主档维护、权限点配置与角色分配（属 S2-CRM、S2-IAM）
- 手机号解密与脱敏存储策略（本单只做展示层后 4 位与明文查看留痕）

## 八、目录

```
app/
  config.py        环境变量配置（缺失即报错，无隐式默认）
  db.py            引擎与会话，不调用 create_all
  models.py        四张表
  schemas.py       响应模型
  security.py      S2-IAM 桩：角色权限、数据范围
  activity.py      活动模块批量接口（Mock + HTTP）
  audit.py         S2-AUDIT 落库
  routers/roster.py 三个接口
  main.py          应用入口
alembic/versions/0001_init.py  建表迁移（纯 DDL）
tests/             15 条用例
```
