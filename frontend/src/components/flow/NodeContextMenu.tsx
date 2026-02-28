import { useEffect, useRef } from "react";
import { Copy, Pencil, Trash2 } from "lucide-react";

interface NodeContextMenuProps {
  nodeId: string;
  position: { x: number; y: number };
  onRename: (nodeId: string) => void;
  onDuplicate: (nodeId: string) => void;
  onDelete: (nodeId: string) => void;
  onClose: () => void;
}

export function NodeContextMenu({ nodeId, position, onRename, onDuplicate, onDelete, onClose }: NodeContextMenuProps) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function handleClick(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) onClose();
    }
    function handleKey(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    document.addEventListener("mousedown", handleClick);
    document.addEventListener("keydown", handleKey);
    return () => {
      document.removeEventListener("mousedown", handleClick);
      document.removeEventListener("keydown", handleKey);
    };
  }, [onClose]);

  const items = [
    { label: "Rename", icon: Pencil, action: () => { onRename(nodeId); onClose(); } },
    { label: "Duplicate", icon: Copy, action: () => { onDuplicate(nodeId); onClose(); } },
    { label: "Delete", icon: Trash2, action: () => { onDelete(nodeId); onClose(); }, danger: true },
  ];

  return (
    <div
      ref={ref}
      className="fixed z-50 min-w-[140px] rounded-lg border border-border bg-card shadow-lg py-1"
      style={{ left: position.x, top: position.y }}
    >
      {items.map((item) => (
        <button
          key={item.label}
          className={`w-full flex items-center gap-2 px-3 py-1.5 forgis-text-label font-forgis-body cursor-pointer transition-colors border-none bg-transparent text-left ${
            item.danger
              ? "text-red-400 hover:bg-red-500/10"
              : "text-foreground hover:bg-muted/60"
          }`}
          onClick={item.action}
        >
          <item.icon size={13} />
          {item.label}
        </button>
      ))}
    </div>
  );
}
