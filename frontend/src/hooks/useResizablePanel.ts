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
  const getEffectiveMaxSize = useCallback(() => {
    if (typeof window === "undefined") return maxSize;
    if (axis !== "y") return maxSize;
    // Keep vertical panels from crowding short viewports.
    const viewportBound = Math.floor(window.innerHeight * 0.6);
    return Math.max(minSize, Math.min(maxSize, viewportBound));
  }, [axis, maxSize, minSize]);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const raw = window.localStorage.getItem(storageKey);
    const effectiveMaxSize = getEffectiveMaxSize();
    if (!raw) return;
    const parsed = Number(raw);
    if (Number.isFinite(parsed)) {
      setSize(clamp(parsed, minSize, effectiveMaxSize));
    }
  }, [storageKey, minSize, getEffectiveMaxSize]);

  const setAndPersist = useCallback(
    (next: number) => {
      const clamped = clamp(next, minSize, getEffectiveMaxSize());
      setSize(clamped);
      if (typeof window !== "undefined") {
        window.localStorage.setItem(storageKey, String(clamped));
      }
    },
    [storageKey, minSize, getEffectiveMaxSize],
  );

  useEffect(() => {
    if (typeof window === "undefined") return;
    if (axis !== "y") return;
    const onResize = () => {
      setSize((prev) => {
        const clamped = clamp(prev, minSize, getEffectiveMaxSize());
        if (clamped !== prev) {
          window.localStorage.setItem(storageKey, String(clamped));
        }
        return clamped;
      });
    };
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, [axis, minSize, storageKey, getEffectiveMaxSize]);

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
