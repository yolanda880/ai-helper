# AI Helper - NotebookLM 风格学习助手

> 这份文档是项目的完整上下文，新开 Claude Code 会话时请先阅读本文件。

## 项目目标

构建一个类似 NotebookLM 的学习辅助系统：
1. **文档上传** —— 用户上传课程资料（PDF / PPT / Word）
2. **AI 拆解知识点** —— 自动提取课程结构和核心概念
3. **思维导图** —— 把知识点以可视化导图展示
4. **Quiz 生成** —— 基于知识点出题，支持答题与评分
5. **AI 对话** —— 基于上传资料进行 RAG 问答

## 技术栈（已确认）

### 前端 (`frontend/`)
- React 18 + Vite + TypeScript
- TailwindCSS + shadcn/ui
- React Flow（思维导图渲染）
- Zustand（状态管理）
- axios + EventSource（API 调用 + SSE 流式）
- react-markdown（渲染 AI 回复）

### 后端 (`backend/`)
- FastAPI + Uvicorn (Python 3.12)
- PyMuPDF (fitz) - PDF 解析
- python-pptx / python-docx - PPT/Word 解析
- ChromaDB - 本地向量库（RAG）
- SQLAlchemy + SQLite (本地开发) / PostgreSQL (云端)
- OpenAI Python SDK（兼容 DeepSeek API）

### AI 模型
- **主模型**: DeepSeek-V3（OpenAI 兼容 API，中文强，性价比高）
- **Embedding**: BGE-M3 或阿里 text-embedding-v3

### 部署
- 前端: Vercel
- 后端: Railway / Render
- 数据库: Railway PostgreSQL / Supabase
- 文件存储: 阿里云 OSS（国内速度快）

## 目录结构

```
E:\aihelper\
├── PROJECT_PLAN.md          # 本文件
├── README.md                # 项目说明
├── .gitignore
├── frontend/                # React + Vite + TS
│   ├── src/
│   │   ├── pages/          # UploadPage / MindMapPage / QuizPage / ChatPage
│   │   ├── components/
│   │   ├── api/            # 后端 API 封装
│   │   ├── store/          # Zustand stores
│   │   └── lib/
│   ├── index.html
│   ├── package.json
│   ├── tailwind.config.js
│   ├── tsconfig.json
│   └── vite.config.ts
└── backend/                 # FastAPI
    ├── app/
    │   ├── __init__.py
    │   ├── main.py         # FastAPI 入口
    │   ├── api/            # 路由
    │   │   ├── documents.py
    │   │   ├── mindmap.py
    │   │   ├── quiz.py
    │   │   └── chat.py
    │   ├── services/       # 业务逻辑
    │   │   ├── parser.py   # 文档解析
    │   │   ├── ai_client.py
    │   │   ├── rag.py
    │   │   └── mindmap_gen.py
    │   ├── models/         # SQLAlchemy 模型
    │   ├── schemas/        # Pydantic schemas
    │   └── core/           # config / db / deps
    ├── tests/
    ├── .env.example
    ├── requirements.txt
    └── README.md
```

## 数据库表设计（最小集）

```
documents (id, name, file_path, type, uploaded_at, status)
chunks (id, doc_id, content, page, embedding_id)
mindmaps (id, doc_id, json_data, created_at)
quizzes (id, doc_id, questions_json, created_at)
quiz_attempts (id, quiz_id, answers_json, score, created_at)
conversations (id, doc_id, title, created_at)
messages (id, conversation_id, role, content, sources_json, created_at)
```

## 核心 API 设计

```
POST   /api/documents/upload          上传文档
GET    /api/documents                 列表
GET    /api/documents/{id}            详情 + chunks
DELETE /api/documents/{id}

POST   /api/mindmap/generate          基于文档生成思维导图
GET    /api/mindmap/{doc_id}

POST   /api/quiz/generate             生成 quiz (传 doc_id + 题型/数量)
GET    /api/quiz/{id}
POST   /api/quiz/{id}/submit          提交答案 → 评分

POST   /api/chat/conversations        新建会话
GET    /api/chat/conversations
POST   /api/chat/{conv_id}/messages   发消息（SSE 流式返回）
```

## 开发阶段（建议顺序）

| 阶段 | 内容 | 预计 |
|---|---|---|
| 1 | 脚手架 + 文档上传/解析 + 文本展示 | 3 天 |
| 2 | DeepSeek 接入 + 思维导图生成与渲染 | 4 天 |
| 3 | Quiz 生成 + 答题 + 评分 | 3 天 |
| 4 | RAG 索引 + 流式对话页 | 4 天 |
| 5 | 部署 + 优化 | 3 天 |

## 关键注意

- **API key 严格放后端**，前端永不接触 DeepSeek key
- **长文档**：超上下文时分段摘要再合并
- **Embedding 缓存**：避免重复计算（按文件 hash）
- **AI JSON 输出**：用 prompt 严格约束 + 重试 + JSON 修复
- **错误监控**：后端 logging + Sentry（可选）

## 当前状态

- [x] 决策完成 / 计划文档
- [x] 后端脚手架
- [x] 前端脚手架
- [x] 文档上传与解析（含 hash 去重 + 后台索引）
- [x] 思维导图生成（前端 React Flow 渲染）
- [x] Quiz 生成（含简答题 LLM 评分）
- [x] RAG 对话（ChromaDB + 向量检索 + SSE 流式）
- [ ] 部署
- [ ] 用户体系 / 文件 OSS
- [ ] Sentry / 速率限制
