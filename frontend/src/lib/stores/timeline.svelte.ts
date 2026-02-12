/**
 * Timeline Store
 *
 * Manages timeline UI state: collapsed rows, selected segments.
 */

import type { AnalysisRowType } from "$lib/types/analysis";

function createTimelineStore() {
  let collapsedRows = $state<Set<AnalysisRowType>>(new Set());
  let hiddenRows = $state<Set<AnalysisRowType>>(new Set());
  let selectedRowType = $state<AnalysisRowType | null>(null);
  let selectedSegmentId = $state<string | null>(null);

  return {
    get collapsedRows() {
      return collapsedRows;
    },
    get hiddenRows() {
      return hiddenRows;
    },
    get selectedRowType() {
      return selectedRowType;
    },
    get selectedSegmentId() {
      return selectedSegmentId;
    },

    isCollapsed(type: AnalysisRowType): boolean {
      return collapsedRows.has(type);
    },

    isHidden(type: AnalysisRowType): boolean {
      return hiddenRows.has(type);
    },

    toggleCollapse(type: AnalysisRowType) {
      const next = new Set(collapsedRows);
      if (next.has(type)) {
        next.delete(type);
      } else {
        next.add(type);
      }
      collapsedRows = next;
    },

    hideRow(type: AnalysisRowType) {
      const next = new Set(hiddenRows);
      next.add(type);
      hiddenRows = next;
    },

    showRow(type: AnalysisRowType) {
      const next = new Set(hiddenRows);
      next.delete(type);
      hiddenRows = next;
    },

    showAll() {
      hiddenRows = new Set();
    },

    expandAll() {
      collapsedRows = new Set();
    },

    collapseAll(types: AnalysisRowType[]) {
      collapsedRows = new Set(types);
    },

    selectSegment(rowType: AnalysisRowType, segmentId: string) {
      selectedRowType = rowType;
      selectedSegmentId = segmentId;
    },

    clearSelection() {
      selectedRowType = null;
      selectedSegmentId = null;
    },
  };
}

export const timelineStore = createTimelineStore();
