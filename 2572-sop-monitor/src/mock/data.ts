/**
 * 虚构测试数据（不含任何真实企业/个人信息）。
 * 数据结构对齐项目统一约定：id / org_id / site_id / created_at / created_by / updated_at / deleted_at。
 * 本页只读，软删除字段仅作占位。
 */

export type InstanceStatus = 'running' | 'overdue' | 'escalated' | 'done' | 'cancelled';

export interface Todo {
  id: string;
  title: string;
  assignee: string;
  overdueDays: number; // >0 表示已逾期
  status: 'pending' | 'done';
}

export interface SopInstance {
  id: string;
  org_id: string;
  site_id: string;
  siteName: string;
  templateName: string;
  templateVersion: string;
  bizObject: string;
  currentStep: string;
  progress: number; // 0-100
  overdueCount: number;
  startedAt: string; // ISO 8601
  assignee: string;
  status: InstanceStatus;
  escalatedToday: boolean;
  todos: Todo[];
  created_at: string;
  created_by: string;
  updated_at: string;
  deleted_at: string | null;
}

export interface Site {
  id: string;
  name: string;
}

export const ORG_ID = 'org-0001';

export const SITES: Site[] = [
  { id: 'site-001', name: '星河会所' },
  { id: 'site-002', name: '云杉会所' },
];

export const TEMPLATES = ['会员入会审核', '合同用印审批', '场地巡检', '会员投诉处理'];
export const ASSIGNEES = ['陈默', '林一舟', '赵青'];

const T = (s: string): string => new Date(s).toISOString();

export const INSTANCES: SopInstance[] = [
  {
    id: '11111111-1111-4111-8111-000000000001',
    org_id: ORG_ID,
    site_id: 'site-001',
    siteName: '星河会所',
    templateName: '会员入会审核',
    templateVersion: 'v3',
    bizObject: '申请单 M-2026-0087',
    currentStep: '资料复核',
    progress: 40,
    overdueCount: 2,
    startedAt: T('2026-11-26T09:12:00+08:00'),
    assignee: '陈默',
    status: 'overdue',
    escalatedToday: true,
    todos: [
      { id: 't-0011', title: '核对营业执照编号', assignee: '陈默', overdueDays: 2, status: 'pending' },
      { id: 't-0012', title: '补充联系人手机号', assignee: '陈默', overdueDays: 0, status: 'pending' },
      { id: 't-0013', title: '初核通过', assignee: '陈默', overdueDays: 0, status: 'done' },
    ],
    created_at: T('2026-11-26T09:10:00+08:00'),
    created_by: 'u-1001',
    updated_at: T('2026-11-29T18:00:00+08:00'),
    deleted_at: null,
  },
  {
    id: '11111111-1111-4111-8111-000000000002',
    org_id: ORG_ID,
    site_id: 'site-001',
    siteName: '星河会所',
    templateName: '合同用印审批',
    templateVersion: 'v1',
    bizObject: '合同 C-2026-0312',
    currentStep: '法务审核',
    progress: 60,
    overdueCount: 1,
    startedAt: T('2026-11-27T14:00:00+08:00'),
    assignee: '林一舟',
    status: 'overdue',
    escalatedToday: false,
    todos: [
      { id: 't-0021', title: '条款风险标注', assignee: '林一舟', overdueDays: 1, status: 'pending' },
      { id: 't-0022', title: '用印申请', assignee: '林一舟', overdueDays: 0, status: 'pending' },
    ],
    created_at: T('2026-11-27T13:58:00+08:00'),
    created_by: 'u-1002',
    updated_at: T('2026-11-29T20:15:00+08:00'),
    deleted_at: null,
  },
  {
    id: '11111111-1111-4111-8111-000000000003',
    org_id: ORG_ID,
    site_id: 'site-002',
    siteName: '云杉会所',
    templateName: '场地巡检',
    templateVersion: 'v2',
    bizObject: '巡检任务 I-2026-0912',
    currentStep: '现场拍照',
    progress: 25,
    overdueCount: 0,
    startedAt: T('2026-11-29T08:30:00+08:00'),
    assignee: '赵青',
    status: 'running',
    escalatedToday: false,
    todos: [
      { id: 't-0031', title: '一层大厅拍照', assignee: '赵青', overdueDays: 0, status: 'done' },
      { id: 't-0032', title: '二层会议区拍照', assignee: '赵青', overdueDays: 0, status: 'pending' },
    ],
    created_at: T('2026-11-29T08:28:00+08:00'),
    created_by: 'u-1003',
    updated_at: T('2026-11-29T10:00:00+08:00'),
    deleted_at: null,
  },
  {
    id: '11111111-1111-4111-8111-000000000004',
    org_id: ORG_ID,
    site_id: 'site-002',
    siteName: '云杉会所',
    templateName: '会员投诉处理',
    templateVersion: 'v1',
    bizObject: '投诉单 K-2026-0044',
    currentStep: '主管确认',
    progress: 80,
    overdueCount: 1,
    startedAt: T('2026-11-28T11:20:00+08:00'),
    assignee: '赵青',
    status: 'escalated',
    escalatedToday: true,
    todos: [
      { id: 't-0041', title: '回访会员', assignee: '赵青', overdueDays: 1, status: 'pending' },
      { id: 't-0042', title: '填写处理结论', assignee: '赵青', overdueDays: 0, status: 'done' },
    ],
    created_at: T('2026-11-28T11:18:00+08:00'),
    created_by: 'u-1004',
    updated_at: T('2026-11-30T09:05:00+08:00'),
    deleted_at: null,
  },
  {
    id: '11111111-1111-4111-8111-000000000005',
    org_id: ORG_ID,
    site_id: 'site-001',
    siteName: '星河会所',
    templateName: '会员入会审核',
    templateVersion: 'v3',
    bizObject: '申请单 M-2026-0091',
    currentStep: '终审',
    progress: 90,
    overdueCount: 0,
    startedAt: T('2026-11-29T15:40:00+08:00'),
    assignee: '陈默',
    status: 'running',
    escalatedToday: false,
    todos: [
      { id: 't-0051', title: '终审确认', assignee: '陈默', overdueDays: 0, status: 'pending' },
    ],
    created_at: T('2026-11-29T15:38:00+08:00'),
    created_by: 'u-1005',
    updated_at: T('2026-11-30T09:30:00+08:00'),
    deleted_at: null,
  },
  {
    id: '11111111-1111-4111-8111-000000000006',
    org_id: ORG_ID,
    site_id: 'site-002',
    siteName: '云杉会所',
    templateName: '合同用印审批',
    templateVersion: 'v1',
    bizObject: '合同 C-2026-0318',
    currentStep: '归档',
    progress: 100,
    overdueCount: 0,
    startedAt: T('2026-11-25T09:00:00+08:00'),
    assignee: '林一舟',
    status: 'done',
    escalatedToday: false,
    todos: [
      { id: 't-0061', title: '归档扫描', assignee: '林一舟', overdueDays: 0, status: 'done' },
    ],
    created_at: T('2026-11-25T08:58:00+08:00'),
    created_by: 'u-1006',
    updated_at: T('2026-11-27T16:40:00+08:00'),
    deleted_at: null,
  },
];
