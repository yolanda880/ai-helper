import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import {
  chatApi,
  streamChat,
  type ChatMessage,
  type Conversation,
} from "@/api/client";
import { useDocStore } from "@/store/docStore";

export default function ChatPanel() {
  const { selected } = useDocStore();
  const [convs, setConvs] = useState<Conversation[]>([]);
  const [activeId, setActiveId] = useState<number | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [err, setErr] = useState("");
  const scrollRef = useRef<HTMLDivElement>(null);
  const skipNextFetchRef = useRef(false);

  const refreshConvs = async () => {
    const list = await chatApi.listConversations();
    setConvs(list);
  };

  useEffect(() => {
    refreshConvs();
  }, []);

  useEffect(() => {
    if (skipNextFetchRef.current) {
      skipNextFetchRef.current = false;
      return;
    }
    if (activeId === null) {
      setMessages([]);
      return;
    }
    chatApi.listMessages(activeId).then(setMessages);
  }, [activeId]);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages]);

  const indexedSelected = selected.filter((d) => d.status === "indexed");
  const activeConv = convs.find((c) => c.id === activeId);

  const send = async () => {
    if (!input.trim() || streaming) return;
    setErr("");
    if (indexedSelected.length === 0) {
      setErr("请先在左侧选择至少一个就绪的文档");
      return;
    }

    let convId = activeId;
    const sameDocs =
      activeConv &&
      activeConv.doc_ids.length === indexedSelected.length &&
      indexedSelected.every((d) => activeConv.doc_ids.includes(d.id));

    if (convId === null || !sameDocs) {
      const title =
        indexedSelected.length === 1
          ? indexedSelected[0].name
          : `${indexedSelected.length} 个文档的会话`;
      const c = await chatApi.createConversation(
        indexedSelected.map((d) => d.id),
        title
      );
      convId = c.id;
      skipNextFetchRef.current = true;
      setActiveId(c.id);
      refreshConvs();
    }

    const text = input;
    setInput("");
    setMessages((m) => [
      ...m,
      { role: "user", content: text },
      { role: "assistant", content: "" },
    ]);
    setStreaming(true);

    await streamChat(
      convId!,
      text,
      (delta) => {
        setMessages((m) => {
          const cp = [...m];
          cp[cp.length - 1] = {
            ...cp[cp.length - 1],
            content: cp[cp.length - 1].content + delta,
          };
          return cp;
        });
      },
      (sources) => {
        setMessages((m) => {
          const cp = [...m];
          cp[cp.length - 1] = { ...cp[cp.length - 1], sources };
          return cp;
        });
        setStreaming(false);
      },
      (e) => {
        setMessages((m) => {
          const cp = [...m];
          cp[cp.length - 1] = {
            ...cp[cp.length - 1],
            content: cp[cp.length - 1].content + `\n\n[错误] ${e}`,
          };
          return cp;
        });
        setStreaming(false);
      }
    );
  };

  const newChat = () => {
    setActiveId(null);
    setMessages([]);
  };

  const delConv = async (id: number) => {
    await chatApi.deleteConversation(id);
    if (activeId === id) {
      setActiveId(null);
      setMessages([]);
    }
    await refreshConvs();
  };

  return (
    <main className="flex-1 flex flex-col min-w-0 bg-gray-50">
      <div className="flex items-center gap-2 px-6 py-3 border-b bg-white">
        <select
          value={activeId ?? ""}
          onChange={(e) => setActiveId(e.target.value ? Number(e.target.value) : null)}
          className="text-sm border rounded px-2 py-1 max-w-xs"
        >
          <option value="">+ 新会话</option>
          {convs.map((c) => (
            <option key={c.id} value={c.id}>
              {c.title} ({c.doc_ids.length} 文档)
            </option>
          ))}
        </select>
        {activeId !== null && (
          <button
            onClick={() => delConv(activeId)}
            className="text-xs text-red-500 hover:bg-red-50 px-2 py-1 rounded"
          >
            删除会话
          </button>
        )}
        <button
          onClick={newChat}
          className="text-xs text-gray-600 hover:bg-gray-100 px-2 py-1 rounded"
        >
          清空当前
        </button>
        <div className="flex-1" />
        <div className="text-xs text-gray-500">
          {indexedSelected.length > 0
            ? `基于 ${indexedSelected.length} 个文档对话`
            : "未选择文档"}
        </div>
      </div>

      <div ref={scrollRef} className="flex-1 overflow-auto p-6 space-y-4">
        {messages.length === 0 && (
          <div className="text-center text-gray-400 mt-12">
            {indexedSelected.length === 0
              ? "请在左侧选择至少一个文档（已就绪状态），然后开始提问"
              : `已选 ${indexedSelected.length} 个文档，开始向 AI 提问`}
          </div>
        )}
        {messages.map((m, i) => (
          <div
            key={i}
            className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}
          >
            <div
              className={`max-w-3xl rounded-lg px-4 py-2 ${
                m.role === "user" ? "bg-blue-600 text-white" : "bg-white border"
              }`}
            >
              {m.role === "assistant" ? (
                <div className="prose prose-sm max-w-none">
                  <ReactMarkdown>{m.content || "…"}</ReactMarkdown>
                </div>
              ) : (
                <div className="whitespace-pre-wrap">{m.content}</div>
              )}
              {m.sources && m.sources.length > 0 && (
                <div className="mt-2 pt-2 border-t text-xs text-gray-500">
                  <div className="mb-1">引用：</div>
                  <div className="flex flex-wrap gap-1">
                    {m.sources.map((s, j) => (
                      <span
                        key={j}
                        className="px-2 py-0.5 bg-gray-100 rounded"
                        title={s.snippet}
                      >
                        {s.doc_name} 第{s.page}页
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        ))}
      </div>

      <div className="border-t bg-white p-3">
        {err && <div className="text-xs text-red-600 mb-2">{err}</div>}
        <div className="flex gap-2">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                send();
              }
            }}
            placeholder={
              indexedSelected.length === 0
                ? "请先在左侧勾选已就绪的文档"
                : "Enter 发送，Shift+Enter 换行"
            }
            rows={2}
            className="flex-1 border rounded px-3 py-2 text-sm resize-none"
            disabled={streaming || indexedSelected.length === 0}
          />
          <button
            onClick={send}
            disabled={streaming || !input.trim() || indexedSelected.length === 0}
            className="px-5 bg-blue-600 text-white rounded disabled:bg-gray-300"
          >
            发送
          </button>
        </div>
      </div>
    </main>
  );
}
