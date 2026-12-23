"use client";

import { useEffect, useState } from "react";
import { formatSub2ApiBalance, loadSub2ApiAccount, type Sub2ApiAccount } from "@/utils/sub2apiAccount";
import Link from "next/link";
import Image from "next/image";
import { useSelector } from "react-redux";
import { useTranslations } from "next-intl";
import type { RootState } from "@/store/store";
import { IMAGE_PROVIDERS, LLM_PROVIDERS } from "@/utils/providerConstants";
import Wrapper from "@/components/Wrapper";

export default function GenerateHeader() {
  const t = useTranslations("upload.header");
  const account = useTranslations("settings.account");
  const isMember = useSelector((state: RootState) => state.userConfig.role === "user");
  const config = useSelector((state: RootState) => state.userConfig.llm_config);
  const [stars, setStars] = useState<number | null>(null);
  const [accountInfo, setAccountInfo] = useState<Sub2ApiAccount | null>(null);
  const providers = [LLM_PROVIDERS[config.LLM || "openai"], config.DISABLE_IMAGE_GENERATION ? undefined : IMAGE_PROVIDERS[config.IMAGE_PROVIDER || ""]].filter((provider) => Boolean(provider?.icon));

  useEffect(() => {
    void loadSub2ApiAccount().then(setAccountInfo);
    const controller = new AbortController();
    fetch("/api/github-stars", { signal: controller.signal }).then((response) => response.ok ? response.json() : null).then((data) => { if (typeof data?.stars === "number") setStars(data.stars); }).catch(() => {});
    return () => controller.abort();
  }, []);

  return (
    <header className="h-[66px] bg-white">
      <Wrapper className="flex h-full items-center justify-between gap-3 px-4 sm:px-10 lg:px-20">
        <Link href="/dashboard" aria-label={t("dashboardAria")} className="shrink-0 rounded-full focus-visible:ring-2 focus-visible:ring-[#7A5AF8]"><Image src="/logo-with-bg.png" alt="Presenton" width={40} height={41} /></Link>
        <div className="flex h-[42px] items-center gap-2 rounded-xl border border-[#EDEEEF] bg-white px-2 font-syne text-sm text-[#191919] sm:gap-3 sm:px-3">
          <Link href="/settings" aria-label={accountInfo?.email || (isMember ? account("account") : t("configureAria"))} className="max-w-[190px] truncate rounded-full px-1.5 py-1.5 font-medium hover:bg-[#F8F8FA] focus-visible:ring-2 focus-visible:ring-[#7A5AF8]">
            <span className="truncate">{accountInfo?.email || accountInfo?.username || (isMember ? account("account") : config.LLM === "presenton" ? t("presenton") : t("byok"))}</span>
          </Link>
          <span className="hidden h-5 w-px bg-[#EDEEEF] sm:block" aria-hidden="true" />
          {accountInfo && <span className="whitespace-nowrap text-xs text-[#555]">余额 ¥{formatSub2ApiBalance(accountInfo.balance)}</span>}
          {accountInfo?.recharge_url && <a href={accountInfo.recharge_url} target="_blank" rel="noreferrer" className="whitespace-nowrap rounded-full bg-[#7A5AF8] px-2.5 py-1.5 text-xs font-semibold text-white hover:bg-[#6845df]">充值</a>}
        </div>
      </Wrapper>
    </header>
  );
}


