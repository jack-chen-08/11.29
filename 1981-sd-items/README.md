# S3-MATCH-002 供需条目编辑接口与状态机（#1981）

会员空间平台的供需条目：员工代录、会员从小程序发布、按类型/行业/企业/有效期/关键词筛选，
以及一条**只有 7 个动作、8 条合法边**的状态机。目标库 PostgreSQL 16，本地与测试用 SQLite。

## 跑起来

```bash
pip install -r requirements.txt
make test        # 58 passed
make dev         # http://127.0.0.1:8022/docs
make openapi     # 重新导出 docs/openapi.json（10 个 path）
```

所有接口都从请求头取调用者：`X-Actor-Id`、`X-Roles`（逗号分隔）、`X-Company-Id`、
`X-Org-Id`、`X-Site-Id`（后两个有默认值）。生产环境由网关校验令牌后注入，本服务不自己解析 JWT。

## 接口一览

| 方法 | 路径 | 说明 | 权限 |
|---|---|---|---|
| POST | `/api/sd/items` | 员工代录条目，落库为 `draft`，`published_by_type=staff` | 编辑角色 |
| POST | `/api/sd/items/member` | 会员发布入口，落库为 `draft`，`published_by_type=member` | 会员账号 |
| GET | `/api/sd/items` | 筛选 + 分页：`kind` `status` `demand_type` `industry` `publisher_company_id` `valid_from` `valid_to` `q` `page` `size` | 编辑角色 / 会员（仅本企业） |
| GET | `/api/sd/items/{id}` | 详情，附 `allowed_actions` | 同上 |
| PATCH | `/api/sd/items/{id}` | 编辑，仅 `draft` / `pending_review` 可改，否则 409 | 编辑角色 |
| POST | `/api/sd/items/{id}/submit` | 提交审核 `draft → pending_review` | 编辑角色 |
| POST | `/api/sd/items/{id}/withdraw` | 撤回 `pending_review → draft` | 编辑角色 |
| POST | `/api/sd/items/{id}/publish` | 审核通过 `pending_review → published` | 编辑角色 |
| POST | `/api/sd/items/{id}/reject` | 审核驳回 `pending_review → draft` | 编辑角色 |
| POST | `/api/sd/items/{id}/expire` | 到期自动关闭 `published → closed`（关闭原因固定为「有效期已过」） | 编辑角色 / 定时任务 |
| POST | `/api/sd/items/{id}/close` | 关闭，`reason` 必填（空白 → 422） | 编辑角色 |
| POST | `/api/sd/items/{id}/connecting` | 事件入口：生成商机时 `published → connecting`，凭 `X-Internal-Token` | 内部事件 |
| POST | `/api/sd/items/{id}/deal` | 事件入口：商机成交 `connecting → deal`，凭 `X-Internal-Token` | 内部事件 |
| DELETE | `/api/sd/items/{id}` | 软删除，仅 `draft` / `pending_review` | 编辑角色 |

## 状态机（`sd/state_machine.py`）

```
draft --submit--> pending_review --withdraw/reject--> draft
                        |
                     publish
                        v
                   published --mark_connecting--> connecting --mark_deal--> deal
                        |                            |
                      close                        close
                        v                            v
                      closed  <---- expire（到期自动关）---- published
```

| 状态 | 含义 | 可走动作 |
|---|---|---|
| `draft` | 草稿 | submit |
| `pending_review` | 待审核 | withdraw / reject / publish |
| `published` | 已公示 | mark_connecting / close / expire |
| `connecting` | 匹配中 | mark_deal / close |
| `deal` | 已成交（终态） | — |
| `closed` | 已关闭（终态） | — |

合法边只有 8 条，全部写在 `TRANSITIONS` 一张表里；`next_status()` 命中不了就抛
`InvalidTransition`，接口层统一转 **409**，响应体带 `current_status` / `action` /
`allowed_actions`，前端据此置灰按钮，不必在前端再写一份状态机。

## 错误码

| HTTP | code | 触发 |
|---|---|---|
| 409 | `invalid_transition` | 状态机没有这条边（含终态再接动作、改已公示条目、删除已公示条目） |
| 422 | — | 入参不合法：缺必填、`reason` 空白、`PATCH` 空对象、多传字段 |
| 403 | `forbidden` | 前台会员账号调编辑接口；无编辑角色 |
| 404 | `not_found` | 条目不存在或已软删除 |

## 权限与数据范围

- 编辑角色：`ops_specialist`（运营专员）、`member_manager`（会员经理）、`opportunity_manager`（商机经理）。
- 前台会员账号 `member_frontend`：可读自己企业条目、可走 `/items/member` 发布，**任何编辑接口 403**。
- 会员列表查询强制带 `publisher_company_id = X-Company-Id`，翻页也翻不出别人的条目。

## 对接点

| 依赖 | 本单如何对接 | 集成时替换 |
|---|---|---|
| S2-IAM（身份/角色） | 读网关注入的 `X-Roles` / `X-Actor-Id` / `X-Company-Id` | 无需改代码，保证网关剥离外部同名头 |
| S2-CRM（企业/联系人） | `create_from_member(db, ContactRef(...), payload)` 接收 `contact_id` / `company_id` | 联系人校验接口就绪后，在服务函数入口补一次存在性查询 |
| S3-MATCH 商机 | `set_connecting()` / `set_deal()` 两个服务函数，由商机事件回调 | 事件总线就绪后改成订阅 `opportunity.created` / `opportunity.won` |
| S3-MINI 小程序 | 直调 `sd.service.create_from_member`，也可走 `POST /api/sd/items/member` | 两个入口共用同一个服务函数，不会出现两套校验 |
| 对象存储 | 不涉及 | — |

## 约定符合性

- 业务表 `sd_item` 带 `id / org_id / site_id / created_at / created_by / updated_at / deleted_at`，软删除。
- 金额 `budget_cents` 以「分」存整数。
- 配置只从环境变量读（`DATABASE_URL`、`INTERNAL_EVENT_TOKEN`），仓内无硬编码凭据、无真实企业或个人数据。
- `connecting` / `deal` 只认 `X-Internal-Token`，普通编辑角色拿到这两个地址也推不动状态（403），
  避免有人用 curl 把条目直接改成「已成交」。令牌未配置时这两个入口整体关闭（同样 403）。
- 迁移见 `migrations/versions/0001_sd_item.py`（Alembic）。
- OpenAPI 片段见 `docs/openapi.json`（10 个 path / 6 个 schema，`make openapi` 生成）。
