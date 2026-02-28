import { useCallback, useEffect, useState } from "react";

interface UseResizablePanelArgs {
  storageKey: string;
  defaultSize: number;
  minSize: number;
  maxSize: number;
  axis: "x" | "y";
  direction?: 1 | -1;
}

function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, value));
}

export function useResizablePanel({
  storageKey,
  defaultSize,
  minSize,
  maxSize,
  axis,
  direction = 1,
}: UseResizablePanelArgs) {
  const [size, setSize] = useState(defaultSize);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const raw = window.localStorage.getItem(storageKey);
    if (!raw) return;
    const parsed = Number(raw);
    if (Number.isFinite(parsed)) {
      setSize(clamp(parsed, minSize, maxSize));
    }
  }, [storageKey, minSize, maxSize]);

  const setAndPersist = useCallback(
    (next: number) => {
      const clamped = clamp(next, minSize, maxSize);
      setSize(clamped);
      if (typeof window !== "undefined") {
        window.localStorage.setItem(storageKey, String(clamped));
      }
    },
    [storageKey, minSize, maxSize],
  );

  const onResizeStart = useCallback(
    (event: React.PointerEvent) => {
      event.preventDefault();
      event.stopPropagation();

      const startPos = axis === "x" ? event.clientX : event.clientY;
      const startSize = size;
      const cursor = axis === "x" ? "col-resize" : "row-resize";
      const previousCursor = document.body.style.cursor;
      const previousUserSelect = document.body.style.userSelect;

      document.body.style.cursor = cursor;
      document.body.style.userSelect = "none";

      const onPointerMove = (moveEvent: PointerEvent) => {
        const currentPos = axis === "x" ? moveEvent.clientX : moveEvent.clientY;
        const delta = (currentPos - startPos) * direction;
        setAndPersist(startSize + delta);
      };

      const onPointerUp = () => {
        document.body.style.cursor = previousCursor;
        document.body.style.userSelect = previousUserSelect;
        window.removeEventListener("pointermove", onPointerMove);
        window.removeEventListener("pointerup", onPointerUp);
      };

      window.addEventListener("pointermove", onPointerMove);
      window.addEventListener("pointerup", onPointerUp);
    },
    [axis, direction, size, setAndPersist],
  );

  return {
    size,
    setSize: setAndPersist,
    onResizeStart,
  };
}
