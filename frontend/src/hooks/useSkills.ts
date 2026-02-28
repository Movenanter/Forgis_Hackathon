import { useCallback, useEffect, useMemo, useState } from "react";

import { fetchSkills } from "@/api/flowApi";
import type { SkillInfo } from "@/types";

export function useSkills() {
  const [skills, setSkills] = useState<SkillInfo[]>([]);
  const [skillsError, setSkillsError] = useState<string | null>(null);

  const refreshSkills = useCallback(() => {
    return fetchSkills()
      .then((result) => {
        setSkills(result);
        setSkillsError(null);
      })
      .catch((err) => {
        setSkills([]);
        setSkillsError(err instanceof Error ? err.message : "Failed to load skills");
      });
  }, []);

  useEffect(() => {
    void refreshSkills();
  }, [refreshSkills]);

  useEffect(() => {
    if (!skillsError) return;
    const timer = window.setTimeout(() => {
      void refreshSkills();
    }, 2500);
    return () => window.clearTimeout(timer);
  }, [refreshSkills, skillsError]);

  useEffect(() => {
    const onFocus = () => {
      if (skills.length === 0) {
        void refreshSkills();
      }
    };
    window.addEventListener("focus", onFocus);
    return () => window.removeEventListener("focus", onFocus);
  }, [refreshSkills, skills.length]);

  const skillsByName = useMemo(
    () => Object.fromEntries(skills.map((skill) => [skill.name, skill])),
    [skills],
  );

  return {
    skills,
    skillsByName,
    skillsError,
    refreshSkills,
  };
}

