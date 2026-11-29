# 交付批次 2026-11-29

会员空间平台（私有化部署，虚构测试数据）三个独立工单的交付代码。每单一个自包含子目录，
各自有 `README.md`（运行与测试）、`Makefile`、`tests/`，互不依赖，可单独 clone 使用。

| 工单 | 模块 | 子目录 | 技术栈 | 用例数 |
|---|---|---|---|---|
| #2532 S3-SOP-010 SOP 步骤输出表单定义与提交校验 | SOP 引擎与工作台 | [`2532-sop-form/`](2532-sop-form/) | FastAPI + SQLAlchemy 2 + Pydantic 2 | 40 |
| #1981 S3-MATCH-002 供需条目编辑接口与状态机 | 供需、匹配与商机 | [`1981-sd-items/`](1981-sd-items/) | FastAPI + SQLAlchemy 2 + Alembic | 56 |
| #1968 S6-ACAD-027 学习记录写入会员档案 | 学院 v1 | `1968-academy-sync/` | FastAPI + SQLAlchemy 2 | 待推送 |

## 跑起来（以 2532 为例）

```bash
cd 2532-sop-form
pip install -r requirements.txt
make check      # 40 passed
make dev        # http://127.0.0.1:8021/docs
```

## 统一约定

- 业务表统一含 `id(UUID) / org_id / site_id / created_at / created_by / updated_at / deleted_at`（软删除）。
- 金额一律以「分」存整数。
- 配置与密钥只从环境变量读取（`DATABASE_URL` 等），仓内无任何硬编码凭据。
- 目标库 PostgreSQL 16（pgvector），本地与测试用 SQLite。
- 依赖其他工单（S2-TAX / S2-CRM / S2-IAM / 对象存储）时先用接口桩，对接点写在各单 README 的「对接点」一节。
- 全部数据虚构，不含真实企业或个人信息，交付物不出现客户名称。
