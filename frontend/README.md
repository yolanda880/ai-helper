# AI Helper Frontend

React + Vite + TypeScript + Tailwind + React Flow + Zustand

## 启动

```bash
cd frontend
npm install
npm run dev
```

开发服务器跑在 `http://localhost:5173`，已经配置 `/api` 代理到 `http://localhost:8000`，
所以本地后端 `uvicorn app.main:app --reload` 启起来即可联调。

## 页面

- `/upload`  文档上传 / 列表 / 状态轮询（已上传 → 索引中 → 就绪）
- `/mindmap` 基于当前文档生成思维导图（React Flow）
- `/quiz`    生成题目、答题、自动评分（简答题由 LLM 评分）
- `/chat`    多会话 RAG 对话，SSE 流式返回，附带引用页码
