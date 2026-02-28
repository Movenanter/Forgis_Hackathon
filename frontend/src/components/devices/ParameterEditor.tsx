import { X } from "lucide-react";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useEffect, useMemo, useState } from "react";
import {
  canonicalizeSkillName,
  collectDefaultParams,
  getDefaultValue,
  resolveSchemaType,
} from "@/services/skillSchemaService";
import { fetchSkillByName } from "@/api/flowApi";
import type { JsonSchema, SelectedStep, SkillInfo, StepIdentityChangeHandler } from "@/types";

interface ParameterEditorProps {
  selectedStep: SelectedStep;
  skillInfo?: SkillInfo;
  skills?: SkillInfo[];
  skillsError?: string | null;
  onDeselectStep?: () => void;
  onParamsChange?: (nodeId: string, stepId: string, params: Record<string, unknown>) => void;
  onStepIdentityChange?: StepIdentityChangeHandler;
  onRetrySkills?: () => void;
}

function createInitialValue(schema?: JsonSchema): unknown {
  const defaultValue = getDefaultValue(schema);
  if (defaultValue !== undefined) return defaultValue;

  const type = resolveSchemaType(schema);
  if (type === "boolean") return false;
  if (type === "number" || type === "integer") return 0;
  if (type === "array") return [];
  if (type === "object") return {};
  return "";
}

function renderFieldLabel(key: string, schema?: JsonSchema): string {
  return schema?.title || key;
}

function inferSkillLookupCandidates(
  stepSkill: string,
  stepId: string,
  knownSkills: string[],
): string[] {
  const ordered = new Set<string>();
  const canonicalStepSkill = canonicalizeSkillName(stepSkill, knownSkills);
  if (stepSkill) ordered.add(stepSkill);
  if (canonicalStepSkill) ordered.add(canonicalStepSkill);

  const normalizedStepId = stepId.trim().toLowerCase().replace(/[\s-]+/g, "_");
  for (const known of knownSkills) {
    const normalizedKnownName = known.trim().toLowerCase().replace(/[\s-]+/g, "_");
    if (normalizedStepId.includes(normalizedKnownName)) {
      ordered.add(known);
    }
  }

  return [...ordered];
}

export function ParameterEditor({
  selectedStep,
  skillInfo,
  skills,
  skillsError,
  onDeselectStep,
  onParamsChange,
  onStepIdentityChange,
  onRetrySkills,
}: ParameterEditorProps) {
  const [fallbackSkillInfo, setFallbackSkillInfo] = useState<SkillInfo | undefined>(undefined);
  const [fallbackLookupTried, setFallbackLookupTried] = useState(false);
  const knownSkillNames = useMemo(() => (skills ?? []).map((entry) => entry.name), [skills]);
  const canonicalStepSkill = useMemo(
    () => canonicalizeSkillName(selectedStep.step.skill, knownSkillNames),
    [knownSkillNames, selectedStep.step.skill],
  );
  const skillsByName = useMemo(
    () => Object.fromEntries((skills ?? []).map((entry) => [entry.name, entry])),
    [skills],
  );
  const currentSkillInfo =
    skillsByName[canonicalStepSkill] ??
    skillsByName[selectedStep.step.skill] ??
    fallbackSkillInfo ??
    skillInfo;
  const fallbackCandidates = useMemo(
    () => inferSkillLookupCandidates(canonicalStepSkill, selectedStep.step.id, knownSkillNames),
    [canonicalStepSkill, knownSkillNames, selectedStep.step.id],
  );
  const metadataSource = useMemo(() => {
    if (skillsByName[selectedStep.step.skill]) return "exact";
    if (skillsByName[canonicalStepSkill]) return "canonical";
    if (fallbackSkillInfo) return "fetch";
    if (skillInfo) return "prop";
    return "none";
  }, [canonicalStepSkill, fallbackSkillInfo, selectedStep.step.skill, skillInfo, skillsByName]);
  const schema = currentSkillInfo?.params_schema;
  const properties = schema?.properties ?? {};
  const schemaKeys = useMemo(() => Object.keys(properties), [properties]);
  const hasSchemaProperties = schemaKeys.length > 0;
  const requiredSet = useMemo(() => new Set(schema?.required ?? []), [schema]);
  const skillOptions = useMemo(() => {
    const names = (skills ?? []).map((entry) => entry.name);
    if (!names.includes(selectedStep.step.skill)) {
      names.unshift(selectedStep.step.skill);
    }
    return names;
  }, [skills, selectedStep.step.skill]);
  const executorOptions = useMemo(() => {
    const executors = new Set((skills ?? []).map((entry) => entry.executor_type));
    executors.add(selectedStep.step.executor);
    return [...executors];
  }, [skills, selectedStep.step.executor]);
  const [numericDrafts, setNumericDrafts] = useState<Record<string, string>>({});
  const [optionalKeyToAdd, setOptionalKeyToAdd] = useState<string>("");

  useEffect(() => {
    setNumericDrafts({});
    setOptionalKeyToAdd("");
  }, [selectedStep.nodeId, selectedStep.step.id]);

  useEffect(() => {
    setFallbackSkillInfo(undefined);
    setFallbackLookupTried(false);
  }, [canonicalStepSkill, selectedStep.step.skill]);

  useEffect(() => {
    if (!canonicalStepSkill || canonicalStepSkill === selectedStep.step.skill) return;
    onStepIdentityChange?.(
      selectedStep.nodeId,
      selectedStep.step.id,
      canonicalStepSkill,
      selectedStep.step.executor,
      selectedStep.step.params ?? {},
    );
  }, [
    canonicalStepSkill,
    onStepIdentityChange,
    selectedStep.nodeId,
    selectedStep.step.executor,
    selectedStep.step.id,
    selectedStep.step.params,
    selectedStep.step.skill,
  ]);

  useEffect(() => {
    if (currentSkillInfo || !canonicalStepSkill) return;
    let cancelled = false;
    const candidates = inferSkillLookupCandidates(
      canonicalStepSkill,
      selectedStep.step.id,
      knownSkillNames,
    );

    const run = async () => {
      for (const candidate of candidates) {
        try {
          setFallbackLookupTried(true);
          const resolved = await fetchSkillByName(candidate);
          if (!cancelled) {
            setFallbackSkillInfo(resolved);
          }
          return;
        } catch {
          // Try the next candidate.
        }
      }
    };

    void run();
    return () => {
      cancelled = true;
    };
  }, [canonicalStepSkill, currentSkillInfo, knownSkillNames, selectedStep.step.id]);

  useEffect(() => {
    const debugEnabled =
      typeof window !== "undefined" && window.localStorage.getItem("debugSkillParams") === "1";
    if (!debugEnabled) return;
    console.log("[params-debug]", {
      stepId: selectedStep.step.id,
      stepSkill: selectedStep.step.skill,
      canonicalStepSkill,
      metadataSource,
      schemaProperties: Object.keys(properties).length,
      fallbackCandidates,
      skillsError,
      fallbackLookupTried,
    });
  }, [
    fallbackCandidates,
    fallbackLookupTried,
    metadataSource,
    properties,
    canonicalStepSkill,
    selectedStep.step.id,
    selectedStep.step.skill,
    skillsError,
  ]);

  const mergedParams = useMemo(() => {
    const defaults = collectDefaultParams(schema);
    return {
      ...defaults,
      ...(selectedStep.step.params ?? {}),
    };
  }, [schema, selectedStep.step.params]);

  const activeKeys = useMemo(() => {
    // Prefer backend schema keys when available so only supported params are editable.
    if (hasSchemaProperties) {
      const currentKeys = new Set<string>();
      for (const key of schemaKeys) {
        if (requiredSet.has(key) || Object.prototype.hasOwnProperty.call(mergedParams, key)) {
          currentKeys.add(key);
        }
      }
      return [...currentKeys];
    }

    const fallbackKeys = new Set(Object.keys(mergedParams));
    for (const key of requiredSet) fallbackKeys.add(key);
    return [...fallbackKeys];
  }, [hasSchemaProperties, mergedParams, requiredSet, schemaKeys]);

  const unknownParamEntries = useMemo(() => {
    if (!hasSchemaProperties) return [];
    return Object.entries(selectedStep.step.params ?? {}).filter(
      ([key]) => !Object.prototype.hasOwnProperty.call(properties, key),
    );
  }, [hasSchemaProperties, properties, selectedStep.step.params]);

  const optionalKeys = useMemo(
    () =>
      Object.keys(properties).filter(
        (key) =>
          !requiredSet.has(key) &&
          !Object.prototype.hasOwnProperty.call(mergedParams, key),
      ),
    [mergedParams, properties, requiredSet],
  );

  const updateParam = (key: string, value: unknown) => {
    const next = {
      ...(selectedStep.step.params ?? {}),
    };

    if (value === undefined) {
      delete next[key];
    } else {
      next[key] = value;
    }

    onParamsChange?.(selectedStep.nodeId, selectedStep.step.id, next);
  };

  const mergeParamsForSkill = (nextSkill: string): Record<string, unknown> => {
    const canonicalNextSkill = canonicalizeSkillName(nextSkill, knownSkillNames);
    const nextSkillInfo = skillsByName[canonicalNextSkill] ?? skillsByName[nextSkill];
    const nextDefaults = collectDefaultParams(nextSkillInfo?.params_schema);
    const currentParams = selectedStep.step.params ?? {};
    const nextProperties = nextSkillInfo?.params_schema?.properties;

    if (!nextProperties) {
      return { ...nextDefaults, ...currentParams };
    }

    const merged: Record<string, unknown> = { ...nextDefaults };
    for (const [key, value] of Object.entries(currentParams)) {
      if (Object.prototype.hasOwnProperty.call(nextProperties, key)) {
        merged[key] = value;
      }
    }
    return merged;
  };

  const handleNumberBlur = (key: string, rawValue: string, type: string) => {
    const trimmed = rawValue.trim();
    if (trimmed === "") {
      setNumericDrafts((prev) => {
        const next = { ...prev };
        delete next[key];
        return next;
      });
      return;
    }

    const parsed = type === "integer" ? Number.parseInt(trimmed, 10) : Number.parseFloat(trimmed);
    if (!Number.isFinite(parsed)) return;
    updateParam(key, parsed);
    setNumericDrafts((prev) => {
      const next = { ...prev };
      delete next[key];
      return next;
    });
  };

  const renderField = (key: string) => {
    const fieldSchema = properties[key];
    const fieldType = resolveSchemaType(fieldSchema) ?? typeof mergedParams[key];
    const fieldValue = mergedParams[key];

    if (fieldSchema?.enum && fieldSchema.enum.length > 0) {
      const enumValues = fieldSchema.enum;
      const selectedIdx = enumValues.findIndex((option) => Object.is(option, fieldValue));
      return (
        <Select
          value={selectedIdx >= 0 ? String(selectedIdx) : undefined}
          onValueChange={(v) => {
            const idx = Number.parseInt(v, 10);
            if (Number.isFinite(idx) && enumValues[idx] !== undefined) {
              updateParam(key, enumValues[idx]);
            }
          }}
        >
          <SelectTrigger className="h-7 forgis-text-detail text-[var(--gunmetal-50)]">
            <SelectValue placeholder="Select value" />
          </SelectTrigger>
          <SelectContent>
            {enumValues.map((option, idx) => (
              <SelectItem key={`${key}-enum-${idx}`} value={String(idx)}>
                {String(option)}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      );
    }

    if (fieldType === "boolean" || typeof fieldValue === "boolean") {
      return (
        <Select
          value={String(Boolean(fieldValue))}
          onValueChange={(v) => updateParam(key, v === "true")}
        >
          <SelectTrigger className="h-7 forgis-text-detail text-[var(--gunmetal-50)]">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="true">true</SelectItem>
            <SelectItem value="false">false</SelectItem>
          </SelectContent>
        </Select>
      );
    }

    if (fieldType === "number" || fieldType === "integer" || typeof fieldValue === "number") {
      const raw = numericDrafts[key] ?? (typeof fieldValue === "number" ? String(fieldValue) : "");
      return (
        <Input
          type="number"
          step={fieldType === "integer" ? "1" : "any"}
          min={fieldSchema?.minimum}
          max={fieldSchema?.maximum}
          className="h-7 forgis-text-detail text-[var(--gunmetal-50)]"
          value={raw}
          onChange={(e) => setNumericDrafts((prev) => ({ ...prev, [key]: e.target.value }))}
          onBlur={(e) => handleNumberBlur(key, e.target.value, fieldType)}
        />
      );
    }

    if (fieldType === "array" || Array.isArray(fieldValue)) {
      const arrayValue = Array.isArray(fieldValue) ? fieldValue : [];
      const itemSchema = Array.isArray(fieldSchema?.items) ? fieldSchema.items[0] : fieldSchema?.items;
      const itemType = resolveSchemaType(itemSchema);
      const minItems = fieldSchema?.minItems ?? 0;
      const maxItems = fieldSchema?.maxItems ?? Number.POSITIVE_INFINITY;

      if (itemType === "number" || itemType === "integer") {
        return (
          <div className="space-y-1.5">
            <div className="grid grid-cols-3 gap-1">
              {arrayValue.map((item, idx) => {
                const draftKey = `${key}.${idx}`;
                const raw = numericDrafts[draftKey] ?? (typeof item === "number" ? String(item) : "");
                return (
                  <Input
                    key={draftKey}
                    type="number"
                    step={itemType === "integer" ? "1" : "any"}
                    className="h-7 forgis-text-detail text-[var(--gunmetal-50)]"
                    value={raw}
                    onChange={(e) => setNumericDrafts((prev) => ({ ...prev, [draftKey]: e.target.value }))}
                    onBlur={(e) => {
                      const parsed =
                        itemType === "integer"
                          ? Number.parseInt(e.target.value, 10)
                          : Number.parseFloat(e.target.value);
                      if (!Number.isFinite(parsed)) return;
                      const next = [...arrayValue];
                      next[idx] = parsed;
                      updateParam(key, next);
                      setNumericDrafts((prev) => {
                        const copy = { ...prev };
                        delete copy[draftKey];
                        return copy;
                      });
                    }}
                  />
                );
              })}
            </div>
            <div className="flex gap-1">
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="h-6 px-2 forgis-text-detail"
                onClick={() => {
                  if (arrayValue.length >= maxItems) return;
                  updateParam(key, [...arrayValue, itemType === "integer" ? 0 : 0.0]);
                }}
              >
                Add item
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="h-6 px-2 forgis-text-detail"
                onClick={() => {
                  if (arrayValue.length <= minItems) return;
                  updateParam(key, arrayValue.slice(0, -1));
                }}
              >
                Remove item
              </Button>
            </div>
          </div>
        );
      }

      return (
        <textarea
          className="w-full px-3 py-1.5 bg-transparent border border-border rounded-md forgis-text-detail text-[var(--gunmetal-50)] font-forgis-body resize-y outline-none focus:border-ring"
          value={JSON.stringify(arrayValue)}
          rows={2}
          onChange={(e) => {
            try {
              const parsed = JSON.parse(e.target.value);
              if (Array.isArray(parsed)) {
                updateParam(key, parsed);
              }
            } catch {
              // Keep typing state unmanaged for invalid JSON until user fixes it.
            }
          }}
        />
      );
    }

    if (fieldType === "object" && fieldValue && typeof fieldValue === "object") {
      return (
        <textarea
          className="w-full px-3 py-1.5 bg-transparent border border-border rounded-md forgis-text-detail text-[var(--gunmetal-50)] font-forgis-body resize-y outline-none focus:border-ring"
          value={JSON.stringify(fieldValue)}
          rows={2}
          onChange={(e) => {
            try {
              const parsed = JSON.parse(e.target.value);
              if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
                updateParam(key, parsed);
              }
            } catch {
              // Keep typing state unmanaged for invalid JSON until user fixes it.
            }
          }}
        />
      );
    }

    return (
      <Input
        type="text"
        className="h-7 forgis-text-detail text-[var(--gunmetal-50)]"
        value={typeof fieldValue === "string" ? fieldValue : String(fieldValue ?? "")}
        onChange={(e) => updateParam(key, e.target.value)}
      />
    );
  };

  return (
    <div className="flex flex-col flex-1 min-h-0 overflow-hidden">
      {/* Header */}
      <div className="flex items-center justify-between px-3 pt-2.5 pb-1.5 border-b border-border">
        <h2 className="forgis-text-label font-normal uppercase tracking-wider text-[var(--gunmetal-50)] font-forgis-digit">
          Parameters
        </h2>
        <button
          className="flex items-center justify-center w-5 h-5 rounded bg-transparent text-muted-foreground hover:bg-muted hover:text-foreground cursor-pointer border-none"
          onClick={onDeselectStep}
        >
          <X size={12} />
        </button>
      </div>

      {/* Skill info */}
      <div className="px-3 py-2 space-y-0.5 border-b border-border/60">
        <div className="grid grid-cols-1 gap-2">
          <div>
            <label className="forgis-text-detail font-normal text-[var(--gunmetal-50)] font-forgis-digit mb-1 block">
              Skill
            </label>
            <Select
              value={canonicalStepSkill}
              onValueChange={(nextSkill) => {
                const canonicalNextSkill = canonicalizeSkillName(nextSkill, knownSkillNames);
                if (canonicalNextSkill === canonicalStepSkill) return;
                const nextSkillInfo = skillsByName[canonicalNextSkill] ?? skillsByName[nextSkill];
                const nextExecutor = nextSkillInfo?.executor_type ?? selectedStep.step.executor;
                const mergedParams = mergeParamsForSkill(nextSkill);
                onStepIdentityChange?.(
                  selectedStep.nodeId,
                  selectedStep.step.id,
                  canonicalNextSkill,
                  nextExecutor,
                  mergedParams,
                );
              }}
            >
              <SelectTrigger className="h-7 forgis-text-detail text-[var(--gunmetal-50)]">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {skillOptions.map((name) => (
                  <SelectItem key={name} value={name}>
                    {name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div>
            <label className="forgis-text-detail font-normal text-[var(--gunmetal-50)] font-forgis-digit mb-1 block">
              Executor
            </label>
            <Select
              value={selectedStep.step.executor}
              onValueChange={(nextExecutor) => {
                if (nextExecutor === selectedStep.step.executor) return;
                onStepIdentityChange?.(
                  selectedStep.nodeId,
                  selectedStep.step.id,
                  selectedStep.step.skill,
                  nextExecutor,
                );
              }}
            >
              <SelectTrigger className="h-7 forgis-text-detail text-[var(--gunmetal-50)]">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {executorOptions.map((executor) => (
                  <SelectItem key={executor} value={executor}>
                    {executor}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </div>
      </div>

      {/* Param fields */}
      <div className="flex-1 overflow-y-auto px-3 pb-8">
        <div className="mb-2 rounded border border-border/60 bg-muted/20 p-2">
          <div className="forgis-text-caption text-muted-foreground font-forgis-body">
            skill: <span className="text-[var(--gunmetal-50)]">{selectedStep.step.skill}</span> | step:{" "}
            <span className="text-[var(--gunmetal-50)]">{selectedStep.step.id}</span>
          </div>
          <div className="forgis-text-caption text-muted-foreground font-forgis-body">
            metadata_source: <span className="text-[var(--gunmetal-50)]">{metadataSource}</span> | schema_properties:{" "}
            <span className="text-[var(--gunmetal-50)]">{Object.keys(properties).length}</span>
          </div>
          {skillsError && (
            <div className="forgis-text-caption text-[var(--status-critical)] font-forgis-body mt-1">
              skills_error: {skillsError}
            </div>
          )}
          {fallbackLookupTried && !currentSkillInfo && (
            <div className="forgis-text-caption text-muted-foreground font-forgis-body mt-1">
              fallback candidates tried: {fallbackCandidates.join(", ") || "(none)"}
            </div>
          )}
          <div className="mt-1">
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="h-6 px-2 forgis-text-detail"
              onClick={onRetrySkills}
            >
              Retry Skills Load
            </Button>
          </div>
        </div>
        {activeKeys.length > 0 ? (
          <div className="space-y-2.5">
            {activeKeys.map((key) => (
              <div key={`${selectedStep.step.id}-${key}`} className="flex flex-col gap-1">
                <div className="flex items-center justify-between gap-2">
                  <label className="forgis-text-detail font-normal text-[var(--gunmetal-50)] font-forgis-digit">
                    {renderFieldLabel(key, properties[key])}
                    {requiredSet.has(key) ? " *" : ""}
                  </label>
                  {!requiredSet.has(key) && (
                    <button
                      type="button"
                      className="forgis-text-detail text-muted-foreground hover:text-foreground"
                      onClick={() => updateParam(key, undefined)}
                    >
                      Remove
                    </button>
                  )}
                </div>
                {renderField(key)}
              </div>
            ))}
            {optionalKeys.length > 0 && (
              <div className="pt-1">
                <label className="forgis-text-detail font-normal text-[var(--gunmetal-50)] font-forgis-digit mb-1 block">
                  Add optional parameter
                </label>
                <div className="flex gap-1">
                  <Select value={optionalKeyToAdd} onValueChange={setOptionalKeyToAdd}>
                    <SelectTrigger className="h-7 forgis-text-detail text-[var(--gunmetal-50)] flex-1">
                      <SelectValue placeholder="Select parameter" />
                    </SelectTrigger>
                    <SelectContent>
                      {optionalKeys.map((key) => (
                        <SelectItem key={key} value={key}>
                          {renderFieldLabel(key, properties[key])}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    className="h-7 px-2"
                    disabled={!optionalKeyToAdd}
                    onClick={() => {
                      const key = optionalKeyToAdd;
                      if (!key) return;
                      updateParam(key, createInitialValue(properties[key]));
                      setOptionalKeyToAdd("");
                    }}
                  >
                    Add
                  </Button>
                </div>
              </div>
            )}
            {unknownParamEntries.length > 0 && (
              <div className="pt-1">
                <label className="forgis-text-detail font-normal text-[var(--status-warning)] font-forgis-digit mb-1 block">
                  Unsupported/stale parameters
                </label>
                <div className="space-y-1.5 rounded border border-[var(--status-warning)]/50 bg-[var(--status-warning)]/10 p-2">
                  {unknownParamEntries.map(([key, value]) => (
                    <div key={`unknown-${selectedStep.step.id}-${key}`} className="space-y-1">
                      <div className="forgis-text-detail text-[var(--gunmetal-50)] font-forgis-digit">{key}</div>
                      <textarea
                        readOnly
                        className="w-full px-2 py-1 bg-transparent border border-border rounded-md forgis-text-detail text-[var(--gunmetal-50)] font-forgis-body resize-y outline-none"
                        value={JSON.stringify(value)}
                        rows={1}
                      />
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        ) : (
          <div className="forgis-text-detail text-[var(--gunmetal-50)] text-center py-4 font-forgis-body">
            No parameters for this step.
          </div>
        )}
      </div>
    </div>
  );
}
