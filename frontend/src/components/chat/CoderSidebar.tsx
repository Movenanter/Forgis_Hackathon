import { useRef, useState, useEffect } from "react";
import { ChevronLeft, ChevronRight, Send } from "lucide-react";
import { cn } from "@/lib/utils";
import { useResizablePanel } from "@/hooks/useResizablePanel";
import type { ChatMessage } from "@/types";
import { CHAT_TEXTAREA_MAX_HEIGHT } from "@/constants/chatConfig";

interface CoderSidebarProps {
  isOpen: boolean;
  onToggleOpen: () => void;
  messages: ChatMessage[];
  loading: boolean;
  onSend: (message: string) => void;
}

export function CoderSidebar({
  isOpen,
  onToggleOpen,
  messages,
  loading,
  onSend,
}: CoderSidebarProps) {
  const [input, setInput] = useState("");
  const bottomRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const { size, onResizeStart } = useResizablePanel({
    storageKey: "panel.chat.width",
    defaultSize: 320,
    minSize: 240,
    maxSize: 640,
    axis: "x",
    direction: -1,
  });

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || loading) return;
    onSend(trimmed);
    setInput("");
  };

  return (
    <div
      className={cn(
        "relative flex h-full min-h-0 flex-col border-l transition-[width] duration-250 ease-in-out overflow-hidden",
        isOpen ? "w-80" : "w-9"
      )}
      style={{
        width: isOpen ? `${size}px` : undefined,
        background: "var(--sidebar-bg)",
        borderColor: "var(--sidebar-border)",
      }}
    >
      {/* Toggle */}
      <button
        className="absolute top-2 left-1 z-10 flex items-center justify-center w-7 h-7 rounded bg-transparent text-muted-foreground hover:bg-muted hover:text-foreground cursor-pointer border-none"
        onClick={onToggleOpen}
      >
        {isOpen ? <ChevronRight size={14} /> : <ChevronLeft size={14} />}
      </button>

      {isOpen && (
        <div className="grid h-full min-h-0 grid-rows-[auto_auto_minmax(0,1fr)] overflow-hidden pt-10 px-3 pb-0">
          <h2 className="forgis-text-title font-normal uppercase text-[var(--gunmetal-50)] leading-none font-forgis-digit mb-3">
            Chat
          </h2>

          {/* Input form */}
          <form className="flex items-end gap-1.5 border-b border-border pb-2.5 mb-2" onSubmit={handleSubmit}>
            <textarea
              ref={textareaRef}
              className="flex-1 px-2.5 py-2 bg-input border border-border rounded-md text-foreground forgis-text-body outline-none focus:border-[var(--tiger)] placeholder:text-muted-foreground font-forgis-body resize-none overflow-hidden"
              value={input}
              onChange={(e) => {
                setInput(e.target.value);
                e.target.style.height = "auto";
                e.target.style.height = `${Math.min(e.target.scrollHeight, CHAT_TEXTAREA_MAX_HEIGHT)}px`;
              }}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  handleSubmit(e);
                }
              }}
              placeholder="Describe the task..."
              disabled={loading}
              rows={1}
              style={{ maxHeight: CHAT_TEXTAREA_MAX_HEIGHT }}
            />
            <button
              className="px-3 py-2 bg-[var(--tiger)] text-white rounded-md forgis-text-body font-normal cursor-pointer border-none hover:bg-[var(--tiger)]/90 disabled:opacity-40 disabled:cursor-not-allowed shrink-0"
              type="submit"
              disabled={loading || !input.trim()}
            >
              <Send size={14} />
            </button>
          </form>

          {/* Messages */}
          <div className="min-h-0 overflow-y-auto overscroll-contain pb-2 pr-1">
            <div className="flex min-h-full flex-col gap-2">
            {/* Welcome message always shown first */}
              <div
                className="self-start text-foreground max-w-[90%] px-3 py-2 rounded-lg rounded-bl-sm forgis-text-body leading-snug font-forgis-body"
                style={{ background: "var(--chat-assistant-bg)" }}
              >
                Welcome! Drag skills into the canvas to build manually, or describe a robot task and I will generate the flow.
              </div>
              {messages.map((msg) => (
                <div
                  key={msg.id}
                  className={cn(
                    "max-w-[90%] px-3 py-2 rounded-lg forgis-text-body leading-snug break-words whitespace-pre-wrap text-foreground font-forgis-body",
                    msg.role === "user"
                      ? "self-end rounded-br-sm border"
                      : "self-start rounded-bl-sm"
                  )}
                  style={
                    msg.role === "user"
                      ? { background: "var(--chat-user-bg)", borderColor: "var(--chat-user-border)" }
                      : { background: "var(--chat-assistant-bg)" }
                  }
                >
                  {msg.content}
                </div>
              ))}
              {loading && (
                <div
                  className="self-start text-[var(--gunmetal-50)] max-w-[90%] px-3 py-2 rounded-lg rounded-bl-sm forgis-text-body italic opacity-70 font-forgis-body"
                  style={{ background: "var(--chat-assistant-bg)" }}
                >
                  Thinking...
                </div>
              )}
              <div ref={bottomRef} />
            </div>
          </div>
        </div>
      )}

      {isOpen && (
        <div
          className="panel-resize-handle panel-resize-handle-horizontal absolute top-0 left-0 h-full z-20"
          onPointerDown={onResizeStart}
          role="separator"
          aria-orientation="vertical"
          aria-label="Resize chat sidebar"
        />
      )}
    </div>
  );
}
