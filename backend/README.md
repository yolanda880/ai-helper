# AI Helper - 后端

FastAPI 后端，基于 DeepSeek + ChromaDB 实现文档解析、思维导图、Quiz 与 RAG 对话。

## 快速开始

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate    # Windows
# source .venv/bin/activate  # macOS/Linux

pip install -r requirements.txt

cp .env.example .env
# 编辑 .env 填入 DEEPSEEK_API_KEY 等

uvicorn app.main:app --reload --port 8000
```

打开 http://localhost:8000/docs 查看自动生成的 API 文档。

## API 概览

- `POST /api/documents/upload` 上传文档
- `GET  /api/documents` 文档列表
- `POST /api/mindmap/generate/{doc_id}` 生成思维导图
- `POST /api/quiz/generate` 生成 quiz
- `POST /api/quiz/{quiz_id}/submit` 提交答案
- `POST /api/chat/conversations` 新建会话
- `POST /api/chat/conversations/{id}/messages` 发送消息（SSE 流）

## 项目结构

```
backend/
├── app/
│   ├── main.py            FastAPI 入口
│   ├── api/               路由
│   ├── services/          业务（解析、AI、RAG）
│   ├── models/            SQLAlchemy ORM
│   ├── schemas/           Pydantic schemas
│   └── core/              config / db
├── uploads/               上传文件目录
├── data/                  SQLite + Chroma 持久化
└── requirements.txt
```
