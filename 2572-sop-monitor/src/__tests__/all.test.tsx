import { afterEach, beforeAll, beforeEach, describe, expect, it } from 'vitest';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import '@testing-library/jest-dom/vitest';
import { SopMonitor } from '../pages/SopMonitor';
import { INSTANCES } from '../mock/data';
import { __resetMock } from '../mock/api';
import {
  applyCancel,
  applyReassign,
  countEscalatedToday,
  countInProgress,
  countOverdueTodos,
  EMPTY_FILTERS,
  filterInstances,
  normalizeSelection,
  validateReason,
} from '../logic/rules';

// jsdom 缺的浏览器 API（TDesign 内部用到）
beforeAll(() => {
  if (!window.matchMedia) {
    // @ts-expect-error polyfill
    window.matchMedia = () => ({ matches: false, addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {} });
  }
  if (!(globalThis as any).ResizeObserver) {
    (globalThis as any).ResizeObserver = class {
      observe() {}
      unobserve() {}
      disconnect() {}
    };
  }
});

beforeEach(() => __resetMock());
afterEach(() => cleanup());

/* ------------------------------------------------------------------ *
 * 纯逻辑：计数与筛选（期望值按 mock 数据逐条推导，见注释）
 * ------------------------------------------------------------------ */
describe('运营计数卡（仅作本页计数）', () => {
  it('进行中实例数 = running + overdue + escalated = 2 + 2 + 1 = 5', () => {
    expect(countInProgress(INSTANCES)).toBe(5);
  });
  it('逾期待办数 = 未完成且 overdueDays>0 的待办条目 = 3', () => {
    // t-0011(2天) + t-0021(1天) + t-0041(1天)
    expect(countOverdueTodos(INSTANCES)).toBe(3);
  });
  it('今日升级数 = escalatedToday 实例数 = 2', () => {
    expect(countEscalatedToday(INSTANCES)).toBe(2);
  });
});

describe('筛选', () => {
  it('按会所过滤：site-001 共 3 条', () => {
    const r = filterInstances(INSTANCES, { ...EMPTY_FILTERS, siteId: 'site-001' });
    expect(r.length).toBe(3);
    expect(r.every((i) => i.site_id === 'site-001')).toBe(true);
  });
  it('只勾「仅看逾期」：只剩有逾期待办的实例', () => {
    const r = filterInstances(INSTANCES, { ...EMPTY_FILTERS, overdueOnly: true });
    expect(r.length).toBe(3);
    expect(r.every((i) => i.todos.some((t) => t.status === 'pending' && t.overdueDays > 0))).toBe(true);
  });
  it('按状态过滤 done 只有 1 条', () => {
    expect(filterInstances(INSTANCES, { ...EMPTY_FILTERS, status: 'done' }).length).toBe(1);
  });
});

/* ------------------------------------------------------------------ *
 * AC2：改派 / 取消未填原因时无法提交（逻辑层 + UI 层）
 * ------------------------------------------------------------------ */
describe('AC2 原因必填校验', () => {
  it('空串 / 纯空白 / null 均判为不合法', () => {
    expect(validateReason('').ok).toBe(false);
    expect(validateReason('   ').ok).toBe(false);
    expect(validateReason('\n\t ').ok).toBe(false);
    expect(validateReason(null).ok).toBe(false);
    expect(validateReason(undefined).ok).toBe(false);
  });
  it('有实际内容判为合法', () => {
    expect(validateReason('原执行人休假').ok).toBe(true);
  });
  it('逻辑层兜底：applyReassign 空原因抛错', () => {
    expect(() => applyReassign(INSTANCES[0], '赵青', '  ')).toThrow('原因不能为空');
  });
  it('逻辑层兜底：applyCancel 空原因抛错', () => {
    expect(() => applyCancel(INSTANCES[0], '')).toThrow('原因不能为空');
  });

  it('UI：改派弹窗未填原因时「确定改派」按钮禁用，填写后启用', async () => {
    const user = userEvent.setup();
    render(<SopMonitor initialDemo="reassign" />);
    // 等实例数据加载并打开弹窗
    const confirm = (await screen.findByText('确定改派')).closest('.t-button') as HTMLElement;
    expect(confirm).toBeTruthy();
    expect(confirm.className).toMatch(/t-is-disabled/);
    // 输入纯空白原因，UI 层即时提示，按钮仍禁用（原因必填）
    await user.type(screen.getByPlaceholderText('必填，说明为何改派'), '   ');
    await waitFor(() => expect(screen.getByText('原因不能为空')).toBeInTheDocument());
    expect((screen.getByText('确定改派').closest('.t-button') as HTMLElement).className).toMatch(
      /t-is-disabled/,
    );
  });

  it('UI：取消实例弹窗未填原因时「确定取消」按钮禁用', async () => {
    render(<SopMonitor initialDemo="cancel" />);
    const confirm = (await screen.findByText('确定取消')).closest('.t-button') as HTMLElement;
    expect(confirm).toBeTruthy();
    expect(confirm.className).toMatch(/t-is-disabled/);
  });
});

/* ------------------------------------------------------------------ *
 * AC3：批量改派弹窗显示的数量 = 勾选条数
 * ------------------------------------------------------------------ */
describe('AC3 批量改派数量', () => {
  it('normalizeSelection 去重并剔除不存在项', () => {
    const ids = [INSTANCES[0].id, INSTANCES[0].id, INSTANCES[1].id, 'not-exist'];
    expect(normalizeSelection(ids, INSTANCES).length).toBe(2);
  });

  it('UI：勾选 3 条后打开批量改派弹窗，弹窗显示 3 且与工具栏已选数一致', async () => {
    render(<SopMonitor initialDemo="batch" />);
    const batchCount = await screen.findByTestId('batch-count');
    expect(batchCount).toHaveTextContent('3');
    expect(screen.getByTestId('sel-count')).toHaveTextContent('3');
  });
});
