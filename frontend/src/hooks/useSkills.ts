import { useEffect, useMemo, useState } from "react";

import { fetchSkills } from "@/api/flowApi";
import type { SkillInfo } from "@/types";

export function useSkills() {
  const [skills, setSkills] = useState<SkillInfo[]>([]);
  const [skillsError, setSkillsError] = useState<string | null>(null);

  useEffect(() => {
    fetchSkills()
      .then((result) => {
        setSkills(result);
        setSkillsError(null);
      })
      .catch((err) => {
        setSkills([]);
        setSkillsError(err instanceof Error ? err.message : "Failed to load skills");
      });
  }, []);

  const skillsByName = useMemo(
    () => Object.fromEntries(skills.map((skill) => [skill.name, skill])),
    [skills],
  );

  return {
    skills,
    skillsByName,
    skillsError,
  };
}

