import { useEffect, useRef, useState } from "react";
import { docsApi, type DocumentItem } from "@/api/client";
import { useDocStore, useUIStore } from "@/store/docStore";

const STATUS_LABEL: Record<string, { text: string; color: string }> = {
  uploaded: { text: "已上传", color: "bg-gray-100 text-gray-700" },
  indexing: { text: "索引中", color: "bg-yellow-100 text-yellow-700" },
  indexed: { text: "就绪", color: "bg-green-100 text-green-700" },
  empty: { text: "无文本", color: "bg-orange-100 text-orange-700" },
  failed: { text: "失败", color: "bg-red-100 text-red-700" },
};

export default function LeftPanel() {
  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [uploading, setUploading] = useState(false);
  const [err, setErr] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);
  const { selected, toggleSelect, setSelected, clearSelection, isSelected } = useDocStore();
  const { openRightPanel } = useUIStore();

  const refresh = async () => {
    try {
      const list = await docsApi.list();
      setDocs(list);
      const stillExisting = selected.filter((s) => list.find((d) => d.id === s.id));
      if (stillExisting.length !== selected.length) setSelected(stillExisting);
    } catch (e: any) {
      setErr(e.message || String(e));
    }
  };

  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 3000);
    return () => clearInterval(t);
  }, []);

  const onUpload = async (file: File) => {
    setUploading(true);
    setErr("");
    try {
      await docsApi.upload(file);
      await refresh();
    } catch (e: any) {
      setErr(e?.response?.data?.detail || e.message || "上传失败");
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const onDelete = async (id: number, e: React.MouseEvent) => {
    e.stopPropagation();
    if (!confirm("确认删除该文档？")) return;
    await docsApi.remove(id);
    await refresh();
  };

  const indexedSelected = selected.filter((d) => d.status === "indexed");

  return (
    <aside className="w-72 shrink-0 bg-white border-r flex flex-col h-full">
      <div className="p-4 border-b">
        <div className="text-base font-bold text-blue-600">AI Helper</div>
        <div className="text-xs text-gray-500 mt-0.5">课件理解助手</div>
      </div>

      <div className="px-4 py-3 border-b">
        <button
          onClick={() => fileRef.current?.click()}
          disabled={uploading}
          className="w-full px-3 py-2 bg-blue-600 text-white rounded text-sm hover:bg-blue-700 disabled:bg-gray-300"
        >
          {uploading ? "上传中…" : "+ 上传文档"}
        </button>
        <input
          ref={fileRef}
          type="file"
          accept=".pdf,.pptx,.docx,.doc"
          onChange={(e) => e.target.files?.[0] && onUpload(e.target.files[0])}
          className="hidden"
        />
        {err && <p className="text-xs text-red-600 mt-2">{err}</p>}
      </div>

      <div className="flex-1 overflow-auto">
        <div className="px-4 py-2 text-xs text-gray-500 flex items-center justify-between">
          <span>文档 ({docs.length})</span>
          {selected.length > 0 && (
            <button onClick={clearSelection} className="text-blue-600 hover:underline">
              清空
            </button>
          )}
        </div>
        {docs.length === 0 ? (
          <div className="px-4 py-8 text-center text-xs text-gray-400">还没有文档</div>
        ) : (
          <ul>
            {docs.map((d) => {
              const st = STATUS_LABEL[d.status] || { text: d.status, color: "bg-gray-100" };
              const checked = isSelected(d.id);
              const disabled = d.status !== "indexed";
              return (
                <li
                  key={d.id}
                  className={`group px-4 py-2 hover:bg-gray-50 ${checked ? "bg-blue-50" : ""}`}
                >
                  <label className="flex items-start gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={checked}
                      disabled={disabled}
                      onChange={() => toggleSelect(d)}
                      className="mt-1"
                    />
                    <div className="flex-1 min-w-0">
                      <div className="text-sm truncate" title={d.name}>
                        {d.name}
                      </div>
                      <div className="flex items-center gap-1 mt-1">
                        <span className={`text-[10px] px-1.5 py-0.5 rounded ${st.color}`}>
                          {st.text}
                        </span>
                        {d.error_msg && (
                          <span className="text-[10px] text-red-600 truncate" title={d.error_msg}>
                            {d.error_msg}
                          </span>
                        )}
                      </div>
                    </div>
                    <button
                      onClick={(e) => onDelete(d.id, e)}
                      className="opacity-0 group-hover:opacity-100 text-xs text-red-500 hover:bg-red-50 px-1 rounded"
                    >
                      ✕
                    </button>
                  </label>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      <div className="border-t p-3 space-y-1">
        <div className="text-xs text-gray-500 mb-2">
          已选 {selected.length} 个 · 就绪 {indexedSelected.length} 个
        </div>
        <button
          onClick={() => {
            if (indexedSelected.length === 0) return;
            openRightPanel(
              "mindmap",
              indexedSelected.map((d) => d.id)
            );
          }}
          disabled={indexedSelected.length === 0}
          className="w-full text-left px-3 py-2 rounded text-sm hover:bg-gray-100 disabled:text-gray-300 disabled:cursor-not-allowed"
        >
          🧠 思维导图
          {indexedSelected.length > 1 && (
            <span className="text-xs text-gray-400 ml-1">（综合 {indexedSelected.length} 篇）</span>
          )}
        </button>
        <button
          onClick={() => {
            if (indexedSelected.length === 0) return;
            openRightPanel(
              "quiz",
              indexedSelected.map((d) => d.id)
            );
          }}
          disabled={indexedSelected.length === 0}
          className="w-full text-left px-3 py-2 rounded text-sm hover:bg-gray-100 disabled:text-gray-300 disabled:cursor-not-allowed"
        >
          📝 测验
          {indexedSelected.length > 1 && (
            <span className="text-xs text-gray-400 ml-1">（综合 {indexedSelected.length} 篇）</span>
          )}
        </button>
      </div>
    </aside>
  );
}
