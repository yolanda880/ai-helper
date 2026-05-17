import { create } from "zustand";
import type { DocumentItem } from "@/api/client";

interface DocState {
  selected: DocumentItem[];
  toggleSelect: (d: DocumentItem) => void;
  setSelected: (docs: DocumentItem[]) => void;
  clearSelection: () => void;
  isSelected: (id: number) => boolean;
}

export const useDocStore = create<DocState>((set, get) => ({
  selected: [],
  toggleSelect: (d) =>
    set((s) => {
      const exists = s.selected.find((x) => x.id === d.id);
      return {
        selected: exists ? s.selected.filter((x) => x.id !== d.id) : [...s.selected, d],
      };
    }),
  setSelected: (docs) => set({ selected: docs }),
  clearSelection: () => set({ selected: [] }),
  isSelected: (id) => !!get().selected.find((d) => d.id === id),
}));

type PanelView = "none" | "mindmap" | "quiz";

interface UIState {
  rightPanel: PanelView;
  rightPanelDocIds: number[];
  openRightPanel: (view: PanelView, docIds: number[]) => void;
  closeRightPanel: () => void;
}

export const useUIStore = create<UIState>((set) => ({
  rightPanel: "none",
  rightPanelDocIds: [],
  openRightPanel: (view, docIds) => set({ rightPanel: view, rightPanelDocIds: docIds }),
  closeRightPanel: () => set({ rightPanel: "none", rightPanelDocIds: [] }),
}));
