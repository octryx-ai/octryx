import { useCallback, useEffect, useState } from "react";

import { loadCategories, loadSkills } from "./skillCatalogApi";
import { refusalText } from "./skillCatalogModel";
import type { CategoryCatalog, SkillList } from "./skillCatalogTypes";

/** The skills and their category tree, loaded together; a failed reload keeps what is shown. */
export function useSkillCatalog() {
  const [list, setList] = useState<SkillList | null>(null);
  const [categories, setCategories] = useState<CategoryCatalog | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [skills, tree] = await Promise.all([loadSkills(), loadCategories()]);
      setList(skills as SkillList);
      setCategories(tree as CategoryCatalog);
      setProblem(null);
    } catch (error) {
      setProblem(refusalText(error));
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  return { list, categories, problem, load };
}
