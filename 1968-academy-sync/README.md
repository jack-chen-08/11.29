# S6-ACAD-027 学习记录写入会员档案（#1968）

学习记录变 `completed` 后，把这件事写进 CRM 会员档案：一条互动记录 + 若干行为标签；
签到撤销时整体回退。CRM 侧本单先用 mock（`academy/crm_mock.py`），真实接口就绪后替换客户端即可。

## 跑起来

```bash
pip install -r requirements.txt
make test        # 17 passed
make dev         # http://127.0.0.1:8023/docs
```

## 三条链路

### 1. 完成课程 → 写互动记录 + 行为标签

`LearningProfileSync.complete(record_id)`：

- **互动记录**：`type=活动`、`channel=系统生成`、`company_id=记录所属企业`、`contact_id=签到联系人`、
  `occurred_at=签到时间`、`summary=参加学院课程：{课程名}（{期次}）`、
  `related_object={type: academy_session, id: 期次 id, course_no: 课程编号}`。
- **标签**：课程挂两类标签 —— 赛道标签写给**企业**、兴趣话题标签写给**联系人**。
  每条 `tag_link` 固定：`source=行为`、`confidence=1.0`、`evidence=完成课程 {course_no}`、
  `review_status=已确认`、`valid_until=签到日 + 365 天`。
- **幂等**：同一对象同一标签已存在时**只延长 `valid_until`**（取较晚者），不新建；
  并把第二次命中的课程号追加进 `source_course_nos`，供撤销时判断「是否还有别的课在用」。
- **回填**：`learning_record.profile_synced_at = now()`，`status=completed`，`crm_interaction_id` 落库。
- **幂等重放**：已同步的记录再调一次，返回 `already_synced`，不再写第二条互动。

### 2. 关闭个性化推荐

`member_contact.personalization_enabled == false` 时：**仍写互动记录**（档案要留痕），
**不写任何标签**（不做画像）。返回体里 `tags_skipped=true`。

### 3. 签到撤销 → 回退

`LearningProfileSync.revoke(record_id)`：

- 撤销对应互动记录（`reversed=true`，不物理删除，保留审计痕迹）；
- 标签按**来源课程**摘除：某标签若只有这门课产生 → 删除；若另一门课也命中过 → 只从
  `source_course_nos` 里摘掉本课，标签保留（`tags_detached` 而非 `tags_deleted`）；
- `profile_synced_at` 清空、`status=revoked`；对 `revoked` 记录再次 complete 会被拒（409）。

## 表结构

| 表 | 作用 |
|---|---|
| `academy_course` | 课程，挂 `track_tags`（赛道）与 `interest_tags`（兴趣话题） |
| `academy_session` | 期次，签到时间落在期次上 |
| `academy_learning_record` | 学习记录，含 `status` / `profile_synced_at` / `crm_interaction_id` |
| `academy_member_contact` | 会员联系人投影（企业归属 + 个性化开关） |
| `academy_synced_tag_link` | 本地留痕：写过哪些 `tag_link`、由哪些课程产生（CRM 侧是权威副本） |

全部表带 `id / org_id / site_id / created_at / created_by / updated_at / deleted_at`（软删除），
迁移见 `migrations/versions/0001_academy.py`。

## 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/academy/records/{id}/complete` | 学习记录完成 → 写档案（幂等） |
| POST | `/api/academy/records/{id}/revoke` | 签到撤销 → 回退（幂等） |
| GET | `/api/academy/records/{id}` | 记录状态、`profile_synced_at`、`crm_interaction_id` |
| GET | `/api/academy/crm/state` | 调试用：mock 里的互动、标签与调用流水 |

## 对接点

| 依赖 | 本单如何对接 | 集成时替换 |
|---|---|---|
| S2-CRM 互动记录 | `CrmMock.create_interaction()` / `revoke_interaction()`，签名与字段按工单给定 | 换成 `POST /crm/interactions`、`PATCH /crm/interactions/{id}/reverse` 的 HTTP 客户端 |
| S2-CRM 标签关系 | `CrmMock.upsert_tag_link()` / `remove_course_from_tag_link()`：先按 (目标, 标签) 查重，命中则只延长有效期 | 换成 `POST /crm/tag-links`（幂等键 target+tag）与 `DELETE /crm/tag-links/{id}` |
| S2-TAX 字典与标签 | 标签以 `tag_code` 字符串传递，`tag_kind` 区分 `track`/`interest` | 接标签中心后，在 upsert 前补一次 `tag_code` 有效性校验 |
| 学院事件 | 真实系统里由「记录变 completed」「签到撤销」两类事件触发 | 事件总线就绪后，把两个事件处理函数分别接到 `complete()` / `revoke()` |

mock 的 `calls` 列表记录每一次 CRM 调用（op + 关键参数），验收与联调时可直接看「到底发了几条」。

## 约定符合性

配置只从环境变量读（`DATABASE_URL`）；金额字段不涉及；仓内无硬编码凭据、无真实企业或个人数据
（示例企业/联系人一律 `c_demo_001` / `ct_demo_001`「李工（虚构）」）；迁移走 Alembic。
