export type Sub2ApiAccount = {
  username: string | null;
  email: string | null;
  balance: number | string | null;
  recharge_url: string | null;
  workbench_url?: string | null;
};

export async function loadSub2ApiAccount(): Promise<Sub2ApiAccount | null> {
  try {
    const response = await fetch("/api/v1/auth/sub2api/account", {
      credentials: "include",
      cache: "no-store",
    });
    if (!response.ok) return null;
    return (await response.json()) as Sub2ApiAccount;
  } catch {
    return null;
  }
}

export function openRecharge(event: MouseEvent<HTMLAnchorElement>) {
  if (window.parent === window) return;
  event.preventDefault();
  window.parent.postMessage({ type: "creative-studio:purchase" }, event.currentTarget.origin);
}

export function openWorkbench(event: MouseEvent<HTMLAnchorElement>) {
  if (window.parent === window) return;
  event.preventDefault();
  window.parent.postMessage({ type: "creative-studio:workbench" }, event.currentTarget.origin);
}

export function formatSub2ApiBalance(balance: Sub2ApiAccount["balance"]): string {
  if (balance === null || balance === undefined || balance === "") return "--";
  const value = Number(balance);
  return Number.isFinite(value) ? value.toFixed(2) : String(balance);
}
import type { MouseEvent } from "react";

