# Resume Agent Backend (R15 Ready)

## 功能

- FastAPI 服务与统一错误封装
- 简历解析：文本 + 文件（txt/docx/pdf）
- JD 解析
- LangGraph 工作流编排（主分析链路 + R10 阶段化视图）
- 工作流运行状态持久化与 trace 重跑
- 评分引擎（技能/经验/相关性/学历）
- 报告生成与合规护栏
- 模型增强（DeepSeek / Ollama）、失败分类、重试与自动降级
- 历史记录增强（候选人、岗位、分数、trace）
- 岗位模板接口（内置模板）
- Docker 容器化部署

## 本地运行

```bash
cd backend
cp .env.template .env
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

## 模型增强配置

`.env` 示例：

```env
MODEL_ENHANCED=true
MODEL_PROVIDER=deepseek
DEEPSEEK_API_KEY=
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-chat
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=gemma3:4b
MODEL_RETRY_MAX=2
MODEL_RETRY_BACKOFF_MS=150
APP_CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
```

部署到 Vercel 时，建议将 `APP_CORS_ORIGINS` 追加前端线上域名：

```env
APP_CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173,https://your-frontend.vercel.app
```

## Docker 运行

在仓库根目录执行：

```bash
docker compose up -d --build backend
docker compose ps
```

停止：

```bash
docker compose down
```

## 返回状态约定（R15）

- `scored_model`：模型增强成功
- `scored_fallback`：模型增强失败，已降级规则引擎
- `scored`：未开启模型增强，规则引擎结果

分析响应额外包含：

- `workflow_name`
- `workflow_steps`
- `workflow_phases`
- `failure_type`
- `retry_count`
- `routed_to`

运行状态接口额外返回：

- `trace_id`
- `source_trace_id`
- `checkpoint`
- `current_node`
- `current_phase`
- `last_error`

## 主要接口

- `GET /health`
- `POST /api/v1/analyze`
- `POST /api/v1/analyze-file`
- `GET /api/v1/history`
- `GET /api/v1/history/{id}`
- `GET /api/v1/runs/{trace_id}`
- `POST /api/v1/runs/{trace_id}/rerun`
- `GET /api/v1/jd/templates`
- `POST /api/v1/jd/parse`
- `POST /api/v1/resume/parse`
- `POST /api/v1/resume/parse-file`
