import { useState } from "react";
import { ChevronDown, ChevronUp, Cpu, GripVertical } from "lucide-react";
import { EXECUTOR_ICONS } from "@/constants/executorConfig";
import { useResizablePanel } from "@/hooks/useResizablePanel";
import { useSkills } from "@/hooks/useSkills";
import {
  canonicalizeSkillName,
  normalizeSkillToken,
  prettifySkillName,
} from "@/services/skillSchemaService";
import type { SkillInfo } from "@/types";

interface SkillPaletteProps {
  className?: string;
}

const EXECUTOR_LABELS: Record<string, string> = {
  robot: "Robot",
  io_robot: "I/O",
};

const BOUNDARY_BLOCKS = [
  { type: "start", label: "Start" },
  { type: "end", label: "End" },
] as const;

const PALETTE_ALLOWED_SKILLS = new Set([
  "move_joint",
  "g_init",
  "g_move_to",
  "g_grip_in",
  "g_grip_out",
]);

export function SkillPalette({ className }: SkillPaletteProps) {
  const [collapsed, setCollapsed] = useState(false);
  const { skills, skillsError } = useSkills();
  const { size, onResizeStart } = useResizablePanel({
    storageKey: "panel.skills.height",
    defaultSize: 180,
    minSize: 120,
    maxSize: 420,
    axis: "y",
    direction: -1,
  });

  const visibleSkills = skills.filter((skill) =>
    PALETTE_ALLOWED_SKILLS.has(normalizeSkillToken(skill.name)),
  );

  const grouped = visibleSkills.reduce<Record<string, SkillInfo[]>>((acc, s) => {
    const key = s.executor_type;
    (acc[key] ??= []).push(s);
    return acc;
  }, {});
  const knownSkillNames = visibleSkills.map((skill) => skill.name);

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
        {collapsed ? (
          <ChevronUp size={14} className="text-muted-foreground" />
        ) : (
          <ChevronDown size={14} className="text-muted-foreground" />
        )}
      </button>

      {!collapsed && (
        <div className="relative bg-card/80 backdrop-blur-panel border-t border-border">
          <div
            className="panel-resize-handle panel-resize-handle-vertical absolute top-0 left-0 w-full z-20"
            onPointerDown={onResizeStart}
            role="separator"
            aria-orientation="horizontal"
            aria-label="Resize skill palette"
          />
          <div className="px-4 py-3 pt-4 overflow-auto" style={{ height: `${size}px` }}>
            <div className="mb-3">
              <div className="flex items-center gap-1.5 mb-1.5">
                <Cpu size={12} className="text-muted-foreground" />
                <span className="forgis-text-caption font-forgis-digit uppercase text-muted-foreground tracking-wide">
                  Blocks
                </span>
              </div>
              <div className="flex flex-wrap gap-2">
                {BOUNDARY_BLOCKS.map((block) => (
                  <div
                    key={block.type}
                    draggable
                    onDragStart={(e) => {
                      e.dataTransfer.setData(
                        "application/forgis-block",
                        JSON.stringify({
                          block_type: block.type,
                        }),
                      );
                      e.dataTransfer.effectAllowed = "move";
                    }}
                    className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-md border border-border bg-background hover:bg-muted/60 cursor-grab active:cursor-grabbing transition-colors select-none"
                    title={`Add ${block.label} block`}
                  >
                    <GripVertical size={10} className="text-muted-foreground/50 shrink-0" />
                    <span className="forgis-text-label font-forgis-digit text-[var(--gunmetal)] dark:text-foreground whitespace-nowrap">
                      {block.label}
                    </span>
                  </div>
                ))}
              </div>
            </div>

            {skillsError && (
              <p className="forgis-text-label text-red-400 font-forgis-body">{skillsError}</p>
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
                          const canonicalSkill = canonicalizeSkillName(skill.name, knownSkillNames);
                          e.dataTransfer.setData(
                            "application/forgis-skill",
                            JSON.stringify({
                              skill: canonicalSkill,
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
                          {prettifySkillName(skill.name)}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              );
            })}

            {visibleSkills.length === 0 && !skillsError && (
              <p className="forgis-text-label text-muted-foreground font-forgis-body">Loading skills...</p>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
