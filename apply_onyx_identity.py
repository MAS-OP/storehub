#!/usr/bin/env python3
"""
apply_onyx_identity.py  --  StoreHub: Onyx identity for login / create / admin.

Run from the project root (the folder that contains package.json):

    python3 apply_onyx_identity.py --dry-run   # show the plan, write nothing
    python3 apply_onyx_identity.py             # apply (backs up first)
    python3 apply_onyx_identity.py --check     # apply, then run `tsc --noEmit`
    python3 apply_onyx_identity.py --restore   # undo the latest run

All edits are validated in memory first: if any anchor text is missing the
script aborts before touching a single file. Backups go to .onyx-backup/<time>/.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path.cwd()
BACKUP_ROOT = ROOT / ".onyx-backup"

# --------------------------------------------------------------------------
# New files (written as-is; overwritten only when content differs)
# --------------------------------------------------------------------------
NEW_FILES: dict[str, str] = {}

NEW_FILES["types/onyx.ts"] = r'''export type OnyxLocale = "ar" | "en";

export interface OnyxNavItem {
  readonly href: string; // locale-less path, e.g. "/dashboard/orders"
  readonly label: string; // already translated by the caller
}
'''

NEW_FILES["lib/onyx/tokens.ts"] = r'''export const ONYX_FONT = "'Readex Pro', system-ui, sans-serif";
export const ONYX_PILL = "bg-neutral-900/90 backdrop-blur";
'''

NEW_FILES["lib/onyx/locale.ts"] = r'''import type { OnyxLocale } from "@/types/onyx";

const LOCALE_PREFIX = /^\/(ar|en)(?=\/|$)/;

export function toOnyxLocale(value: string): OnyxLocale {
  return value === "en" ? "en" : "ar";
}

export function stripLocale(pathname: string): string {
  return pathname.replace(LOCALE_PREFIX, "") || "/";
}

// Same /{locale}/... convention OnyxHero already uses for its links
export function switchLocalePath(pathname: string, target: OnyxLocale): string {
  const rest = stripLocale(pathname);
  return rest === "/" ? `/${target}` : `/${target}${rest}`;
}
'''

NEW_FILES["components/preview/onyx/OnyxFontLink.tsx"] = r'''// Same scoped font load as app/[locale]/preview/onyx/page.tsx
export default function OnyxFontLink(): React.JSX.Element {
  return (
    <link
      rel="stylesheet"
      href="https://fonts.googleapis.com/css2?family=Readex+Pro:wght@300;400;500;600;700&display=swap"
    />
  );
}
'''

NEW_FILES["components/preview/onyx/OnyxLogo.tsx"] = r'''import { ONYX_PILL } from "@/lib/onyx/tokens";

export default function OnyxLogo(): React.JSX.Element {
  return (
    <span className={`flex items-center gap-2 rounded-full py-3 ps-4 pe-6 ${ONYX_PILL}`}>
      <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" aria-hidden="true">
        <path
          d="M3.5 8.5 5 4h14l1.5 4.5M3.5 8.5h17M3.5 8.5v10.5a1 1 0 0 0 1 1h15a1 1 0 0 0 1-1V8.5M9 20v-6h6v6"
          stroke="#ffffff"
          strokeWidth="1.6"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
      <span className="text-sm font-normal tracking-tight text-white">StoreHub</span>
    </span>
  );
}
'''

NEW_FILES["components/preview/onyx/OnyxLocaleToggle.tsx"] = r'''"use client";

import { usePathname } from "next/navigation";
import { useLocale } from "next-intl";
import { switchLocalePath, toOnyxLocale } from "@/lib/onyx/locale";
import { ONYX_PILL } from "@/lib/onyx/tokens";
import type { OnyxLocale } from "@/types/onyx";

// Plain <a> on purpose (same as LocaleSwitcher): a full navigation always
// loads the requested locale.
export default function OnyxLocaleToggle(): React.JSX.Element {
  const locale = toOnyxLocale(useLocale());
  const pathname = usePathname() ?? "/";
  const target: OnyxLocale = locale === "ar" ? "en" : "ar";

  return (
    <a
      href={switchLocalePath(pathname, target)}
      hrefLang={target}
      className={`rounded-full px-4 py-3 text-xs text-neutral-300 transition-colors hover:text-white ${ONYX_PILL}`}
    >
      {target.toUpperCase()}
    </a>
  );
}
'''

NEW_FILES["components/preview/onyx/OnyxPanel.tsx"] = r'''interface OnyxPanelProps {
  children: React.ReactNode;
  className?: string; // caller owns padding/width
}

export default function OnyxPanel({ children, className = "" }: OnyxPanelProps): React.JSX.Element {
  return (
    <div className={`rounded-3xl bg-neutral-900/90 backdrop-blur ${className}`}>{children}</div>
  );
}
'''

NEW_FILES["components/preview/onyx/OnyxCard.tsx"] = r'''import OnyxPanel from "@/components/preview/onyx/OnyxPanel";

interface OnyxCardProps {
  title: string;
  subtitle?: string;
  footer?: React.ReactNode;
  children: React.ReactNode;
}

export default function OnyxCard({ title, subtitle, footer, children }: OnyxCardProps): React.JSX.Element {
  return (
    <OnyxPanel className="w-full max-w-md p-8">
      <h1 className="text-3xl font-medium leading-tight tracking-tight text-white">{title}</h1>
      {subtitle ? <p className="mt-2 text-[15px] leading-snug text-white/70">{subtitle}</p> : null}
      <div className="mt-8 flex flex-col gap-5">{children}</div>
      {footer ? <div className="mt-6 text-center text-sm text-neutral-400">{footer}</div> : null}
    </OnyxPanel>
  );
}
'''

NEW_FILES["components/preview/onyx/OnyxField.tsx"] = r'''"use client";

import { forwardRef, useId, useState } from "react";
import { useTranslations } from "next-intl";

interface OnyxFieldProps extends Omit<React.InputHTMLAttributes<HTMLInputElement>, "id"> {
  label: string;
  error?: string;
}

// Latin-content inputs stay LTR even on RTL pages
const LTR_TYPES: ReadonlySet<string> = new Set(["email", "password", "url", "tel"]);

const OnyxField = forwardRef<HTMLInputElement, OnyxFieldProps>(function OnyxField(
  { label, error, type = "text", className = "", ...rest },
  ref,
): React.JSX.Element {
  const id = useId();
  const errorId = `${id}-error`;
  const t = useTranslations("OnyxCommon");
  const [visible, setVisible] = useState<boolean>(false);
  const isPassword = type === "password";

  return (
    <div className="flex flex-col gap-2">
      <label htmlFor={id} className="text-sm text-neutral-300">
        {label}
      </label>
      <div className="relative">
        <input
          ref={ref}
          id={id}
          type={isPassword && visible ? "text" : type}
          dir={LTR_TYPES.has(type) ? "ltr" : undefined}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? errorId : undefined}
          className={`w-full rounded-full bg-neutral-800/80 px-5 py-3 text-sm text-white outline-none ring-1 transition placeholder:text-neutral-500 ${
            error ? "ring-red-400/70" : "ring-white/10 focus:ring-white/40"
          } ${isPassword ? "pr-14" : ""} ${className}`}
          {...rest}
        />
        {isPassword ? (
          // Physical right-4/pr-14: password inputs are forced LTR above
          <button
            type="button"
            onClick={() => setVisible((v) => !v)}
            aria-label={visible ? t("hidePassword") : t("showPassword")}
            className="absolute right-4 top-1/2 -translate-y-1/2 text-neutral-400 transition-colors hover:text-white"
          >
            <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" aria-hidden="true">
              <path
                d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z"
                stroke="currentColor"
                strokeWidth="1.4"
                strokeLinejoin="round"
              />
              <circle cx="12" cy="12" r="3" stroke="currentColor" strokeWidth="1.4" />
              {visible ? (
                <path d="M4 4l16 16" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
              ) : null}
            </svg>
          </button>
        ) : null}
      </div>
      {error ? (
        <p id={errorId} className="text-xs text-red-300">
          {error}
        </p>
      ) : null}
    </div>
  );
});

export default OnyxField;
'''

NEW_FILES["components/preview/onyx/OnyxButton.tsx"] = r'''"use client";

import { useTranslations } from "next-intl";

interface OnyxButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "ghost";
  loading?: boolean;
}

const VARIANTS: Record<NonNullable<OnyxButtonProps["variant"]>, string> = {
  primary: "bg-white text-black hover:bg-neutral-200",
  ghost: "bg-neutral-800 text-white hover:bg-neutral-700",
};

export default function OnyxButton({
  variant = "primary",
  loading = false,
  disabled,
  type = "submit",
  className = "",
  children,
  ...rest
}: OnyxButtonProps): React.JSX.Element {
  const t = useTranslations("OnyxCommon");

  return (
    <button
      type={type}
      disabled={disabled || loading}
      aria-busy={loading}
      className={`inline-flex w-full items-center justify-center rounded-full px-6 py-3 text-sm font-normal transition-colors disabled:cursor-not-allowed disabled:opacity-60 ${VARIANTS[variant]} ${className}`}
      {...rest}
    >
      {loading ? t("loading") : children}
    </button>
  );
}
'''

NEW_FILES["components/preview/onyx/OnyxAlert.tsx"] = r'''interface OnyxAlertProps {
  tone: "error" | "success";
  children: React.ReactNode;
}

const TONES: Record<OnyxAlertProps["tone"], string> = {
  error: "bg-red-500/10 text-red-200 ring-red-400/30",
  success: "bg-emerald-500/10 text-emerald-200 ring-emerald-400/30",
};

export default function OnyxAlert({ tone, children }: OnyxAlertProps): React.JSX.Element {
  return (
    <div role="alert" className={`rounded-2xl px-4 py-3 text-sm ring-1 ${TONES[tone]}`}>
      {children}
    </div>
  );
}
'''

NEW_FILES["components/preview/onyx/OnyxShell.tsx"] = r'''"use client";

import Link from "next/link";
import { useLocale } from "next-intl";
import OnyxBackground from "@/components/preview/onyx/OnyxBackground";
import OnyxLocaleToggle from "@/components/preview/onyx/OnyxLocaleToggle";
import OnyxLogo from "@/components/preview/onyx/OnyxLogo";
import { toOnyxLocale } from "@/lib/onyx/locale";
import { ONYX_FONT } from "@/lib/onyx/tokens";

interface OnyxShellProps {
  children: React.ReactNode;
}

// For login / create: Onyx background + logo/locale pills + centered content
export default function OnyxShell({ children }: OnyxShellProps): React.JSX.Element {
  const locale = toOnyxLocale(useLocale());

  return (
    <main
      dir={locale === "ar" ? "rtl" : "ltr"}
      className="relative min-h-screen w-full overflow-hidden bg-black"
      style={{ fontFamily: ONYX_FONT }}
    >
      <OnyxBackground />
      <nav className="absolute inset-x-0 top-0 z-20 flex items-center justify-between px-6 pt-6 md:px-10">
        <Link href={`/${locale}`} aria-label="StoreHub">
          <OnyxLogo />
        </Link>
        <OnyxLocaleToggle />
      </nav>
      <div className="relative z-10 flex min-h-screen items-center justify-center px-6 py-28">
        {children}
      </div>
    </main>
  );
}
'''

# --------------------------------------------------------------------------
# Files removed when present (superseded: admin keeps its sidebar)
# --------------------------------------------------------------------------
DELETE_FILES = ["components/preview/onyx/OnyxDashboardShell.tsx"]

# --------------------------------------------------------------------------
# Full rewrites (logic unchanged; only the layout wrapper changes)
# --------------------------------------------------------------------------
LOGIN_LAYOUT = r'''import OnyxFontLink from "@/components/preview/onyx/OnyxFontLink";
import OnyxShell from "@/components/preview/onyx/OnyxShell";

export default function LoginLayout({
  children,
}: {
  children: React.ReactNode;
}): React.JSX.Element {
  return (
    <>
      <OnyxFontLink />
      <OnyxShell>{children}</OnyxShell>
    </>
  );
}
'''

CREATE_LAYOUT = r'''import { createClient } from '@/supabase/server'
import { redirect } from 'next/navigation'
import OnyxFontLink from '@/components/preview/onyx/OnyxFontLink'
import OnyxShell from '@/components/preview/onyx/OnyxShell'

type Props = {
  children: React.ReactNode
  params: Promise<{ locale: string }>
}

export default async function CreateLayout({ children, params }: Props) {
  const { locale } = await params
  const supabase = await createClient()
  const { data: { user } } = await supabase.auth.getUser()

  if (user) {
    const { data: store } = await supabase
      .from('stores')
      .select('id')
      .eq('owner_id', user.id)
      .limit(1)
      .maybeSingle()

    if (store) redirect(`/${locale}/admin`)
  }

  return (
    <>
      <OnyxFontLink />
      <OnyxShell>{children}</OnyxShell>
    </>
  )
}
'''

# --------------------------------------------------------------------------
# login/page.tsx patch
# --------------------------------------------------------------------------
LOGIN_OLD_IMPORT = 'import { Store, ArrowLeft, ArrowRight, Loader2, AlertCircle } from "lucide-react";'
LOGIN_NEW_IMPORT = r'''import { ArrowLeft, ArrowRight } from "lucide-react";
import OnyxAlert from "@/components/preview/onyx/OnyxAlert";
import OnyxButton from "@/components/preview/onyx/OnyxButton";
import OnyxCard from "@/components/preview/onyx/OnyxCard";
import OnyxField from "@/components/preview/onyx/OnyxField";'''

LOGIN_NEW_RETURN = r'''  return (
    <OnyxCard
      title={isAr ? "مرحباً بعودتك" : "Welcome back"}
      subtitle={isAr ? "سجّل الدخول لإدارة متجرك" : "Sign in to manage your store"}
      footer={
        <>
          {isAr ? "ليس لديك حساب؟ " : "Don't have an account? "}
          <Link
            href={`/${locale}/create`}
            className="text-white underline-offset-4 hover:underline"
          >
            {isAr ? "ابنِ متجرك الآن" : "Build your store"}
          </Link>
        </>
      }
    >
      <form onSubmit={handleSignIn} className="flex flex-col gap-5">
        <OnyxField
          label={isAr ? "البريد الإلكتروني" : "Email"}
          type="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          required
          autoComplete="email"
          placeholder={isAr ? "example@email.com" : "you@email.com"}
        />
        <OnyxField
          label={isAr ? "كلمة المرور" : "Password"}
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
          autoComplete="current-password"
          placeholder="••••••••"
        />
        {error ? <OnyxAlert tone="error">{error}</OnyxAlert> : null}
        <OnyxButton loading={loading}>
          {isAr ? "تسجيل الدخول" : "Sign in"}
          <Arrow className="ms-2 h-4 w-4" />
        </OnyxButton>
      </form>
    </OnyxCard>
  );
}
'''

# --------------------------------------------------------------------------
# create/page.tsx patch
# --------------------------------------------------------------------------
CREATE_OLD_IMPORT = '''import {
  Store, CheckCircle, ArrowLeft, ArrowRight,
  Loader2, AlertCircle, Sparkles, User,
} from "lucide-react";'''
CREATE_NEW_IMPORT = r'''import { CheckCircle, ArrowLeft, ArrowRight, Loader2, AlertCircle } from "lucide-react";
import OnyxAlert from "@/components/preview/onyx/OnyxAlert";
import OnyxButton from "@/components/preview/onyx/OnyxButton";
import OnyxCard from "@/components/preview/onyx/OnyxCard";
import OnyxField from "@/components/preview/onyx/OnyxField";'''
CREATE_ANCHOR = "  const stepIndex = steps.indexOf(step);\n\n  return (\n"

CREATE_NEW_RETURN = r'''  const title: Record<Step, string> = {
    auth: isAr ? "أنشئ حسابك" : "Create your account",
    info: isAr ? "معلومات متجرك" : "Store information",
    design: isAr ? "شخصية متجرك" : "Store identity",
    done: isAr ? "تم إنشاء متجرك! 🎉" : "Your store is live! 🎉",
  };
  const subtitle: string =
    step === "done"
      ? isAr
        ? `متجرك جاهز على ${form.subdomain}.storehub.sa`
        : `Your store is ready at ${form.subdomain}.storehub.sa`
      : isAr
        ? "ثلاث خطوات وتكون جاهزاً للبيع"
        : "Three steps and you're ready to sell";
  const errorAlert = error ? <OnyxAlert tone="error">{error}</OnyxAlert> : null;

  return (
    <div className="flex w-full max-w-md flex-col items-center gap-6">
      {step !== "done" && (
        <div className="flex items-center gap-2" aria-hidden="true">
          {["auth", "info", "design"].map((s, i) => (
            <div
              key={s}
              className={`h-1.5 rounded-full transition-all ${
                i <= stepIndex ? "w-8 bg-white" : "w-4 bg-neutral-700"
              }`}
            />
          ))}
        </div>
      )}

      <OnyxCard
        title={title[step]}
        subtitle={subtitle}
        footer={
          step === "auth" ? (
            <>
              {isAr ? "لديك حساب؟ " : "Have an account? "}
              <Link
                href={`/${locale}/login`}
                className="text-white underline-offset-4 hover:underline"
              >
                {isAr ? "تسجيل الدخول" : "Sign in"}
              </Link>
            </>
          ) : undefined
        }
      >
        {step === "auth" && (
          <form onSubmit={handleAuth} className="flex flex-col gap-5">
            <OnyxField
              label={isAr ? "البريد الإلكتروني" : "Email"}
              type="email"
              value={form.email}
              onChange={(e) => update("email", e.target.value)}
              required
              placeholder="you@email.com"
            />
            <OnyxField
              label={isAr ? "كلمة المرور" : "Password"}
              type="password"
              value={form.password}
              onChange={(e) => update("password", e.target.value)}
              required
              minLength={8}
              placeholder="8+ characters"
            />
            {errorAlert}
            <OnyxButton loading={loading}>
              {isAr ? "التالي" : "Next"}
              <Arrow className="ms-2 h-4 w-4" />
            </OnyxButton>
          </form>
        )}

        {step === "info" && (
          <form onSubmit={handleInfo} className="flex flex-col gap-5">
            <OnyxField
              label={isAr ? "اسم المتجر" : "Store name"}
              value={form.storeName}
              onChange={(e) => update("storeName", e.target.value)}
              required
              placeholder={isAr ? "متجر العطور" : "My Awesome Store"}
            />
            <OnyxField
              label={
                isAr
                  ? "اسم المتجر بالعربية (اختياري)"
                  : "Store name in Arabic (optional)"
              }
              value={form.storeNameAr}
              onChange={(e) => update("storeNameAr", e.target.value)}
              dir="rtl"
              placeholder="متجر العطور الفاخرة"
            />

            <div className="flex flex-col gap-2">
              <label htmlFor="subdomain" className="text-sm text-neutral-300">
                {isAr ? "رابط المتجر" : "Store URL"}
              </label>
              <div
                dir="ltr"
                className="flex items-center gap-2 rounded-full bg-neutral-800/80 px-5 py-3 ring-1 ring-white/10 transition focus-within:ring-white/40"
              >
                <input
                  id="subdomain"
                  value={form.subdomain}
                  onChange={(e) => update("subdomain", e.target.value)}
                  required
                  minLength={3}
                  maxLength={30}
                  placeholder="my-store"
                  className="min-w-0 flex-1 bg-transparent text-sm text-white outline-none placeholder:text-neutral-500"
                />
                <span className="whitespace-nowrap text-sm text-neutral-500">.storehub.sa</span>
                {checking && <Loader2 className="h-4 w-4 animate-spin text-neutral-400" />}
                {!checking && subdomainAvailable === true && (
                  <CheckCircle className="h-4 w-4 text-emerald-400" />
                )}
                {!checking && subdomainAvailable === false && (
                  <AlertCircle className="h-4 w-4 text-red-400" />
                )}
              </div>
              {subdomainAvailable === false && (
                <p className="flex items-center gap-1 text-xs text-red-300">
                  <AlertCircle className="h-3 w-3" />
                  {isAr ? "هذا الرابط مستخدم" : "This URL is already taken"}
                </p>
              )}
              {subdomainAvailable === true && (
                <p className="flex items-center gap-1 text-xs text-emerald-300">
                  <CheckCircle className="h-3 w-3" />
                  {isAr ? "الرابط متاح!" : "URL is available!"}
                </p>
              )}
            </div>

            {errorAlert}
            <OnyxButton disabled={subdomainAvailable === false}>
              {isAr ? "التالي" : "Next"}
              <Arrow className="ms-2 h-4 w-4" />
            </OnyxButton>
          </form>
        )}

        {step === "design" && (
          <div className="flex flex-col gap-6">
            <div className="flex flex-col gap-3">
              <span className="text-sm text-neutral-300">
                {isAr ? "اللون الرئيسي" : "Primary color"}
              </span>
              <div className="flex flex-wrap items-center gap-3">
                {COLORS.map((c) => (
                  <button
                    key={c.value}
                    type="button"
                    onClick={() => update("primaryColor", c.value)}
                    aria-label={c.label}
                    className={`h-10 w-10 rounded-full transition-transform hover:scale-110 ${
                      form.primaryColor === c.value
                        ? "scale-110 ring-2 ring-white ring-offset-2 ring-offset-neutral-900"
                        : ""
                    }`}
                    style={{ backgroundColor: c.value }}
                  />
                ))}
                <label className="relative flex h-10 w-10 cursor-pointer items-center justify-center overflow-hidden rounded-full bg-neutral-800 ring-1 ring-white/10 transition hover:ring-white/40">
                  <input
                    type="color"
                    value={form.primaryColor}
                    onChange={(e) => update("primaryColor", e.target.value)}
                    className="absolute h-px w-px opacity-0"
                  />
                  <span className="text-xs text-neutral-400">+</span>
                </label>
              </div>
            </div>

            {/* White text on the merchant's color is intentional: it mirrors the
                real storefront (app/store/[subdomain]/page.tsx). */}
            <div className="rounded-2xl bg-neutral-800/60 p-4">
              <div
                className="mb-3 flex items-center gap-2 rounded-xl p-3"
                style={{ backgroundColor: form.primaryColor }}
              >
                <div className="h-7 w-7 rounded-lg bg-white/20" />
                <div>
                  <div className="text-xs font-bold text-white">{form.storeName || "اسم المتجر"}</div>
                  <div className="text-xs text-white/70">{form.subdomain}.storehub.sa</div>
                </div>
              </div>
              <div className="grid grid-cols-3 gap-2">
                {["منتج ١", "منتج ٢", "منتج ٣"].map((p) => (
                  <div key={p} className="rounded-lg bg-neutral-800 p-2 text-center">
                    <div
                      className="mb-1 aspect-square w-full rounded-md"
                      style={{ backgroundColor: form.primaryColor + "33" }}
                    />
                    <p className="text-xs text-neutral-400">{p}</p>
                  </div>
                ))}
              </div>
            </div>

            {errorAlert}
            <div className="flex gap-3">
              <OnyxButton
                type="button"
                variant="ghost"
                className="flex-1"
                onClick={() => setStep("info")}
              >
                {isAr ? "السابق" : "Back"}
              </OnyxButton>
              <OnyxButton
                type="button"
                className="flex-[2]"
                loading={loading}
                onClick={handleCreate}
              >
                {isAr ? "أنشئ متجري" : "Create my store"} 🚀
              </OnyxButton>
            </div>
          </div>
        )}

        {step === "done" && (
          <div className="flex flex-col items-center gap-6">
            <div className="flex h-16 w-16 items-center justify-center rounded-full bg-emerald-500/15">
              <CheckCircle className="h-8 w-8 text-emerald-400" />
            </div>
            <div className="flex w-full flex-col gap-3">
              <OnyxButton type="button" onClick={() => router.push(`/${locale}/admin`)}>
                {isAr ? "الذهاب للوحة التحكم" : "Go to dashboard"}
                <Arrow className="ms-2 h-4 w-4" />
              </OnyxButton>
              <a
                href={`https://${form.subdomain}.storehub.sa`}
                target="_blank"
                rel="noopener noreferrer"
                className="block w-full rounded-full bg-neutral-800 px-6 py-3 text-center text-sm text-white transition-colors hover:bg-neutral-700"
              >
                {isAr ? "عرض المتجر" : "View store"} ↗
              </a>
            </div>
          </div>
        )}
      </OnyxCard>
    </div>
  );
}
'''

# --------------------------------------------------------------------------
# admin/layout.tsx patches (each `old` must occur exactly once)
# --------------------------------------------------------------------------
ADMIN_OPS: list[tuple[str, str]] = [
    (
        'import LocaleSwitcher from "@/components/admin/LocaleSwitcher";\n',
        'import LocaleSwitcher from "@/components/admin/LocaleSwitcher";\n'
        'import OnyxFontLink from "@/components/preview/onyx/OnyxFontLink";\n'
        'import { ONYX_FONT } from "@/lib/onyx/tokens";\n',
    ),
    (
        '    <div className="flex min-h-screen" dir={isAr ? "rtl" : "ltr"}>\n',
        '    <div\n'
        '      className="dark flex min-h-screen bg-black"\n'
        '      dir={isAr ? "rtl" : "ltr"}\n'
        '      style={{ fontFamily: ONYX_FONT }}\n'
        '    >\n'
        '      {/* `dark` flips the shared theme tokens, so the existing admin pages\n'
        '          render on black without being edited. */}\n'
        '      <OnyxFontLink />\n',
    ),
    (
        '<aside className="w-64 glass border-e border-border flex flex-col fixed inset-y-0 start-0 z-30">',
        '<aside className="w-64 bg-neutral-950 border-e border-white/10 flex flex-col fixed inset-y-0 start-0 z-30">',
    ),
    (
        'className="flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm text-muted-foreground hover:text-foreground hover:bg-foreground/5 transition-all group"',
        'className="flex items-center gap-3 px-4 py-2.5 rounded-full text-sm text-muted-foreground hover:text-foreground hover:bg-white/10 transition-all group"',
    ),
    (
        '<Icon className="w-4 h-4 flex-shrink-0 group-hover:text-indigo-400 transition-colors" />',
        '<Icon className="w-4 h-4 flex-shrink-0 group-hover:text-white transition-colors" />',
    ),
    (
        'className="px-1.5 py-0.5 rounded-full text-xs bg-indigo-500/20 text-indigo-400 border border-indigo-500/30 font-medium"',
        'className="px-1.5 py-0.5 rounded-full text-xs bg-white text-black font-medium"',
    ),
]

# --------------------------------------------------------------------------
# messages (inserted textually so existing formatting is preserved)
# --------------------------------------------------------------------------
MESSAGES = {
    "ar": {
        "showPassword": "إظهار كلمة المرور",
        "hidePassword": "إخفاء كلمة المرور",
        "loading": "جارٍ التحميل",
    },
    "en": {
        "showPassword": "Show password",
        "hidePassword": "Hide password",
        "loading": "Loading",
    },
}


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
class PlanError(Exception):
    pass


def read_text(path: Path) -> tuple[str, bool]:
    raw = path.read_bytes().decode("utf-8")
    crlf = "\r\n" in raw
    return raw.replace("\r\n", "\n"), crlf


def write_text(path: Path, text: str, crlf: bool) -> None:
    if crlf:
        text = text.replace("\n", "\r\n")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def need(path: Path) -> str:
    if not path.exists():
        raise PlanError(f"missing file: {path.relative_to(ROOT)}")
    return path.read_text(encoding="utf-8")


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise PlanError(f"{label}: anchor found {count}x (expected 1): {old[:70]!r}")
    return text.replace(old, new)


def plan_changes() -> list[dict]:
    """Build every change in memory. Raises PlanError before anything is written."""
    changes: list[dict] = []

    def add(rel: str, new_text: str, crlf: bool = False) -> None:
        path = ROOT / rel
        existed = path.exists()
        if existed:
            old_text, old_crlf = read_text(path)
            if old_text == new_text:
                return
            crlf = old_crlf
        changes.append(
            {"rel": rel, "text": new_text, "crlf": crlf, "existed": existed, "kind": "write"}
        )

    for rel, content in NEW_FILES.items():
        add(rel, content)

    for rel in DELETE_FILES:
        if (ROOT / rel).exists():
            changes.append({"rel": rel, "existed": True, "kind": "delete"})

    add("app/[locale]/login/layout.tsx", LOGIN_LAYOUT)
    add("app/[locale]/create/layout.tsx", CREATE_LAYOUT)

    # login/page.tsx
    rel = "app/[locale]/login/page.tsx"
    need(ROOT / rel)
    text, crlf = read_text(ROOT / rel)
    if "OnyxCard" not in text:
        text = replace_once(text, LOGIN_OLD_IMPORT, LOGIN_NEW_IMPORT, rel)
        idx = text.rfind("\n  return (\n")
        if idx == -1 or "min-h-screen flex items-center justify-center" not in text[idx:]:
            raise PlanError(f"{rel}: component return block not recognised")
        text = text[: idx + 1] + LOGIN_NEW_RETURN
        add(rel, text, crlf)

    # create/page.tsx
    rel = "app/[locale]/create/page.tsx"
    need(ROOT / rel)
    text, crlf = read_text(ROOT / rel)
    if "OnyxCard" not in text:
        text = replace_once(text, CREATE_OLD_IMPORT, CREATE_NEW_IMPORT, rel)
        if text.count(CREATE_ANCHOR) != 1:
            raise PlanError(f"{rel}: return anchor not found exactly once")
        head, _ = text.split(CREATE_ANCHOR)
        text = head + "  const stepIndex = steps.indexOf(step);\n\n" + CREATE_NEW_RETURN
        add(rel, text, crlf)

    # admin/layout.tsx
    rel = "app/[locale]/admin/layout.tsx"
    need(ROOT / rel)
    text, crlf = read_text(ROOT / rel)
    if "OnyxFontLink" not in text:
        for old, new in ADMIN_OPS:
            text = replace_once(text, old, new, rel)
        add(rel, text, crlf)

    # messages
    for loc, entries in MESSAGES.items():
        rel = f"messages/{loc}.json"
        need(ROOT / rel)
        text, crlf = read_text(ROOT / rel)
        if '"OnyxCommon"' in text:
            continue
        body = text.rstrip()
        if not body.endswith("}"):
            raise PlanError(f"{rel}: unexpected JSON ending")
        body = body[:-1].rstrip()
        lines = ",\n".join(
            f"    {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in entries.items()
        )
        new_text = f'{body},\n  "OnyxCommon": {{\n{lines}\n  }}\n}}\n'
        try:
            json.loads(new_text)
        except json.JSONDecodeError as exc:
            raise PlanError(f"{rel}: result is not valid JSON ({exc})") from exc
        add(rel, new_text, crlf)

    return changes


def apply_changes(changes: list[dict]) -> Path:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup = BACKUP_ROOT / stamp
    manifest: dict[str, list[str]] = {"created": [], "modified": [], "deleted": []}

    for ch in changes:
        path = ROOT / ch["rel"]
        if ch["existed"]:
            dest = backup / "files" / ch["rel"]
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, dest)

    for ch in changes:
        path = ROOT / ch["rel"]
        if ch["kind"] == "delete":
            path.unlink()
            manifest["deleted"].append(ch["rel"])
        else:
            write_text(path, ch["text"], ch["crlf"])
            manifest["modified" if ch["existed"] else "created"].append(ch["rel"])

    backup.mkdir(parents=True, exist_ok=True)
    (backup / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return backup


def restore_latest() -> int:
    if not BACKUP_ROOT.exists():
        print("No backups found. / لا توجد نسخ احتياطية.")
        return 1
    runs = sorted(p for p in BACKUP_ROOT.iterdir() if (p / "manifest.json").exists())
    if not runs:
        print("No backups found. / لا توجد نسخ احتياطية.")
        return 1
    run = runs[-1]
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    for rel in manifest["created"]:
        target = ROOT / rel
        if target.exists():
            target.unlink()
        parent = target.parent
        while parent != ROOT and parent.exists() and not any(parent.iterdir()):
            parent.rmdir()
            parent = parent.parent
    for rel in manifest["modified"] + manifest["deleted"]:
        src = run / "files" / rel
        (ROOT / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, ROOT / rel)
    shutil.rmtree(run)
    print(f"Restored from {run.name}. / تمت الاستعادة.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Apply the Onyx identity to login/create/admin.")
    parser.add_argument("--dry-run", action="store_true", help="show the plan, write nothing")
    parser.add_argument("--check", action="store_true", help="run `tsc --noEmit` after applying")
    parser.add_argument("--restore", action="store_true", help="undo the latest run")
    args = parser.parse_args()

    if not (ROOT / "package.json").exists() or not (ROOT / "app" / "[locale]" / "login").is_dir():
        print("Run this from the StoreHub project root. / شغّله من جذر المشروع.")
        return 1

    if args.restore:
        return restore_latest()

    try:
        changes = plan_changes()
    except PlanError as exc:
        print(f"ABORTED, nothing written. / أُلغي، لم يُكتب شيء.\n  {exc}")
        return 2

    if not changes:
        print("Already applied, nothing to do. / مُطبَّق مسبقًا.")
        return 0

    for ch in changes:
        tag = "delete" if ch["kind"] == "delete" else ("update" if ch["existed"] else "create")
        print(f"  {tag:<7} {ch['rel']}")

    if args.dry_run:
        print("Dry run only. / تشغيل تجريبي فقط.")
        return 0

    backup = apply_changes(changes)
    print(f"Done: {len(changes)} change(s). Backup: {backup.relative_to(ROOT)}")
    print("Undo: python3 apply_onyx_identity.py --restore")

    if args.check:
        if not (ROOT / "node_modules").exists():
            print("--check skipped: node_modules not found. / شغّل npm install أولًا.")
            return 0
        print("Running tsc --noEmit ...")
        return subprocess.call(["npx", "tsc", "--noEmit"], cwd=ROOT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
