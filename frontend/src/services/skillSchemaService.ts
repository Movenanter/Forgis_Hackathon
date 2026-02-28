import type { JsonSchema } from "@/types";

function cloneValue<T>(value: T): T {
  if (value === null || value === undefined) return value;
  if (typeof value !== "object") return value;
  return JSON.parse(JSON.stringify(value)) as T;
}

export function resolveSchemaType(schema?: JsonSchema): string | undefined {
  if (!schema?.type) return undefined;
  if (Array.isArray(schema.type)) {
    return schema.type.find((t) => t !== "null") ?? schema.type[0];
  }
  return schema.type;
}

export function getDefaultValue(schema?: JsonSchema): unknown {
  if (!schema) return undefined;
  if (schema.default !== undefined) return cloneValue(schema.default);

  const type = resolveSchemaType(schema);
  if (type === "object" && schema.properties) {
    return collectDefaultParams(schema);
  }
  if (type === "array") return [];
  return undefined;
}

export function collectDefaultParams(schema?: JsonSchema): Record<string, unknown> {
  const properties = schema?.properties ?? {};
  const defaults: Record<string, unknown> = {};

  for (const [key, fieldSchema] of Object.entries(properties)) {
    const value = getDefaultValue(fieldSchema);
    if (value !== undefined) {
      defaults[key] = value;
    }
  }

  return defaults;
}

export function normalizeSkillToken(value: string): string {
  return value.trim().toLowerCase().replace(/[\s-]+/g, "_");
}

export function canonicalizeSkillName(rawSkill: string, knownSkillNames: string[] = []): string {
  const normalizedRaw = normalizeSkillToken(rawSkill);
  if (!normalizedRaw) return rawSkill;
  if (knownSkillNames.length === 0) return normalizedRaw;

  const exact = knownSkillNames.find((name) => name === rawSkill);
  if (exact) return exact;

  const normalizedMatch = knownSkillNames.find((name) => normalizeSkillToken(name) === normalizedRaw);
  return normalizedMatch ?? normalizedRaw;
}

export function prettifySkillName(skillName: string): string {
  return skillName.replace(/_/g, " ");
}

