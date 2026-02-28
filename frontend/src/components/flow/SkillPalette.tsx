import { useEffect, useState } from "react";
import { ChevronDown, ChevronUp, GripVertical } from "lucide-react";
import { fetchSkills } from "@/api/flowApi";
import { EXECUTOR_ICONS } from "@/constants/executorConfig";
import { Cpu } from "lucide-react";
import type { SkillInfo } from "@/types";

interface SkillPaletteProps {
  className?: string;
}

const EXECUTOR_LABELS: Record<string, string> = {
  robot: "Robot",
  io_robot: "I/O",
};

export function SkillPalette({ className }: SkillPaletteProps) {
  const [skills, setSkills] = useState<SkillInfo[]>([]);
  const [collapsed, setCollapsed] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchSkills()
      .then(setSkills)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load skills"));
  }, []);

  const grouped = skills.reduce<Record<string, SkillInfo[]>>((acc, s) => {
    const key = s.executor_type;
    (acc[key] ??= []).push(s);
    return acc;
  }, {});

  return (
    <div className={className}>
      {/* Toggle bar */}
      <button
        className="w-full flex items-center justify-between px-4 py-1.5 bg-card border-t border-border cursor-pointer hover:bg-muted/40 transition-colors"
        onClick={() => setCollapsed((c) => !c)}
      >
        <span className="forgis-text-label font-forgis-digit uppercase text-[var(--gunmetal-50)] tracking-wide">
          Skill Palette
        </span>
        {collapsed ? <ChevronUp size={14} className="text-muted-foreground" /> : <ChevronDown size={14} className="text-muted-foreground" />}
      </button>

      {!collapsed && (
        <div className="bg-card/80 backdrop-blur-panel border-t border-border px-4 py-3 overflow-x-auto">
          {error && (
            <p className="forgis-text-label text-red-400 font-forgis-body">{error}</p>
          )}

          {Object.entries(grouped).map(([executor, items]) => {
            const Icon = EXECUTOR_ICONS[executor] ?? Cpu;
            return (
              <div key={executor} className="mb-2 last:mb-0">
                <div className="flex items-center gap-1.5 mb-1.5">
                  <Icon size={12} className="text-muted-foreground" />
                  <span className="forgis-text-caption font-forgis-digit uppercase text-muted-foreground tracking-wide">
                    {EXECUTOR_LABELS[executor] ?? executor}
                  </span>
                </div>
                <div className="flex flex-wrap gap-2">
                  {items.map((skill) => (
                    <div
                      key={skill.name}
                      draggable
                      onDragStart={(e) => {
                        e.dataTransfer.setData(
                          "application/forgis-skill",
                          JSON.stringify({
                            skill: skill.name,
                            executor_type: skill.executor_type,
                            description: skill.description,
                          }),
                        );
                        e.dataTransfer.effectAllowed = "move";
                      }}
                      className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-md border border-border bg-background hover:bg-muted/60 cursor-grab active:cursor-grabbing transition-colors select-none"
                      title={skill.description}
                    >
                      <GripVertical size={10} className="text-muted-foreground/50 shrink-0" />
                      <span className="forgis-text-label font-forgis-digit text-[var(--gunmetal)] dark:text-foreground whitespace-nowrap">
                        {skill.name.replace(/_/g, " ")}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            );
          })}

          {skills.length === 0 && !error && (
            <p className="forgis-text-label text-muted-foreground font-forgis-body">Loading skills…</p>
          )}
        </div>
      )}
    </div>
  );
}
