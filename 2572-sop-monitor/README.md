# SOP 团队待办与实例监控页（主管视图）

工单：S3-SOP-027 · 模块 SOP 引擎与工作台 · 页面路由 `/sop/monitor`

主管视图：顶部三个计数卡（进行中实例数、逾期待办数、今日升级数，仅作本页运营计数）、五维筛选、实例表格（可展开查看全部待办）、单条/批量改派与取消实例。数据范围按主管所在会所，接口先用 mock。

## 一、技术栈

- React 18 + TypeScript（strict）+ TDesign React
- Vite 5 构建，Vitest 2 + Testing Library 做单元/交互测试
- 业务逻辑全部抽在 `src/logic/rules.ts`（纯函数，不 import React），UI 层只做展示与事件绑定

## 二、运行与测试

```bash
npm install
npm run dev        # http://127.0.0.1:5272
npm run typecheck  # tsc --noEmit，须零错误
npm test           # vitest run，全绿
npm run build      # 类型检查 + 生产构建
```

演示状态（截图用，不改变任何业务逻辑，仅用 URL 参数预置初始界面）：

| URL | 呈现 |
|---|---|
| `/` | 实例列表 |
| `/?demo=detail` | 列表 + 展开第一条的待办详情 |
| `/?demo=batch` | 勾选前 3 条并打开批量改派弹窗 |

## 三、AC 对照（逐条）

| AC | 判据载体 | 实测 |
|---|---|---|
| **AC1** 实例列表 / 展开详情 / 批量改派弹窗各有截图 | `docs/screenshots/` 三张 PNG | `01_list.png` / `02_detail_expanded.png` / `03_batch_dialog.png`，均由本页真实渲染截取（见 `docs/SCREENSHOTS.md`） |
| **AC2** 改派与取消未填原因时无法提交 | 单元测试 | `src/__tests__/all.test.tsx` →「AC2 原因必填校验」：逻辑层 `validateReason` / `applyReassign` / `applyCancel` 在空、纯空白、null 下拒绝；UI 层「确定改派 / 确定取消」按钮未填原因时为 disabled |
| **AC3** 批量改派弹窗显示的数量 = 勾选条数 | 单元测试 | 同文件「AC3 批量改派数量」：勾选 3 条后弹窗 `batch-count` = 3，且与工具栏已选数一致；`normalizeSelection` 去重并剔除已不存在项 |

## 四、实现要点

- **计数卡**：`countInProgress`（running/overdue/escalated）、`countOverdueTodos`（未完成且 `overdueDays>0` 的待办条目数）、`countEscalatedToday`（`escalatedToday` 实例数）。三者在 `src/logic/rules.ts`，可直接单测。
- **筛选**：会所 / 模板 / 执行人 / 状态 / 是否逾期，全部走 `filterInstances` 纯函数。
- **展开详情**：TDesign Table 的 `expandedRow` 渲染该实例全部待办（标题、执行人、状态、逾期天数）。
- **改派 / 取消**：原因 `validateReason` 前置校验（trim 后为空即非法），UI 按钮 disabled + 逻辑层 throw 双保险；改派会同步更新该实例下未完成待办的执行人。
- **批量改派**：弹窗数量取 `normalizeSelection(selectedRowKeys, list).length`，保证「弹窗数字 = 勾选条数」（去重、剔除已被删除/刷新的行）。

## 五、对接点（本单依赖接口处先用 mock，后续替换）

`src/mock/api.ts` 的函数签名即为预期的真实接口契约，替换时改函数体为 `fetch` 即可，页面无需改动：

| mock 函数 | 预期后端接口 | 说明 |
|---|---|---|
| `fetchMeta()` | `GET /api/sop/meta` | 会所、模板、执行人字典 |
| `fetchInstances(filters)` | `GET /api/sop/monitor/instances` | 主管视图实例列表，数据范围按会所 |
| `reassign(id, to, reason)` | `POST /api/sop/instances/{id}/reassign` | reason 必填 |
| `batchReassign(ids, to, reason)` | `POST /api/sop/instances/batch-reassign` | reason 必填 |
| `cancelInstance(id, reason)` | `POST /api/sop/instances/{id}/cancel` | reason 必填 |

依赖工单 **S2-WB（工作台前端框架）**：本单在其壳内挂载路由 `/sop/monitor`，壳未就绪时以本页独立入口运行。

## 六、边界（如实写明）

- 数据全部为虚构测试数据，不含任何真实企业/个人信息；页面不出现客户名称。
- 计数卡仅作本页运营计数，不作为驾驶舱指标（按工单说明）。
- 接口为前端 mock（内存态，刷新重置），未接真实后端；真实数据范围（主管所在会所）由后端按 token 内 site_id 过滤，本页 mock 以 `site_id` 字段演示。
- 不含性能压测与移动端适配实测。
