"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { useTemplateSummaries } from "../../hooks/useTemplateSummaries";
import { TemplateThumbnailPreview } from "../../components/TemplateListUi";
import { DashboardApi, type PresentationResponse } from "../../services/api/dashboard";

export default function RecentPresentations() {
  const t = useTranslations("upload.history");
  const nav = useTranslations("nav");
  const { defaultTemplates, customTemplates } = useTemplateSummaries();
  const featured = [...customTemplates, ...defaultTemplates].slice(0, 3);
  const [items, setItems] = useState<PresentationResponse[]>([]);

  useEffect(() => {
    let active = true;
    void DashboardApi.getPresentations("v2-standard", { includeSlides: false })
      .then((presentations) => { if (active) setItems([...presentations].sort((a, b) => Date.parse(b.updated_at || b.created_at) - Date.parse(a.updated_at || a.created_at)).slice(0, 4)); })
      .catch(() => { if (active) setItems([]); });
    return () => { active = false; };
  }, []);

  return (
    <>
    {items.length > 0 && <section className="motion-enter mx-auto mt-12 w-full max-w-[742px] px-4" aria-labelledby="recent-presentations-heading">
      <div className="mb-4 flex items-center justify-between">
        <h2 id="recent-presentations-heading" className="font-syne text-lg font-semibold text-[#191919]">{t("title")}</h2>
        <Link href="/dashboard" className="text-sm font-medium text-[#6847F4] hover:underline">{t("more")}</Link>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        {items.map((item) => (
          <Link key={item.id} href={"/presentation?id=" + encodeURIComponent(item.id) + "&type=" + (item.generation_mode || item.type || "standard")} className="flex min-h-20 flex-col justify-center rounded-xl border border-[#EDEEEF] bg-white px-4 py-3 transition hover:border-[#C9BDFB] hover:shadow-sm">
            <span className="truncate text-sm font-semibold text-[#191919]">{item.title || t("untitled")}</span>
            <span className="mt-1 text-xs text-[#77787C]">{new Date(item.updated_at || item.created_at).toLocaleDateString()}</span>
          </Link>
        ))}
      </div>
    </section>}
    <section className="motion-enter mx-auto mt-9 w-full max-w-[742px] px-4" aria-labelledby="featured-templates-heading">
      <div className="mb-4 flex items-center justify-between">
        <h2 id="featured-templates-heading" className="text-lg font-semibold text-[#191919]">{nav("templates")}</h2>
        <Link href="/templates" className="text-sm font-medium text-[#6847F4] hover:underline">{t("more")}</Link>
      </div>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        {featured.map((template) => (
          <Link key={template.id} href={"/template-preview?templateV2Id=" + encodeURIComponent(template.id)}
            className="group min-w-0 rounded-xl focus-visible:ring-2 focus-visible:ring-violet-500">
            <div className="aspect-video overflow-hidden rounded-xl border border-[#EDEEEF] transition group-hover:border-violet-400">
              <TemplateThumbnailPreview thumbnail={template.thumbnail} templateName={template.name} selectionPage flush />
            </div>
            <span className="mt-2 block truncate text-sm font-medium">{template.name}</span>
          </Link>
        ))}
      </div>
    </section>
    </>
  );
}
