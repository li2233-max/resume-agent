# Resume Agent (R8 Ready)

面试初筛 Agent 的 R8 就绪版本，包含：
- 后端：简历/JD 解析、评分、报告、模型增强与失败降级
- 前端：分析台 + 历史记录页 + 岗位模板页
- 部署：后端 Docker 化 + 前端 Vercel 配置
- 自测：R6 主链路 + R7 页面联动 + R8 后端联调脚本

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

## 2. R7 关键行为

- 主分析接口：`POST /api/v1/analyze`
- 文件分析接口：`POST /api/v1/analyze-file`
- 岗位模板接口：`GET /api/v1/jd/templates`
- 历史详情接口：`GET /api/v1/history/{id}`
- 模型成功：`status = scored_model`
- 模型失败自动降级：`status = scored_fallback`
- 规则模式（未开启模型增强）：`status = scored`

前端在 `scored_fallback` 时会显示“模型调用失败，已自动降级为规则引擎结果”提示条。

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
```

通过标准：
- `selftest:r6:ui` 输出 `pass: true`
- `selftest:r6:upload` 输出 `pass: true`
- `selftest:r7` 输出 `pass: true`
- `selftest:r8:backend` 输出 `pass: true`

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
