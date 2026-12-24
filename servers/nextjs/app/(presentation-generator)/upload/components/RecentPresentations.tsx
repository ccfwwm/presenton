"use client";

import { useEffect, useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { useTemplateSummaries } from "../../hooks/useTemplateSummaries";
import { TemplateThumbnailPreview } from "../../components/TemplateListUi";
import { DashboardApi, type PresentationResponse } from "../../services/api/dashboard";

const SlideCover = dynamic(() => import("../../components/SlideCover"), { ssr: false });

export default function RecentPresentations() {
  const t = useTranslations("upload.history");
  const nav = useTranslations("nav");
  const { defaultTemplates, customTemplates } = useTemplateSummaries();
  const featured = [...customTemplates, ...defaultTemplates].slice(0, 3);
  const [items, setItems] = useState<PresentationResponse[]>([]);

  useEffect(() => {
    let active = true;
    void DashboardApi.getPresentations("v2-standard", { recent: 4 })
      .then((presentations) => { if (active) setItems(presentations.slice(0, 4)); })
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
          <Link
            key={item.id}
            href={{ pathname: "/presentation", query: { id: item.id, type: item.generation_mode || item.type || "standard" } }}
            className="group min-w-0 overflow-hidden rounded-xl border border-[#E4E4EC] bg-white transition hover:border-violet-400 hover:shadow-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-violet-500"
          >
            <div className="relative isolate aspect-video overflow-hidden border-b border-[#EDEEEF] bg-[#F6F6F9]">
              {item.slides?.[0] ? (
                <SlideCover slide={item.slides[0]} fonts={item.fonts} version={item.version} />
              ) : (
                <span className="grid h-full place-items-center text-sm text-[#77787C]">暂无封面</span>
              )}
              {item.n_slides > 0 && (
                <span className="absolute bottom-2 end-2 z-40 rounded-md bg-black/65 px-2 py-1 text-xs text-white">{item.n_slides} 页</span>
              )}
            </div>
            <div className="px-4 py-3">
              <p className="truncate text-sm font-semibold text-[#191919] group-hover:text-violet-600">{item.title || t("untitled")}</p>
              <p className="mt-1 text-xs text-[#77787C]">{new Date(item.updated_at || item.created_at).toLocaleDateString()}</p>
            </div>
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
