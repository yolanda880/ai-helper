import axios from "axios";

export const api = axios.create({
  baseURL: "/api",
  timeout: 120000,
});

export interface DocumentItem {
  id: number;
  name: string;
  file_type: string;
  status: string;
  error_msg?: string;
  uploaded_at: string;
}

export const docsApi = {
  list: () => api.get<DocumentItem[]>("/documents").then((r) => r.data),
  get: (id: number) => api.get<DocumentItem>(`/documents/${id}`).then((r) => r.data),
  upload: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return api
      .post<DocumentItem>("/documents/upload", fd, {
        headers: { "Content-Type": "multipart/form-data" },
      })
      .then((r) => r.data);
  },
  remove: (id: number) => api.delete(`/documents/${id}`).then((r) => r.data),
  reindex: (id: number) => api.post(`/documents/${id}/reindex`).then((r) => r.data),
};

export interface MindMapNode {
  title: string;
  children?: MindMapNode[];
}

export const mindmapApi = {
  generate: (docIds: number[]) =>
    api
      .post<{ id: number; doc_ids: number[]; data: MindMapNode }>("/mindmap/generate", {
        doc_ids: docIds,
      })
      .then((r) => r.data),
  get: (docId: number) =>
    api.get<{ id: number; doc_id: number; data: MindMapNode }>(`/mindmap/${docId}`).then((r) => r.data),
};

export interface QuizQuestion {
  type: string;
  question: string;
  options: string[];
  answer: string;
  explanation: string;
}

export interface QuizData {
  id: number;
  doc_id: number;
  title: string;
  questions: QuizQuestion[];
}

export interface QuizResultItem {
  correct: boolean;
  score: number;
  your_answer: string;
  right_answer: string;
  explanation: string;
  feedback?: string;
}

export const quizApi = {
  generate: (docIds: number[], num: number, types: string[]) =>
    api
      .post<QuizData>("/quiz/generate", {
        doc_ids: docIds,
        num_questions: num,
        types,
      })
      .then((r) => r.data),
  get: (id: number) => api.get<QuizData>(`/quiz/${id}`).then((r) => r.data),
  submit: (id: number, answers: string[]) =>
    api
      .post<{ score: number; correct: number; total: number; results: QuizResultItem[] }>(
        `/quiz/${id}/submit`,
        { answers }
      )
      .then((r) => r.data),
};

export interface Conversation {
  id: number;
  doc_ids: number[];
  title: string;
  created_at?: string;
}

export interface MessageSource {
  doc_id: number;
  doc_name: string;
  page: number;
  chunk_index: number;
  snippet: string;
}

export interface ChatMessage {
  id?: number;
  role: "user" | "assistant";
  content: string;
  sources?: MessageSource[];
}

export const chatApi = {
  createConversation: (docIds: number[], title = "新会话") =>
    api.post<Conversation>("/chat/conversations", { doc_ids: docIds, title }).then((r) => r.data),
  listConversations: () =>
    api.get<Conversation[]>("/chat/conversations").then((r) => r.data),
  deleteConversation: (id: number) => api.delete(`/chat/conversations/${id}`).then((r) => r.data),
  listMessages: (convId: number) =>
    api.get<ChatMessage[]>(`/chat/conversations/${convId}/messages`).then((r) => r.data),
};

export async function streamChat(
  convId: number,
  content: string,
  onDelta: (s: string) => void,
  onDone: (sources: MessageSource[] | undefined) => void,
  onError?: (e: string) => void
) {
  const resp = await fetch(`/api/chat/conversations/${convId}/messages`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ content }),
  });
  if (!resp.ok || !resp.body) {
    onError?.(`HTTP ${resp.status}`);
    return;
  }
  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n\n");
    buffer = lines.pop() || "";
    for (const line of lines) {
      const m = line.match(/^data: (.*)$/m);
      if (!m) continue;
      try {
        const evt = JSON.parse(m[1]);
        if (evt.delta) onDelta(evt.delta);
        if (evt.error) onError?.(evt.error);
        if (evt.done) onDone(evt.sources);
      } catch {
        /* ignore */
      }
    }
  }
}
