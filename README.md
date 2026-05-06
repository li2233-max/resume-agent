# Resume Agent (R13/R15 Ready)

面试初筛 Agent 的 R15 就绪版本，包含：
- 后端：简历/JD 解析、LangGraph 工作流编排、评分、报告、模型增强与失败降级
- 前端：分析台 + 历史记录页 + 岗位模板页
- 部署：后端 Docker 化 + 前端 Vercel 配置
- 自测：R6 主链路 + R7 页面联动 + R8 后端联调 + R9/R10/R11/R15 工作流脚本

## 1. 本地启动

### 后端

```bash
cd backend
cp .env.template .env
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 前端

```bash
npm install
npm run dev -- --host 127.0.0.1 --port 5173
```

## 2. R15 关键行为

- 主分析接口：`POST /api/v1/analyze`
- 文件分析接口：`POST /api/v1/analyze-file`
- 岗位模板接口：`GET /api/v1/jd/templates`
- 历史详情接口：`GET /api/v1/history/{id}`
- 运行状态接口：`GET /api/v1/runs/{trace_id}`
- 重跑接口：`POST /api/v1/runs/{trace_id}/rerun`
- 人工审核接口：`PATCH /api/v1/history/{id}/review`
- 审核状态：`pending_review`、`approved`、`rejected`、`needs_edit`
- 批量筛选接口：`POST /api/v1/batches`、`GET /api/v1/batches/{batch_id}`
- 批任务能力：一份 JD 对多份简历，聚合进度、排名、失败项和详情回看
- 工作流编排：`LangGraph StateGraph`
- 阶段化编排：`workflow_phases` 将底层节点归并为业务阶段
- 条件分流与失败重试：模型失败会返回 `failure_type`、`retry_count`、`routed_to`
- 可恢复状态：`workflow_runs` 记录 checkpoint、current_node、current_phase、state_snapshot
- 模型成功：`status = scored_model`
- 模型失败自动降级：`status = scored_fallback`
- 规则模式（未开启模型增强）：`status = scored`

前端会展示本次分析的 `workflow_name`、`workflow_steps` 与 `workflow_phases`。`workflow_steps` 用于查看 LangGraph 节点路径，`workflow_phases` 用于查看输入校验、解析标准化、规则分析、模型增强、结果收口这 5 个业务阶段。

R11 在模型增强节点增加失败分类与重试策略：不支持的 provider 会直接路由到规则兜底，临时网络失败会按配置重试后再降级。前端会在降级提示和模型增强阶段中展示失败类型、重试次数和最终路由。

R15 增加运行状态持久化与重跑入口。每次分析完成后会写入 `workflow_runs`，前端可查询当前 checkpoint、节点、阶段和重试次数，也可以基于原始请求重跑并生成新的 trace。

## 3. 重要功能截图（MCP实测）

### 分析台：结构化评分与结果展示

![分析台结果展示](docs/screenshots/r7-analyze-result.png)

### 历史记录：列表回看与详情入口

![历史记录页](docs/screenshots/r7-history-view.png)

### 岗位模板：模板预览与一键回填

![岗位模板页](docs/screenshots/r7-template-view.png)

## 4. 一键自测

```bash
npm run selftest:r6:ui
npm run selftest:r6:upload
npm run selftest:r7
npm run selftest:r8:backend
npm run selftest:r9
npm run selftest:r10
npm run selftest:r11
npm run selftest:r13
npm run selftest:r14
npm run selftest:r15
```

通过标准：
- `selftest:r6:ui` 输出 `pass: true`
- `selftest:r6:upload` 输出 `pass: true`
- `selftest:r7` 输出 `pass: true`
- `selftest:r8:backend` 输出 `pass: true`
- `selftest:r9` 输出 `pass: true`
- `selftest:r10` 输出 `pass: true`
- `selftest:r11` 输出 `pass: true`
- `selftest:r13` 输出 `pass: true`
- `selftest:r14` 输出 `pass: true`
- `selftest:r15` 输出 `pass: true`

R7 页面支持在“历史记录”中点击“查看详情”，将历史分析结果回填到分析台展示。

## 5. R8 部署

### 后端（Docker）

```bash
# 需要先启动 Docker Desktop
docker compose up -d --build backend
docker compose ps
```

后端默认暴露 `http://127.0.0.1:8000`。SQLite 持久化卷为 `backend_data`。

### 前端（Vercel）

1. 将仓库推送到 GitHub。
2. 在 Vercel 连接仓库并导入项目。
3. 在 Vercel 环境变量中配置：
   - `VITE_API_BASE_URL=https://<your-backend-domain>`
4. 在后端 `.env` 里配置跨域：
   - `APP_CORS_ORIGINS=https://<your-frontend>.vercel.app`

本地示例变量见 `.env.example`。

## 6. MCP 实操验证

方案与记录位于：
- `src/方案规划/MCP自测清单.md`
- `src/方案规划/R6-MCP自测记录-2026-04-23.md`
- `src/方案规划/R6-发布验收清单.md`
- `src/方案规划/R8-MCP自测记录-2026-04-23.md`
- `src/方案规划/R8-本地联调验收清单.md`
- `src/方案规划/R8-线上发布实操清单.md`
