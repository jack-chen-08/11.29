# 交付批次 2026-11-29

会员空间平台（私有化部署，虚构测试数据）三个独立工单的交付代码。每单一个自包含子目录，
各自有 `README.md`（运行与测试）、`Makefile`、`migrations/`、`tests/`，互不依赖，可单独 clone 使用。

| 工单 | 模块 | 子目录 | 技术栈 | 用例数 | 迁移 |
|---|---|---|---|---|---|
| #2532 S3-SOP-010 | SOP 表单定义与校验（10 种字段类型 + 跨字段规则 + 发布版本化） | `2532-sop-form/` | FastAPI + SQLAlchemy 2 + Alembic | 40 | `migrations/versions/0001_sop_form.py` |
| #1981 S3-MATCH-002 | 供需条目编辑接口与状态机（6 状态 / 10 条合法边 / 8 个动作） | `1981-sd-items/` | FastAPI + SQLAlchemy 2 + Alembic | 70 | `migrations/versions/0001_sd_item.py` |
| #1968 S6-ACAD-027 | 学习记录写入会员档案（互动记录 + 行为标签 + 撤销回退） | `1968-academy-sync/` | FastAPI + SQLAlchemy 2 + Alembic | 18 | `migrations/versions/0001_academy.py` |

## 逐单入口

- **2532**：`cd 2532-sop-form && pip install -r requirements.txt && make test`
  要点：字段类型注册表 `sop/schema.py`、校验器 `sop/validator.py`（跨字段规则 DAG + 环检测）、
  表单版本发布后不可改，改则升版。
- **1981**：`cd 1981-sd-items && pip install -r requirements.txt && make test`
  要点：状态机全表在 `sd/state_machine.py`，非法流转统一 409 并回 `allowed_actions`；
  `connecting` / `deal` 仅接受 `X-Internal-Token`（事件入口），普通编辑角色 403。
- **1968**：`cd 1968-academy-sync && pip install -r requirements.txt && make test`
  要点：`LearningProfileSync.complete()` 写 1 条互动 + 若干行为标签，标签已存在只延长
  `valid_until`；`revoke()` 按「来源课程」摘除，只有本课产生的标签才删。CRM 侧为 mock，
  对接点见该目录 README。

## 共同约定

Python 3.11+ / FastAPI / SQLAlchemy 2 / Alembic / PostgreSQL 16 为目标库（本地与测试用 SQLite）；
业务表统一 `id / org_id / site_id / created_at / created_by / updated_at / deleted_at`；
金额以「分」存整数；配置只从环境变量读取；全部数据为虚构。
