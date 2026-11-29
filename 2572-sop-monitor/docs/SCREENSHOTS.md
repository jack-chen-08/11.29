# 截图清单（AC1 取证）

全部由本页**真实渲染**截取：起 `npm run dev`（Vite 5）后，用 headless Chromium 131 按 `scripts/shoot.sh <url> <out.png> 1440 900` 出图，未做任何后期合成。`?demo=` 仅用于预置初始界面，不改变任何业务逻辑。

| 文件 | 对应 AC | URL | 尺寸 | 内容 |
|---|---|---|---|---|
| `01_list.png` | AC1 实例列表 | `http://127.0.0.1:5272/` | 1440×900 | 三个计数卡（进行中 5 / 逾期 3 / 今日升级 2）、五维筛选栏、6 行实例表格（模板与版本、业务对象、当前步骤、进度、逾期数、开始时间、执行人、状态） |
| `02_detail_expanded.png` | AC1 展开详情 | `http://127.0.0.1:5272/?demo=detail` | 1440×900 | 首行实例展开「全部待办（3）」：核对营业执照编号（待处理，逾期 2 天）、补充联系人手机号（待处理）、初核通过（已完成） |
| `03_batch_dialog.png` | AC1 批量改派弹窗 | `http://127.0.0.1:5272/?demo=batch` | 1440×900 | 已勾选 3 条，批量改派弹窗正文「已选 3 个实例，将统一改派给新执行人」，含新执行人下拉与改派原因输入，底部「取消 / 确定批量改派」 |

## 复现

```bash
npm install
npm run dev          # 另开终端
bash scripts/shoot.sh "http://127.0.0.1:5272/" docs/screenshots/01_list.png 1440 900
bash scripts/shoot.sh "http://127.0.0.1:5272/?demo=detail" docs/screenshots/02_detail_expanded.png 1440 900
bash scripts/shoot.sh "http://127.0.0.1:5272/?demo=batch" docs/screenshots/03_batch_dialog.png 1440 900
```

## 视觉复核结论（逐张过视觉模型）

- `01_list.png`：6 行 8 列对齐，无列错位、文字重叠、被裁切；无中文乱码或方块字；筛选栏会所/模板/执行人/状态/仅看逾期齐全。
- `02_detail_expanded.png`：首行确实展开「全部待办（3）」，三条待办文字清晰，逾期 2 天标红，无重叠/裁切。
- `03_batch_dialog.png`：弹窗正常渲染，标题「批量改派」、正文数字 3 与勾选条数一致、按钮「取消 / 确定批量改派」，无乱码。
