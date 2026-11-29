/**
 * 前端 mock 接口层（依赖 S3-SOP 实例/待办相关后端接口，本单先用 mock，见 README「对接点」）。
 * 所有函数签名与真实接口一致：异步、返回不可变副本，便于后续替换为 fetch。
 */
import { ASSIGNEES, INSTANCES, SITES, TEMPLATES, type SopInstance } from './data';
import {
  applyBatchReassign,
  applyCancel,
  applyReassign,
  filterInstances,
  normalizeSelection,
  type Filters,
} from '../logic/rules';

let DB: SopInstance[] = clone(INSTANCES);

function clone<T>(v: T): T {
  return JSON.parse(JSON.stringify(v)) as T;
}

function delay(ms = 20): Promise<void> {
  return new Promise((r) => setTimeout(r, ms));
}

export interface Meta {
  sites: { id: string; name: string }[];
  templates: string[];
  assignees: string[];
}

export async function fetchMeta(): Promise<Meta> {
  await delay();
  return { sites: SITES, templates: TEMPLATES, assignees: ASSIGNEES };
}

/** GET /api/sop/monitor/instances —— 主管视图实例列表。 */
export async function fetchInstances(filters: Filters): Promise<SopInstance[]> {
  await delay();
  return clone(filterInstances(DB, filters));
}

/** POST /api/sop/instances/{id}/reassign */
export async function reassign(id: string, newAssignee: string, reason: string): Promise<SopInstance> {
  await delay();
  const idx = DB.findIndex((i) => i.id === id);
  if (idx < 0) throw new Error('实例不存在');
  DB[idx] = applyReassign(DB[idx], newAssignee, reason);
  return clone(DB[idx]);
}

/** POST /api/sop/instances/batch-reassign */
export async function batchReassign(
  ids: string[],
  newAssignee: string,
  reason: string,
): Promise<number> {
  await delay();
  const target = normalizeSelection(ids, DB);
  DB = applyBatchReassign(DB, target, newAssignee, reason);
  return target.length;
}

/** POST /api/sop/instances/{id}/cancel */
export async function cancelInstance(id: string, reason: string): Promise<SopInstance> {
  await delay();
  const idx = DB.findIndex((i) => i.id === id);
  if (idx < 0) throw new Error('实例不存在');
  DB[idx] = applyCancel(DB[idx], reason);
  return clone(DB[idx]);
}

/** 仅测试用：重置 mock 内存态。 */
export function __resetMock(): void {
  DB = clone(INSTANCES);
}
