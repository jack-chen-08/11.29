import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Button,
  Checkbox,
  Dialog,
  Input,
  Select,
  Space,
  Table,
  Tag,
} from 'tdesign-react';
import type { InstanceStatus, SopInstance } from '../mock/data';
import {
  countEscalatedToday,
  countInProgress,
  countOverdueTodos,
  EMPTY_FILTERS,
  normalizeSelection,
  validateReason,
  type Filters,
} from '../logic/rules';
import * as api from '../mock/api';

const STATUS_META: Record<InstanceStatus, { label: string; theme: 'primary' | 'success' | 'warning' | 'danger' | 'default' }> = {
  running: { label: '进行中', theme: 'primary' },
  overdue: { label: '已逾期', theme: 'danger' },
  escalated: { label: '已升级', theme: 'warning' },
  done: { label: '已完成', theme: 'success' },
  cancelled: { label: '已取消', theme: 'default' },
};

function fmtTime(iso: string): string {
  const d = new Date(iso);
  const p = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

export interface SopMonitorProps {
  /** 截图/演示用：直接打开某个弹窗或展开某行，不改变任何业务逻辑。 */
  initialDemo?: 'detail' | 'batch' | 'reassign' | 'cancel';
}

export function SopMonitor({ initialDemo }: SopMonitorProps): React.ReactElement {
  const [all, setAll] = useState<SopInstance[]>([]);
  const [filters, setFilters] = useState<Filters>(EMPTY_FILTERS);
  const [meta, setMeta] = useState<api.Meta>({ sites: [], templates: [], assignees: [] });
  const [selectedKeys, setSelectedKeys] = useState<string[]>([]);
  const [expandedKeys, setExpandedKeys] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);

  // 改派弹窗
  const [reassignOpen, setReassignOpen] = useState(false);
  const [reassignTarget, setReassignTarget] = useState<SopInstance | null>(null);
  const [reassignTo, setReassignTo] = useState('');
  const [reassignReason, setReassignReason] = useState('');

  // 批量改派弹窗
  const [batchOpen, setBatchOpen] = useState(false);
  const [batchTo, setBatchTo] = useState('');
  const [batchReason, setBatchReason] = useState('');

  // 取消实例弹窗
  const [cancelOpen, setCancelOpen] = useState(false);
  const [cancelTarget, setCancelTarget] = useState<SopInstance | null>(null);
  const [cancelReason, setCancelReason] = useState('');

  const reload = useCallback(async (f: Filters) => {
    const rows = await api.fetchInstances(f);
    setAll(rows);
    return rows;
  }, []);

  useEffect(() => {
    void (async () => {
      const m = await api.fetchMeta();
      setMeta(m);
      const rows = await api.fetchInstances(EMPTY_FILTERS);
      setAll(rows);
      setLoading(false);
    })();
  }, []);

  // 演示状态：仅在 ?demo= 时生效
  const demo = initialDemo ?? (new URLSearchParams(window.location.search).get('demo') as SopMonitorProps['initialDemo'] | null);
  useEffect(() => {
    if (!demo || all.length === 0) return;
    if (demo === 'detail') {
      setExpandedKeys([all[0].id]);
    } else if (demo === 'batch') {
      const pick = all.slice(0, 3).map((i) => i.id);
      setSelectedKeys(pick);
      setBatchOpen(true);
    } else if (demo === 'reassign') {
      setReassignTarget(all[0]);
      setReassignOpen(true);
    } else if (demo === 'cancel') {
      setCancelTarget(all[0]);
      setCancelOpen(true);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [demo, all.length]);

  const stats = useMemo(
    () => ({
      inProgress: countInProgress(all),
      overdueTodos: countOverdueTodos(all),
      escalatedToday: countEscalatedToday(all),
    }),
    [all],
  );

  const selectedRows = useMemo(
    () => all.filter((i) => selectedKeys.includes(i.id)),
    [all, selectedKeys],
  );

  /** AC3：弹窗数量 = 勾选条数（去重且剔除不存在项后的长度）。 */
  const batchCount = useMemo(() => normalizeSelection(selectedKeys, all).length, [selectedKeys, all]);

  const reassignCheck = validateReason(reassignReason);
  const batchCheck = validateReason(batchReason);
  const cancelCheck = validateReason(cancelReason);

  const onFilterChange = async (patch: Partial<Filters>) => {
    const next = { ...filters, ...patch };
    setFilters(next);
    await reload(next);
  };

  const openReassign = () => {
    if (selectedRows.length !== 1) return;
    setReassignTarget(selectedRows[0]);
    setReassignTo('');
    setReassignReason('');
    setReassignOpen(true);
  };

  const openCancel = () => {
    if (selectedRows.length !== 1) return;
    setCancelTarget(selectedRows[0]);
    setCancelReason('');
    setCancelOpen(true);
  };

  const doReassign = async () => {
    if (!reassignTarget || !reassignCheck.ok || !reassignTo) return;
    await api.reassign(reassignTarget.id, reassignTo, reassignReason);
    setReassignOpen(false);
    setSelectedKeys([]);
    await reload(filters);
  };

  const doBatch = async () => {
    if (!batchCheck.ok || !batchTo) return;
    await api.batchReassign(selectedKeys, batchTo, batchReason);
    setBatchOpen(false);
    setSelectedKeys([]);
    await reload(filters);
  };

  const doCancel = async () => {
    if (!cancelTarget || !cancelCheck.ok) return;
    await api.cancelInstance(cancelTarget.id, cancelReason);
    setCancelOpen(false);
    setSelectedKeys([]);
    await reload(filters);
  };

  const columns = [
    {
      colKey: 'template',
      title: '模板与版本',
      width: 170,
      cell: ({ row }: { row: SopInstance }) => (
        <span>
          {row.templateName} <span style={{ color: '#5e6d82' }}>{row.templateVersion}</span>
        </span>
      ),
    },
    { colKey: 'bizObject', title: '业务对象', width: 170 },
    { colKey: 'currentStep', title: '当前步骤', width: 120 },
    {
      colKey: 'progress',
      title: '进度',
      width: 90,
      cell: ({ row }: { row: SopInstance }) => `${row.progress}%`,
    },
    {
      colKey: 'overdueCount',
      title: '逾期数',
      width: 90,
      cell: ({ row }: { row: SopInstance }) =>
        row.overdueCount > 0 ? <span style={{ color: '#d54941', fontWeight: 600 }}>{row.overdueCount}</span> : '0',
    },
    {
      colKey: 'startedAt',
      title: '开始时间',
      width: 150,
      cell: ({ row }: { row: SopInstance }) => fmtTime(row.startedAt),
    },
    { colKey: 'assignee', title: '执行人', width: 100 },
    {
      colKey: 'status',
      title: '状态',
      width: 100,
      cell: ({ row }: { row: SopInstance }) => {
        const m = STATUS_META[row.status];
        return <Tag theme={m.theme} variant="light">{m.label}</Tag>;
      },
    },
  ];

  const expandedRow = ({ row }: { row: SopInstance }) => (
    <div className="todo-list" data-testid="todo-list">
      <div style={{ fontWeight: 600, marginBottom: 4 }}>全部待办（{row.todos.length}）</div>
      {row.todos.map((t) => (
        <div className="todo-item" key={t.id}>
          <span style={{ minWidth: 180 }}>{t.title}</span>
          <span>执行人：{t.assignee}</span>
          <span>{t.status === 'done' ? '已完成' : '待处理'}</span>
          {t.status === 'pending' && t.overdueDays > 0 ? (
            <span className="overdue">逾期 {t.overdueDays} 天</span>
          ) : (
            <span />
          )}
        </div>
      ))}
    </div>
  );

  const siteOpts = [{ label: '全部会所', value: '' }, ...meta.sites.map((s) => ({ label: s.name, value: s.id }))];
  const tplOpts = [{ label: '全部模板', value: '' }, ...meta.templates.map((t) => ({ label: t, value: t }))];
  const asgOpts = [{ label: '全部执行人', value: '' }, ...meta.assignees.map((a) => ({ label: a, value: a }))];
  const statusOpts = [
    { label: '全部状态', value: '' },
    { label: '进行中', value: 'running' },
    { label: '已逾期', value: 'overdue' },
    { label: '已升级', value: 'escalated' },
    { label: '已完成', value: 'done' },
    { label: '已取消', value: 'cancelled' },
  ];
  const personOpts = meta.assignees.map((a) => ({ label: a, value: a }));

  return (
    <div className="sop-page">
      <div className="sop-header">
        <div>
          <div className="sop-title">SOP 团队待办与实例监控</div>
          <div className="sop-subtitle">主管视图 · 数据范围按主管所在会所 · 本页计数仅作运营参考</div>
        </div>
      </div>

      <div className="stat-cards">
        <div className="stat-card">
          <div className="stat-label">进行中实例数</div>
          <div className="stat-value" data-testid="stat-in-progress">{stats.inProgress}</div>
        </div>
        <div className="stat-card warn">
          <div className="stat-label">逾期待办数</div>
          <div className="stat-value" data-testid="stat-overdue">{stats.overdueTodos}</div>
        </div>
        <div className="stat-card danger">
          <div className="stat-label">今日升级数</div>
          <div className="stat-value" data-testid="stat-escalated">{stats.escalatedToday}</div>
        </div>
      </div>

      <div className="filters">
        <div className="filter-item">
          <span>会所</span>
          <Select
            value={filters.siteId}
            options={siteOpts}
            onChange={(v) => void onFilterChange({ siteId: String(v) })}
            style={{ width: 140 }}
          />
        </div>
        <div className="filter-item">
          <span>模板</span>
          <Select
            value={filters.templateName}
            options={tplOpts}
            onChange={(v) => void onFilterChange({ templateName: String(v) })}
            style={{ width: 160 }}
          />
        </div>
        <div className="filter-item">
          <span>执行人</span>
          <Select
            value={filters.assignee}
            options={asgOpts}
            onChange={(v) => void onFilterChange({ assignee: String(v) })}
            style={{ width: 140 }}
          />
        </div>
        <div className="filter-item">
          <span>状态</span>
          <Select
            value={filters.status}
            options={statusOpts}
            onChange={(v) => void onFilterChange({ status: String(v) as Filters['status'] })}
            style={{ width: 130 }}
          />
        </div>
        <div className="filter-item">
          <Checkbox
            checked={filters.overdueOnly}
            onChange={(c) => void onFilterChange({ overdueOnly: Boolean(c) })}
          >
            仅看逾期
          </Checkbox>
        </div>
      </div>

      <div className="table-wrap">
        <div className="toolbar">
          <Space size={8}>
            <Button
              theme="primary"
              variant="outline"
              disabled={selectedRows.length !== 1}
              onClick={openReassign}
            >
              改派
            </Button>
            <Button
              theme="primary"
              variant="outline"
              disabled={selectedKeys.length === 0}
              onClick={() => {
                setBatchTo('');
                setBatchReason('');
                setBatchOpen(true);
              }}
            >
              批量改派
            </Button>
            <Button
              theme="danger"
              variant="outline"
              disabled={selectedRows.length !== 1}
              onClick={openCancel}
            >
              取消实例
            </Button>
          </Space>
          <span className="sel-hint">
            已选 <b data-testid="sel-count">{selectedKeys.length}</b> 条
          </span>
        </div>

        <Table
          rowKey="id"
          data={all}
          columns={columns}
          loading={loading}
          selectedRowKeys={selectedKeys}
          onSelectChange={(keys) => setSelectedKeys(keys as string[])}
          expandedRow={expandedRow}
          expandedRowKeys={expandedKeys}
          onExpandChange={(keys) => setExpandedKeys(keys as string[])}
        />
      </div>

      {/* 改派弹窗 */}
      <Dialog
        visible={reassignOpen}
        header="改派实例"
        width={520}
        onClose={() => setReassignOpen(false)}
        onConfirm={doReassign}
        confirmBtn={{ content: '确定改派', disabled: !reassignCheck.ok || !reassignTo }}
      >
        <div className="dialog-hint">
          实例：{reassignTarget ? `${reassignTarget.templateName} · ${reassignTarget.bizObject}` : '-'}
        </div>
        <div className="reason-label">
          新执行人<span className="req">*</span>
        </div>
        <Select
          value={reassignTo}
          options={personOpts}
          placeholder="请选择新执行人"
          onChange={(v) => setReassignTo(String(v))}
          style={{ width: '100%', marginBottom: 12 }}
        />
        <div className="reason-label">
          改派原因<span className="req">*</span>
        </div>
        <Input
          value={reassignReason}
          placeholder="必填，说明为何改派"
          onChange={(v) => setReassignReason(String(v))}
        />
        {!reassignCheck.ok && reassignReason.length > 0 ? (
          <div style={{ color: '#d54941', fontSize: 12, marginTop: 6 }}>{reassignCheck.message}</div>
        ) : null}
      </Dialog>

      {/* 批量改派弹窗 */}
      <Dialog
        visible={batchOpen}
        header="批量改派"
        width={560}
        onClose={() => setBatchOpen(false)}
        onConfirm={doBatch}
        confirmBtn={{ content: '确定批量改派', disabled: !batchCheck.ok || !batchTo }}
      >
        <div className="dialog-hint">
          已选 <span className="dialog-count" data-testid="batch-count">{batchCount}</span> 个实例，将统一改派给新执行人
        </div>
        <div className="reason-label">
          新执行人<span className="req">*</span>
        </div>
        <Select
          value={batchTo}
          options={personOpts}
          placeholder="请选择新执行人"
          onChange={(v) => setBatchTo(String(v))}
          style={{ width: '100%', marginBottom: 12 }}
        />
        <div className="reason-label">
          改派原因<span className="req">*</span>
        </div>
        <Input
          value={batchReason}
          placeholder="必填，说明批量改派原因"
          onChange={(v) => setBatchReason(String(v))}
        />
        {!batchCheck.ok && batchReason.length > 0 ? (
          <div style={{ color: '#d54941', fontSize: 12, marginTop: 6 }}>{batchCheck.message}</div>
        ) : null}
      </Dialog>

      {/* 取消实例弹窗 */}
      <Dialog
        visible={cancelOpen}
        header="取消实例"
        width={520}
        onClose={() => setCancelOpen(false)}
        onConfirm={doCancel}
        confirmBtn={{ content: '确定取消', theme: 'danger', disabled: !cancelCheck.ok }}
      >
        <div className="dialog-hint">
          实例：{cancelTarget ? `${cancelTarget.templateName} · ${cancelTarget.bizObject}` : '-'}
        </div>
        <div className="reason-label">
          取消原因<span className="req">*</span>
        </div>
        <Input
          value={cancelReason}
          placeholder="必填，说明取消原因"
          onChange={(v) => setCancelReason(String(v))}
        />
        {!cancelCheck.ok && cancelReason.length > 0 ? (
          <div style={{ color: '#d54941', fontSize: 12, marginTop: 6 }}>{cancelCheck.message}</div>
        ) : null}
      </Dialog>
    </div>
  );
}
