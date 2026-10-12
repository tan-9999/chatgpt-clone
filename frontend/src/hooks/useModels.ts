"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { ModelInfo } from "@/lib/types";

let cache: Promise<ModelInfo[]> | null = null; // models rarely change; fetch once per page load

export function useModels() {
  const [models, setModels] = useState<ModelInfo[]>([]);

  useEffect(() => {
    let cancelled = false;
    cache ??= api.listModels();
    cache
      .then((m) => {
        if (!cancelled) setModels(m);
      })
      .catch(() => {
        cache = null;
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return models;
}
