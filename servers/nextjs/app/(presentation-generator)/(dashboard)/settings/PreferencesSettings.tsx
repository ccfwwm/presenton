import LocaleSwitcher from "@/components/LocaleSwitcher";
import { useTheme } from "next-themes";
import { useTranslations } from "next-intl";
import { Moon, Sun } from "lucide-react";

const PreferencesSettings = () => {
  const { theme, setTheme } = useTheme();
  const t = useTranslations("settings.preferencesTheme");
  return (
    <div className="w-full space-y-6">
      <div className="bg-[#F9F8F8] p-7 rounded-[20px]">
        <LocaleSwitcher />
      </div>
      <div className="flex items-center justify-between rounded-[20px] bg-[#F9F8F8] p-7">
        <div>
          <h3 className="text-sm font-semibold text-[#191919]">{t("title")}</h3>
          <p className="mt-1 text-xs text-[#6B7280]">{t("description")}</p>
        </div>
        <button type="button" aria-pressed={theme === "dark"} onClick={() => setTheme(theme === "dark" ? "light" : "dark")} className="inline-flex items-center gap-2 rounded-full border border-[#EDEEEF] bg-white px-4 py-2 text-sm font-medium text-[#191919] transition hover:border-[#C9BDFB]">
          {theme === "dark" ? <Sun className="h-4 w-4" aria-hidden="true" /> : <Moon className="h-4 w-4" aria-hidden="true" />}
          {theme === "dark" ? t("light") : t("dark")}
        </button>
      </div>
    </div>
  );
};

export default PreferencesSettings;
