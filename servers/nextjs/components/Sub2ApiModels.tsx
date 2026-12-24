"use client";

import { useEffect, useState } from "react";
import { useTranslations } from "next-intl";
import { useDispatch } from "react-redux";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { setLLMConfig } from "@/store/slices/userConfig";
import { getApiUrl } from "@/utils/api";

type Kind = "text" | "image";
type Effort = "none" | "minimal" | "low" | "medium" | "high" | "xhigh" | "max";
type Model = {
  capability: Kind;
  reasoning_levels: Effort[];
  protocol: "anthropic" | "google" | "litellm" | "gemini" | "images" | "media";
  group_id: string;
  group_name: string;
  rate_multiplier?: number;
  image_price_1k?: number;
  id: string;
  name: string;
};
type Preferences = Record<`${Kind}_group_id` | `${Kind}_model`, string> & {
  reasoning_effort: "default" | Effort;
};
type Catalog = { models: Model[]; preferences: Preferences };

export function useSub2ApiModels(active: boolean) {
  const t = useTranslations("upload.advanced");
  const dispatch = useDispatch();
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [changed, setChanged] = useState(false);
  const [menuKey, setMenuKey] = useState<keyof Preferences | null>(null);

  useEffect(() => {
    setMenuKey(null);
    if (!active) return;
    const controller = new AbortController();
    setCatalog(null);
    setError("");
    setSaved(false);
    setChanged(false);
    void fetch(getApiUrl("/api/v1/auth/sub2api/models"), {
      credentials: "include", cache: "no-store", signal: controller.signal,
    }).then(async (response) => {
      if (!response.ok) throw new Error();
      const data: Catalog = await response.json();
      if (!controller.signal.aborted) setCatalog(data);
    }).catch(() => {
      if (!controller.signal.aborted) setError(t("modelsUnavailable"));
    });
    return () => controller.abort();
  }, [active, t]);

  const change = (preferences: Preferences) => {
    if (!catalog) return;
    const text = catalog.models.find((m) => m.capability === "text" &&
      m.group_id === preferences.text_group_id && m.id === preferences.text_model);
    if (preferences.reasoning_effort !== "default" && !text?.reasoning_levels.includes(preferences.reasoning_effort)) {
      preferences.reasoning_effort = "default";
    }
    setSaved(false);
    setChanged(true);
    setError("");
    setCatalog({ ...catalog, preferences });
  };

  const valid = !!catalog && (["text", "image"] as const).every((kind) => {
    const choices = catalog.models.filter((item) => item.capability === kind);
    if (!choices.length) return kind === "image";
    return choices.some((item) => item.group_id === catalog.preferences[`${kind}_group_id`]
      && item.id === catalog.preferences[`${kind}_model`]);
  });

  const save = async () => {
    if (!catalog || !changed) return true;
    if (!valid || saving) return false;
    setSaving(true);
    try {
      const { text_group_id, text_model, reasoning_effort } = catalog.preferences;
      const response = await fetch(getApiUrl("/api/v1/auth/sub2api/models"), {
        method: "PUT",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(catalog.models.some((m) => m.capability === "image")
          ? catalog.preferences : { text_group_id, text_model, reasoning_effort }),
      });
      if (!response.ok) throw new Error();
      const data = await response.json();
      dispatch(setLLMConfig(data.config));
      setChanged(false);
      setSaved(true);
      setError("");
      return true;
    } catch {
      setError(t("modelsSaveFailed"));
      return false;
    } finally {
      setSaving(false);
    }
  };
  return { catalog, change, saving, saved, error, changed, valid, save, menuKey, setMenuKey };
}

const trigger = "h-10 min-w-0 rounded-xl border-[#DBDBE1] bg-white px-3 text-start text-sm text-[#2C2B37] dark:text-zinc-100 shadow-none focus:ring-violet-500 [&>span]:truncate [&>svg]:shrink-0";
const menu = "z-[120] max-h-[min(20rem,var(--radix-select-content-available-height))] max-w-[calc(100vw-2rem)] rounded-xl bg-white text-[#2C2B37] dark:text-zinc-100";

export function Sub2ApiModels({ state }: { state: ReturnType<typeof useSub2ApiModels> }) {
  const t = useTranslations("settings.account");
  const advanced = useTranslations("settings.providers.advanced");
  const { catalog, change, saving, error, menuKey, setMenuKey } = state;
  if (!catalog) return <p role="status" className="text-xs text-[#6B7280]">{error || t("loadingModels")}</p>;
  const { models, preferences } = catalog;
  const protocols = {
    anthropic: "Claude", google: "Gemini", litellm: t("openaiCompatible"),
    gemini: "Gemini", images: t("syncImages"), media: t("asyncImages"),
  };

  return (
    <div className="grid min-w-0 gap-4">
      {(["text", "image"] as const).map((kind) => {
        const isText = kind === "text";
        const groupLabel = t(isText ? "textGroup" : "imageGroup");
        const modelLabel = t(isText ? "textModel" : "imageModel");
        const groupKey = `${kind}_group_id` as const;
        const modelKey = `${kind}_model` as const;
        const options = models.filter((m) => m.capability === kind);
        const groups = new Map(options.map((m) => [m.group_id, m]));
        const group = groups.get(preferences[groupKey]);
        const choices = options.filter((m) => m.group_id === group?.group_id);
        const selected = choices.find((m) => m.id === preferences[modelKey]);
        const price = (m: Model) => isText
          ? (m.rate_multiplier != null ? `${m.rate_multiplier}×` : "")
          : (m.image_price_1k != null ? `$${m.image_price_1k}/1K` : "");
        if (!groups.size) return <p key={kind} className="text-xs text-[#6B7280]">{t(isText ? "noText" : "noImage")}</p>;
        return (
          <div key={kind} className="grid min-w-0 gap-2 sm:grid-cols-2 sm:gap-3">
            <div className="grid min-w-0 gap-1.5">
              <div className="flex items-center justify-between text-xs font-medium text-[#3A3A3A]">
                {groupLabel}
                {group && <span className="text-[#6847F4]">{price(group)}</span>}
              </div>
              <Select open={menuKey === groupKey} onOpenChange={(open) => setMenuKey(open ? groupKey : null)}
                disabled={saving} value={group?.group_id || ""} onValueChange={(id) => {
                const members = options.filter((m) => m.group_id === id);
                const model = members.find((m) => m.id === preferences[modelKey]) ?? members[0];
                change({ ...preferences, [groupKey]: id, [modelKey]: model.id });
              }}>
                <SelectTrigger aria-label={groupLabel} className={trigger}>
                  <SelectValue placeholder={t("selectGroup")}>{group?.group_name}</SelectValue>
                </SelectTrigger>
                <SelectContent className={menu}>
                  {Array.from(groups.values(), (m) => (
                    <SelectItem key={m.group_id} value={m.group_id}>
                      {m.group_name}{price(m) && <span className="ms-2 text-xs text-[#6B7280]">{price(m)}</span>}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="grid min-w-0 gap-1.5">
              <div className="flex items-center justify-between text-xs font-medium text-[#3A3A3A]">
                {modelLabel}
                {selected && <span className="text-[#6B7280]">{protocols[selected.protocol]}</span>}
              </div>
              <Select open={menuKey === modelKey} onOpenChange={(open) => setMenuKey(open ? modelKey : null)}
                disabled={saving || !group} value={selected?.id || ""}
                onValueChange={(id) => change({ ...preferences, [modelKey]: id })}>
                <SelectTrigger aria-label={modelLabel} className={trigger} title={selected?.id}>
                  <SelectValue placeholder={t("selectModel")} />
                </SelectTrigger>
                <SelectContent className={menu}>
                  {choices.map((m) => <SelectItem key={m.id} value={m.id}>{m.name}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
            {isText && selected && (
              <>
                <div className="grid min-w-0 gap-1.5">
                  <span className="text-xs font-medium text-[#3A3A3A] dark:text-zinc-200">{advanced("reasoningEffort")}</span>
                  <Select open={menuKey === "reasoning_effort"} onOpenChange={(open) => setMenuKey(open ? "reasoning_effort" : null)}
                    value={preferences.reasoning_effort} disabled={saving || !selected.reasoning_levels.length}
                    onValueChange={(value: Preferences["reasoning_effort"]) => change({ ...preferences, reasoning_effort: value })}>
                    <SelectTrigger className={trigger} aria-label={advanced("reasoningEffort")}>
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent className={menu}>
                      <SelectItem value="default">{t("autoEffort")}</SelectItem>
                      {selected.reasoning_levels.map(level => (
                        <SelectItem key={level} value={level}>{advanced(`reasoningEffortOptions.${level}`)}</SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <p className="self-end text-xs leading-relaxed text-[#6B7280] dark:text-zinc-400 sm:pb-1">
                  {!selected.reasoning_levels.length ? t("autoOnly") : t("effortHint")}
                </p>
              </>
            )}
          </div>
        );
      })}
      {error && <p role="alert" className="text-xs text-red-600 dark:text-red-400">{error}</p>}
    </div>
  );
}
