"use client";

import { UserRound } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import { Sub2ApiModels, useSub2ApiModels } from "@/components/Sub2ApiModels";
import { useTheme } from "next-themes";
import { Moon, Sun } from "lucide-react";
import { openRecharge, formatSub2ApiBalance, loadSub2ApiAccount, type Sub2ApiAccount } from "@/utils/sub2apiAccount";

import LogoutButton from "@/components/Auth/LogoutButton";

type UserAccountSettingsProps = {
  username: string;
};

export default function UserAccountSettings({
  username,
}: UserAccountSettingsProps) {
  const t = useTranslations("settings.account");
  const tSettings = useTranslations("settings");
  const tTheme = useTranslations("settings.preferencesTheme");
  const { theme, setTheme } = useTheme();
  const [accountInfo, setAccountInfo] = useState<Sub2ApiAccount | null>(null);
  const modelState = useSub2ApiModels(true);
  useEffect(() => {
    void loadSub2ApiAccount().then(setAccountInfo);
  }, []);

  return (
    <div className="relative flex h-screen flex-col overflow-hidden font-syne">
      <main className="mx-auto flex w-full gap-6 overflow-hidden">
        <aside
          className="hidden h-screen w-full xl:flex max-w-[230px] flex-col bg-[#F9FAFB] px-3 pt-[22px]"
          aria-label={t("ariaLabel")}
        >
          <p className="mt-[3.15rem] border-b border-[#E1E1E5] pb-3.5 text-xs font-medium text-black">
            {tSettings("filterBy")}
          </p>
          <div className="mt-6">
            <p className="pb-2.5 text-xs font-medium text-[#3A3A3A]">
              {t("account")}
            </p>
            <div
              className="flex w-full items-center gap-1.5 rounded-[6px] border border-[#D9D6FE] bg-[#F4F3FF] px-3 py-4"
              aria-current="page"
            >
              <div className="flex h-[18px] w-[18px] items-center justify-center rounded-full border border-[#EDEEEF] bg-white">
                <UserRound
                  className="h-3 w-3 text-[#5146E5]"
                  aria-hidden="true"
                />
              </div>
              <p className="text-xs font-medium text-[#191919]">
                {t("account")}
              </p>
            </div>
          </div>
        </aside>

        <div className="min-w-0 flex-1 overflow-y-auto pb-20 px-4">
          <div className="sticky end-0 top-0 z-50 mb-4 py-[28px] backdrop-blur">
            <h1 className="font-syne text-[28px] font-normal tracking-[-0.84px] text-black">
              {tSettings("heading")}
            </h1>
          </div>

          <section
            className="motion-enter max-w-3xl rounded-[12px] bg-[#F9F8F8] p-7"
            aria-labelledby="account-heading"
          >
            <h2
              id="account-heading"
              className="text-sm font-semibold text-[#191919]"
            >
              {t("account")}
            </h2>
            <p className="mt-1 text-xs leading-relaxed text-[#6B7280]">
              {t("review")}
            </p>

            <div className="mt-6 rounded-[12px] border border-[#EDEEEF] bg-white p-6">
              <div className="flex items-center gap-4">
                <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-[4px] bg-[#F4F3FF]">
                  <UserRound
                    className="h-5 w-5 text-[#5146E5]"
                    aria-hidden="true"
                  />
                </div>
                <div className="min-w-0">
                  <p className="text-xs font-medium text-[#77787C]">
                    {t("signedInAs")}
                  </p>
                  <p className="mt-1 truncate text-sm font-semibold text-[#191919]">
                    {accountInfo?.username || accountInfo?.email || username}
                    {accountInfo?.username && accountInfo.email && accountInfo.email !== accountInfo.username &&
                      <span className="block truncate text-xs font-normal">{accountInfo.email}</span>}
                  </p>
                  {accountInfo && <div className="mt-3 flex flex-wrap items-center gap-3 text-xs text-[#555]"><span>余额 ${formatSub2ApiBalance(accountInfo.balance)}</span>{accountInfo.recharge_url && <a href={accountInfo.recharge_url} onClick={openRecharge} className="rounded-full bg-[#7C51F8] px-3 py-1.5 font-semibold text-white hover:bg-[#6d46e6]">充值</a>}</div>}
                </div>
              </div>

              <div className="mt-6 border-t border-[#EDEEEF] pt-6">
                <p className="text-sm font-semibold text-[#191919]">
                  {tSettings("signOut")}
                </p>
                <p className="mt-1 text-xs leading-relaxed text-[#6B7280]">
                  {t("signOutBody")}
                </p>
                <LogoutButton
                  label={tSettings("signOut")}
                  className="motion-press mt-4 inline-flex w-full items-center justify-center gap-2 rounded-[58px] border border-[#EDEEEF] bg-[#7C51F8] px-5 py-3 text-xs font-semibold text-white hover:bg-[#6d46e6] disabled:cursor-not-allowed disabled:opacity-60 sm:w-auto"
                />
              </div>
            </div>
          </section>

          <section className="motion-enter mt-5 max-w-3xl rounded-[12px] bg-[#F9F8F8] p-7" aria-labelledby="model-settings-heading">
            <h2 id="model-settings-heading" className="text-sm font-semibold text-[#191919]">{t("modelsTitle")}</h2>
            <p className="mt-1 text-xs leading-relaxed text-[#6B7280]">{t("modelsDescription")}</p>
            <div className="mt-5 grid gap-4">
              <Sub2ApiModels state={modelState} />
              <button
                type="button"
                disabled={modelState.saving || !modelState.valid || !modelState.changed}
                onClick={() => void modelState.save()}
                className="w-fit rounded-full bg-[#7C51F8] px-4 py-2 text-xs font-semibold text-white transition hover:bg-[#6d46e6] disabled:opacity-50"
              >
                {modelState.saving ? t("savingModels") : t("saveModels")}
              </button>
              {modelState.saved && <p role="status" className="text-sm text-emerald-600 dark:text-emerald-400">{tSettings("savedTitle")}</p>}
            </div>
          </section>

          <section className="mt-5 flex max-w-3xl items-center justify-between rounded-[12px] bg-[#F9F8F8] p-7">
            <div>
              <h2 className="text-sm font-semibold text-[#191919]">{tTheme("title")}</h2>
              <p className="mt-1 text-xs text-[#6B7280]">{tTheme("description")}</p>
            </div>
            <button type="button" aria-pressed={theme === "dark"} onClick={() => setTheme(theme === "dark" ? "light" : "dark")} className="inline-flex items-center gap-2 rounded-full border border-[#EDEEEF] bg-white px-4 py-2 text-sm font-medium text-[#191919] transition hover:border-[#C9BDFB]">
              {theme === "dark" ? <Sun className="h-4 w-4" aria-hidden="true" /> : <Moon className="h-4 w-4" aria-hidden="true" />}
              {theme === "dark" ? tTheme("light") : tTheme("dark")}
            </button>
          </section>
        </div>
      </main>
    </div>
  );
}

