/**
 * 纯业务逻辑（不依赖 React / DOM，可直接单测）。
 * AC2：改派 / 取消必须填写原因。
 * AC3：批量改派弹窗显示的数量 = 勾选条数。
 */
import type { InstanceStatus, SopInstance } from '../mock/data';

export interface Filters {
  siteId: string; // '' = 全部
  templateName: string; // '' = 全部
  assignee: string; // '' = 全部
  status: InstanceStatus | ''; // '' = 全部
  overdueOnly: boolean;
}

export const EMPTY_FILTERS: Filters = {
  siteId: '',
  templateName: '',
  assignee: '',
  status: '',
  overdueOnly: false,
};

const ACTIVE: InstanceStatus[] = ['running', 'overdue', 'escalated'];

/** 计数卡 1：进行中实例数（运行中 / 逾期 / 已升级，均未结束）。 */
export function countInProgress(list: SopInstance[]): number {
  return list.filter((i) => ACTIVE.includes(i.status)).length;
}

/** 计数卡 2：逾期待办数（未完成且 overdueDays > 0 的待办条目）。 */
export function countOverdueTodos(list: SopInstance[]): number {
  return list.reduce(
    (n, i) => n + i.todos.filter((t) => t.status === 'pending' && t.overdueDays > 0).length,
    0,
  );
}

/** 计数卡 3：今日升级数（本页运营计数，不是驾驶舱指标）。 */
export function countEscalatedToday(list: SopInstance[]): number {
  return list.filter((i) => i.escalatedToday).length;
}

/** 按筛选条件过滤实例。 */
export function filterInstances(list: SopInstance[], f: Filters): SopInstance[] {
  return list.filter((i) => {
    if (f.siteId && i.site_id !== f.siteId) return false;
    if (f.templateName && i.templateName !== f.templateName) return false;
    if (f.assignee && i.assignee !== f.assignee) return false;
    if (f.status && i.status !== f.status) return false;
    if (f.overdueOnly && !(i.overdueCount > 0 || i.todos.some((t) => t.status === 'pending' && t.overdueDays > 0)))
      return false;
    return true;
  });
}

export interface ReasonCheck {
  ok: boolean;
  message: string;
}

/** AC2：原因必填校验。空白（空格/换行）等同未填。 */
export function validateReason(reason: string | null | undefined): ReasonCheck {
  const v = (reason ?? '').trim();
  if (v.length === 0) return { ok: false, message: '原因不能为空' };
  if (v.length > 200) return { ok: false, message: '原因不能超过 200 字' };
  return { ok: true, message: '' };
}

/**
 * AC3：选区归一化 —— 去重、剔除已不存在的实例。
 * 弹窗里显示的数量一律取本函数返回的数组长度，与勾选条数一致。
 */
export function normalizeSelection(selectedIds: string[], list: SopInstance[]): string[] {
  const alive = new Set(list.map((i) => i.id));
  const seen = new Set<string>();
  const out: string[] = [];
  for (const id of selectedIds) {
    if (!alive.has(id)) continue;
    if (seen.has(id)) continue;
    seen.add(id);
    out.push(id);
  }
  return out;
}

/** 单实例改派：返回新的实例（不改原对象）。 */
export function applyReassign(item: SopInstance, newAssignee: string, reason: string): SopInstance {
  const check = validateReason(reason);
  if (!check.ok) throw new Error(check.message);
  if (!newAssignee) throw new Error('请选择新的执行人');
  return {
    ...item,
    assignee: newAssignee,
    todos: item.todos.map((t) => (t.status === 'pending' ? { ...t, assignee: newAssignee } : t)),
    updated_at: new Date().toISOString(),
  };
}

/** 取消实例：需原因，状态置 cancelled。 */
export function applyCancel(item: SopInstance, reason: string): SopInstance {
  const check = validateReason(reason);
  if (!check.ok) throw new Error(check.message);
  return {
    ...item,
    status: 'cancelled',
    updated_at: new Date().toISOString(),
  };
}

/** 批量改派。 */
export function applyBatchReassign(
  list: SopInstance[],
  selectedIds: string[],
  newAssignee: string,
  reason: string,
): SopInstance[] {
  const check = validateReason(reason);
  if (!check.ok) throw new Error(check.message);
  if (!newAssignee) throw new Error('请选择新的执行人');
  const target = new Set(normalizeSelection(selectedIds, list));
  return list.map((i) => (target.has(i.id) ? applyReassign(i, newAssignee, reason) : i));
}
