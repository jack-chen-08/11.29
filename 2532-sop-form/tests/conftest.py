from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TEST_URL = os.environ.get("TEST_DATABASE_URL", "")
if not TEST_URL:
    raise RuntimeError(
        "TEST_DATABASE_URL 未设置：测试必须在 PostgreSQL 16 上跑，"
        "例 postgresql+psycopg://app:app@127.0.0.1:5432/app_test"
    )
os.environ["DATABASE_URL"] = TEST_URL
sys.path.insert(0, str(ROOT))


def _reset_and_migrate() -> None:
    """downgrade base → upgrade head：被测表只由交付的迁移脚本建出，不走 create_all。"""
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", TEST_URL.replace("%", "%%"))
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")


@pytest.fixture(scope="session", autouse=True)
def _schema():
    _reset_and_migrate()

from sop.objects import ObjectStore, RefObject  # noqa: E402
from sop.schema import FieldSpec, FieldType, FormSchema, ObjectRefType, OptionSource  # noqa: E402
from sop.storage import FileStore, StoredFile  # noqa: E402
from sop.taxonomy import DictEntry, TaxonomyStore  # noqa: E402
from sop.validator import ValidationContext  # noqa: E402


@pytest.fixture()
def taxonomy() -> TaxonomyStore:
    tax = TaxonomyStore()
    tax.add("industry", DictEntry("mfg", "制造业"))
    tax.add("industry", DictEntry("retail", "零售"))
    tax.add("industry", DictEntry("mining", "采矿（已停用）", status="disabled"))
    return tax


@pytest.fixture()
def objects() -> ObjectStore:
    return ObjectStore([
        RefObject("company", "c_001", "示范科技"),
        RefObject("company", "c_hidden_only", "不可见企业", visible_to={"u_other"}),
        RefObject("contact", "p_001", "张三"),
    ])


@pytest.fixture()
def storage() -> FileStore:
    return FileStore([
        StoredFile("inst/att-1.pdf", "inst-1"),
        StoredFile("inst/att-other.pdf", "inst-2"),
    ])


@pytest.fixture()
def ctx(taxonomy, objects, storage) -> ValidationContext:
    return ValidationContext(taxonomy=taxonomy, objects=objects, storage=storage,
                             instance_id="inst-1", actor_id="u_demo")


@pytest.fixture()
def form_all_types() -> FormSchema:
    """10 种字段类型各一个。"""
    return FormSchema(
        form_code="sop_step_output",
        version=1,
        title="SOP 步骤输出",
        fields=[
            FieldSpec(key="title", type=FieldType.text, label="标题", required=True, maxLength=20),
            FieldSpec(key="note", type=FieldType.textarea, label="备注", max=50),
            FieldSpec(key="amount", type=FieldType.number, label="金额（分）", min=0, max=1000000),
            FieldSpec(key="due_date", type=FieldType.date, label="截止日"),
            FieldSpec(key="met_at", type=FieldType.datetime, label="会面时间"),
            FieldSpec(key="industry", type=FieldType.select, label="行业",
                      options_source=OptionSource(kind="taxonomy", dict_code="industry")),
            FieldSpec(key="interests", type=FieldType.multiselect, label="兴趣",
                      options_source=OptionSource(kind="static", options=[
                          {"value": "ai", "label": "人工智能"},
                          {"value": "esg", "label": "ESG"},
                          {"value": "old", "label": "旧选项", "disabled": True},
                      ])),
            FieldSpec(key="contract", type=FieldType.attachment, label="合同附件"),
            FieldSpec(key="company", type=FieldType.object_ref, label="关联企业",
                      object_type=ObjectRefType.company),
            FieldSpec(key="need_follow", type=FieldType.boolean, label="需跟进"),
        ],
    )
