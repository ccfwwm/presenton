"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { DashboardApi, type PresentationResponse } from "../../services/api/dashboard";

export default function RecentPresentations() {
  const t = useTranslations("upload.history");
  const [items, setItems] = useState<PresentationResponse[]>([]);

  useEffect(() => {
    let active = true;
    void DashboardApi.getPresentations("v2-standard")
      .then((presentations) => { if (active) setItems(presentations.slice(0, 4)); })
      .catch(() => { if (active) setItems([]); });
    return () => { active = false; };
  }, []);

  if (!items.length) return null;

  return (
    <section className="motion-enter mx-auto mt-12 w-full max-w-[742px] px-4" aria-labelledby="recent-presentations-heading">
      <div className="mb-4 flex items-center justify-between">
        <h2 id="recent-presentations-heading" className="font-syne text-lg font-semibold text-[#191919]">{t("title")}</h2>
        <Link href="/dashboard" className="text-sm font-medium text-[#6847F4] hover:underline">{t("more")}</Link>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        {items.map((item) => (
          <Link key={item.id} href={"/presentation?id=" + encodeURIComponent(item.id) + "&type=" + (item.generation_mode || item.type || "standard")} className="flex min-h-20 flex-col justify-center rounded-xl border border-[#EDEEEF] bg-white px-4 py-3 transition hover:border-[#C9BDFB] hover:shadow-sm">
            <span className="truncate text-sm font-semibold text-[#191919]">{item.title || t("untitled")}</span>
            <span className="mt-1 text-xs text-[#77787C]">{new Date(item.created_at).toLocaleDateString()}</span>
          </Link>
        ))}
      </div>
    </section>
  );
}
