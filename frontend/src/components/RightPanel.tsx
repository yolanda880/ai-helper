import { useCallback, useEffect, useState } from "react";
import ReactFlow, {
  Background,
  Controls,
  type Edge,
  type Node,
  useEdgesState,
  useNodesState,
} from "reactflow";
import {
  mindmapApi,
  quizApi,
  type MindMapNode,
  type QuizData,
  type QuizResultItem,
} from "@/api/client";
import { useUIStore } from "@/store/docStore";

const LEVEL_COLOR = ["#1e40af", "#2563eb", "#60a5fa", "#93c5fd"];
const Y_GAP = 60;
const X_GAP = 240;

function layoutTree(root: MindMapNode) {
  const nodes: Node[] = [];
  const edges: Edge[] = [];
  let rowIdx = 0;

  const walk = (n: MindMapNode, depth: number, parentId: string | null): number => {
    const id = `n${nodes.length}`;
    const children = n.children || [];
    let myRow: number;
    if (children.length === 0) {
      myRow = rowIdx++;
    } else {
      const rows = children.map((c) => walk(c, depth + 1, id));
      myRow = (rows[0] + rows[rows.length - 1]) / 2;
    }
    const color = LEVEL_COLOR[Math.min(depth, LEVEL_COLOR.length - 1)];
    nodes.push({
      id,
      data: { label: n.title },
      position: { x: depth * X_GAP, y: myRow * Y_GAP },
      style: {
        background: color,
        color: "#fff",
        border: "none",
        borderRadius: 8,
        padding: 8,
        fontSize: depth === 0 ? 16 : 13,
        fontWeight: depth === 0 ? 700 : 500,
        width: 200,
      },
      sourcePosition: "right" as any,
      targetPosition: "left" as any,
    });
    if (parentId) {
      edges.push({
        id: `e${parentId}-${id}`,
        source: parentId,
        target: id,
        type: "smoothstep",
        style: { stroke: "#94a3b8" },
      });
    }
    return myRow;
  };
  walk(root, 0, null);
  return { nodes, edges };
}

function MindMapView({ docIds }: { docIds: number[] }) {
  const [nodes, setNodes, onNodesChange] = useNodesState([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState([]);
  const [loading, setLoading] = useState(false);
  const [hasData, setHasData] = useState(false);
  const [err, setErr] = useState("");

  const apply = useCallback(
    (data: MindMapNode) => {
      const lo = layoutTree(data);
      setNodes(lo.nodes);
      setEdges(lo.edges);
      setHasData(true);
    },
    [setNodes, setEdges]
  );

  useEffect(() => {
    setHasData(false);
    setNodes([]);
    setEdges([]);
    setErr("");
    if (docIds.length === 1) {
      mindmapApi
        .get(docIds[0])
        .then((r) => apply(r.data))
        .catch(() => {});
    }
  }, [docIds.join(","), apply, setNodes, setEdges]);

  const onGenerate = async () => {
    setLoading(true);
    setErr("");
    try {
      const r = await mindmapApi.generate(docIds);
      apply(r.data);
    } catch (e: any) {
      setErr(e?.response?.data?.detail || e.message || "生成失败");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex flex-col h-full">
      <div className="px-4 py-2 border-b flex items-center gap-2">
        <span className="text-sm font-medium">
          🧠 思维导图{docIds.length > 1 ? `（${docIds.length} 篇综合）` : ""}
        </span>
        <div className="flex-1" />
        <button
          onClick={onGenerate}
          disabled={loading}
          className="text-xs px-3 py-1 bg-blue-600 text-white rounded disabled:bg-gray-300"
        >
          {loading ? "生成中…" : hasData ? "重新生成" : "生成"}
        </button>
      </div>
      {err && <div className="px-4 py-2 bg-red-50 text-red-700 text-xs">{err}</div>}
      <div className="flex-1">
        {hasData ? (
          <ReactFlow
            nodes={nodes}
            edges={edges}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            fitView
            minZoom={0.2}
          >
            <Background />
            <Controls />
          </ReactFlow>
        ) : (
          <div className="h-full flex items-center justify-center text-xs text-gray-400 p-4 text-center">
            点击右上角「生成」开始
          </div>
        )}
      </div>
    </div>
  );
}

const TYPE_OPTIONS = [
  { id: "single_choice", label: "单选" },
  { id: "true_false", label: "判断" },
  { id: "short_answer", label: "简答" },
];

function QuizView({ docIds }: { docIds: number[] }) {
  const [num, setNum] = useState(5);
  const [types, setTypes] = useState<string[]>(["single_choice"]);
  const [quiz, setQuiz] = useState<QuizData | null>(null);
  const [answers, setAnswers] = useState<string[]>([]);
  const [results, setResults] = useState<{
    score: number;
    correct: number;
    total: number;
    results: QuizResultItem[];
  } | null>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState("");

  useEffect(() => {
    setQuiz(null);
    setAnswers([]);
    setResults(null);
    setErr("");
  }, [docIds.join(",")]);

  const onGen = async () => {
    setLoading(true);
    setErr("");
    setResults(null);
    try {
      const q = await quizApi.generate(docIds, num, types);
      setQuiz(q);
      setAnswers(new Array(q.questions.length).fill(""));
    } catch (e: any) {
      setErr(e?.response?.data?.detail || e.message || "生成失败");
    } finally {
      setLoading(false);
    }
  };

  const onSubmit = async () => {
    if (!quiz) return;
    setLoading(true);
    try {
      const r = await quizApi.submit(quiz.id, answers);
      setResults(r);
    } catch (e: any) {
      setErr(e?.response?.data?.detail || e.message || "提交失败");
    } finally {
      setLoading(false);
    }
  };

  const toggleType = (t: string) =>
    setTypes((cur) => (cur.includes(t) ? cur.filter((x) => x !== t) : [...cur, t]));

  return (
    <div className="flex flex-col h-full">
      <div className="px-4 py-2 border-b flex items-center">
        <span className="text-sm font-medium">
          📝 测验{docIds.length > 1 ? `（${docIds.length} 篇综合）` : ""}
        </span>
      </div>
      <div className="flex-1 overflow-auto p-4">
        {!quiz && (
          <div className="space-y-3">
            <div>
              <label className="block text-xs mb-1">题目数量</label>
              <input
                type="number"
                min={1}
                max={20}
                value={num}
                onChange={(e) => setNum(Number(e.target.value))}
                className="border rounded px-2 py-1 w-20 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs mb-1">题型</label>
              <div className="flex gap-1 flex-wrap">
                {TYPE_OPTIONS.map((t) => (
                  <button
                    key={t.id}
                    onClick={() => toggleType(t.id)}
                    className={`px-2 py-1 rounded text-xs border ${
                      types.includes(t.id)
                        ? "bg-blue-600 text-white border-blue-600"
                        : "hover:bg-gray-50"
                    }`}
                  >
                    {t.label}
                  </button>
                ))}
              </div>
            </div>
            <button
              onClick={onGen}
              disabled={loading || types.length === 0}
              className="px-3 py-1.5 bg-blue-600 text-white rounded text-sm disabled:bg-gray-300"
            >
              {loading ? "生成中…" : "生成题目"}
            </button>
            {err && <p className="text-red-600 text-xs">{err}</p>}
          </div>
        )}

        {quiz && (
          <div className="space-y-3">
            {results && (
              <div className="bg-white border rounded p-3">
                <div className="text-lg font-bold text-blue-600">{results.score} 分</div>
                <div className="text-xs text-gray-500">
                  {results.correct} / {results.total} 正确
                </div>
              </div>
            )}
            {quiz.questions.map((q, i) => {
              const r = results?.results[i];
              return (
                <div key={i} className="bg-white border rounded p-3">
                  <div className="text-sm font-medium mb-2">
                    {i + 1}. {q.question}
                  </div>
                  {q.type === "single_choice" && (
                    <div className="space-y-1">
                      {q.options.map((opt, j) => {
                        const letter = String.fromCharCode(65 + j);
                        return (
                          <label key={j} className="flex items-center gap-2 text-xs">
                            <input
                              type="radio"
                              disabled={!!results}
                              checked={answers[i] === letter}
                              onChange={() => {
                                const cp = [...answers];
                                cp[i] = letter;
                                setAnswers(cp);
                              }}
                            />
                            <span>
                              {letter}. {opt}
                            </span>
                          </label>
                        );
                      })}
                    </div>
                  )}
                  {q.type === "true_false" && (
                    <div className="flex gap-3">
                      {["对", "错"].map((v) => (
                        <label key={v} className="flex items-center gap-1 text-xs">
                          <input
                            type="radio"
                            disabled={!!results}
                            checked={answers[i] === v}
                            onChange={() => {
                              const cp = [...answers];
                              cp[i] = v;
                              setAnswers(cp);
                            }}
                          />
                          {v}
                        </label>
                      ))}
                    </div>
                  )}
                  {q.type === "short_answer" && (
                    <textarea
                      disabled={!!results}
                      value={answers[i] || ""}
                      onChange={(e) => {
                        const cp = [...answers];
                        cp[i] = e.target.value;
                        setAnswers(cp);
                      }}
                      className="w-full border rounded p-1.5 text-xs"
                      rows={2}
                    />
                  )}
                  {r && (
                    <div
                      className={`mt-2 p-2 rounded text-xs ${
                        r.correct ? "bg-green-50 text-green-800" : "bg-red-50 text-red-800"
                      }`}
                    >
                      <div className="font-medium">
                        {r.correct ? "✓ 正确" : "✗ 错误"}（{r.score.toFixed(2)} 分）
                      </div>
                      <div className="mt-0.5">参考答案：{r.right_answer}</div>
                      {r.explanation && <div className="mt-0.5">解析：{r.explanation}</div>}
                      {r.feedback && <div className="mt-0.5">点评：{r.feedback}</div>}
                    </div>
                  )}
                </div>
              );
            })}
            <div className="flex gap-2">
              {!results && (
                <button
                  onClick={onSubmit}
                  disabled={loading}
                  className="px-3 py-1.5 bg-blue-600 text-white rounded text-sm disabled:bg-gray-300"
                >
                  {loading ? "评分中…" : "提交"}
                </button>
              )}
              <button
                onClick={() => {
                  setQuiz(null);
                  setResults(null);
                  setAnswers([]);
                }}
                className="px-3 py-1.5 border rounded text-sm hover:bg-gray-50"
              >
                {results ? "再来一组" : "放弃"}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

export default function RightPanel() {
  const { rightPanel, rightPanelDocIds, closeRightPanel } = useUIStore();

  if (rightPanel === "none" || rightPanelDocIds.length === 0) return null;

  return (
    <aside className="w-96 shrink-0 bg-white border-l flex flex-col h-full">
      <div className="flex items-center justify-end px-2 py-1 border-b">
        <button
          onClick={closeRightPanel}
          className="text-xs text-gray-500 hover:bg-gray-100 px-2 py-1 rounded"
        >
          ✕ 关闭
        </button>
      </div>
      <div className="flex-1 min-h-0">
        {rightPanel === "mindmap" && <MindMapView docIds={rightPanelDocIds} />}
        {rightPanel === "quiz" && <QuizView docIds={rightPanelDocIds} />}
      </div>
    </aside>
  );
}
