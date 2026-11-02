import {
  ArrowRight,
  Captions,
  Clapperboard,
  Download,
  Globe2,
  Sparkles,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { Hero } from "@/components/home/Hero";
import { InlineDownloader } from "@/components/home/InlineDownloader";
import { JobsPanel } from "@/components/jobs/JobsPanel";
import { PageShell } from "@/components/layout/PageShell";
import { Button } from "@/components/ui/Button";
import { useToast } from "@/components/ui/Toast";
import { ParseSkeleton } from "@/components/ui/Skeleton";
import { cn } from "@/lib/cn";
import type { ParseResponse } from "@/lib/types";

const WORKFLOW_POINTS = [
  {
    icon: Download,
    title: "先保存",
    description: "从可用清晰度中选出适合本地保存的格式。",
  },
  {
    icon: Captions,
    title: "再处理字幕",
    description: "选择平台已有字幕，可内嵌进视频或单独导出。",
  },
  {
    icon: Sparkles,
    title: "最后理解",
    description: "基于字幕生成摘要、章节、思维导图和问答。",
  },
];

const CAPABILITIES = [
  {
    icon: Globe2,
    label: "多平台解析",
    value: "YouTube · Bilibili · 抖音 · TikTok",
  },
  {
    icon: Clapperboard,
    label: "可控输出",
    value: "清晰度 · MP3/M4A · 字幕轨道",
  },
  { icon: Sparkles, label: "AI 解读", value: "摘要 · 思维导图 · 多轮问答" },
];

type MainTab = "parse" | "jobs";

const MAIN_TABS: { id: MainTab; label: string }[] = [
  { id: "parse", label: "解析下载" },
  { id: "jobs", label: "任务中心" },
];

export function HomeView() {
  const navigate = useNavigate();
  const toast = useToast();
  const [searchParams, setSearchParams] = useSearchParams();
  const [parsed, setParsed] = useState<ParseResponse | null>(null);
  const [parsing, setParsing] = useState(false);

  useEffect(() => {
    const payment = searchParams.get("payment");
    if (payment !== "success") return;
    const plan = searchParams.get("plan") === "pro" ? "Pro" : "Plus";
    toast.show(`${plan} 订阅成功，会员权益已开通`, "success");
    setSearchParams(
      (previous) => {
        const params = new URLSearchParams(previous);
        params.delete("payment");
        params.delete("plan");
        return params;
      },
      { replace: true },
    );
  }, [searchParams, setSearchParams, toast]);

  const tab: MainTab = searchParams.get("tab") === "jobs" ? "jobs" : "parse";

  const switchTab = useCallback(
    (next: MainTab) => {
      setSearchParams(
        (previous) => {
          const params = new URLSearchParams(previous);
          if (next === "jobs") {
            params.set("tab", "jobs");
          } else {
            params.delete("tab");
          }
          return params;
        },
        { replace: true },
      );
    },
    [setSearchParams],
  );

  const handleParsed = useCallback(
    (result: ParseResponse | null) => {
      setParsed(result);
      if (result) {
        switchTab("parse");
      }
    },
    [switchTab],
  );

  return (
    <PageShell>
      <Hero onParsed={handleParsed} onParsingChange={setParsing} />

      <section className="border-b border-border bg-surface px-4 sm:px-6 lg:px-8">
        <div className="mx-auto max-w-page">
          <div
            role="tablist"
            aria-label="SaveFast 主功能"
            className="flex items-center gap-6 border-b border-border"
          >
            {MAIN_TABS.map((item) => {
              const isActive = item.id === tab;
              return (
                <button
                  key={item.id}
                  role="tab"
                  type="button"
                  aria-selected={isActive}
                  onClick={() => switchTab(item.id)}
                  className={cn(
                    "-mb-px border-b-2 px-1 py-3 text-sm font-medium transition-colors",
                    isActive
                      ? "border-brand text-brand"
                      : "border-transparent text-secondary hover:text-primary",
                  )}
                >
                  {item.label}
                </button>
              );
            })}
          </div>
        </div>
      </section>

      {/* 切换 Tab 只隐藏解析区，保留下载进度、字幕选择和保存位置。 */}
      <div hidden={tab !== "parse"}>
          {parsing && (
            <div className="mx-auto max-w-page px-4 py-6 sm:px-6 lg:px-8">
              <ParseSkeleton />
            </div>
          )}
          {!parsing && parsed && (
            <div className="savefast-result-enter">
              <InlineDownloader
                key={parsed.url + parsed.title}
                parsed={parsed}
              />
            </div>
          )}

          <section className="border-b border-border bg-surface px-4 py-10 sm:px-6 sm:py-12 lg:px-8">
            <div className="mx-auto max-w-page">
              <div className="flex flex-col justify-between gap-4 border-b border-border pb-6 sm:flex-row sm:items-end">
                <div>
                  <p className="text-sm font-semibold text-brand">
                    从链接到结果
                  </p>
                  <h2 className="mt-2 text-2xl font-bold text-primary sm:text-3xl">
                    下载和理解，在同一条工作流里完成
                  </h2>
                </div>
                <p className="max-w-md text-sm leading-relaxed text-secondary sm:text-right">
                  先处理你真正需要的输出，再决定是否调用
                  AI，不让复杂选项挡住第一步。
                </p>
              </div>
              <div className="grid divide-y divide-border md:grid-cols-3 md:divide-x md:divide-y-0">
                {WORKFLOW_POINTS.map((item, index) => (
                  <div
                    key={item.title}
                    className="savefast-interactive-lift flex gap-4 rounded-xl py-5 first:pt-6 last:pb-0 md:px-6 md:py-6 md:first:pl-0 md:last:pr-0"
                  >
                    <div className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-elevated text-brand">
                      <item.icon className="size-5" />
                    </div>
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-xs text-muted">
                          0{index + 1}
                        </span>
                        <h3 className="text-base font-semibold text-primary">
                          {item.title}
                        </h3>
                      </div>
                      <p className="mt-2 text-sm leading-relaxed text-secondary">
                        {item.description}
                      </p>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </section>

          <section className="px-4 py-10 sm:px-6 sm:py-12 lg:px-8">
            <div className="mx-auto grid max-w-page gap-8 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)] lg:items-center">
              <div>
                <p className="text-sm font-semibold text-brand">
                  为什么是 SaveFast
                </p>
                <h2 className="mt-2 text-2xl font-bold text-primary sm:text-3xl">
                  把选择权留给你，把重复操作交给工具
                </h2>
                <p className="mt-3 max-w-lg text-sm leading-relaxed text-secondary sm:text-base">
                  平台字幕、输出格式和 AI
                  解读都按需选择。完整字幕与模型输入分开保存，下载和总结不会互相绑死。
                </p>
                <div className="mt-5 flex flex-wrap items-center gap-4">
                  <Button
                    onClick={() => switchTab("parse")}
                    trailingIcon={<ArrowRight className="size-4" />}
                  >
                    开始免费使用
                  </Button>
                  <Link
                    to="/about"
                    className="text-sm font-semibold text-brand transition-colors hover:text-brand-hover"
                  >
                    了解产品与边界
                  </Link>
                </div>
              </div>
              <div className="grid border-y border-border sm:grid-cols-3 lg:border-l lg:border-y-0">
                {CAPABILITIES.map((item) => (
                  <div
                    key={item.label}
                    className="savefast-interactive-lift rounded-xl border-b border-border py-4 last:border-b-0 sm:border-b-0 sm:border-r sm:px-5 sm:first:pl-0 sm:last:border-r-0 lg:py-5"
                  >
                    <item.icon className="size-5 text-brand" />
                    <p className="mt-3 text-sm font-semibold text-primary">
                      {item.label}
                    </p>
                    <p className="mt-1.5 text-sm leading-relaxed text-secondary">
                      {item.value}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          </section>

          <section className="px-4 pb-10 sm:px-6 lg:px-8">
            <div className="mx-auto flex max-w-page flex-col gap-5 rounded-2xl bg-primary px-5 py-6 sm:flex-row sm:items-center sm:justify-between sm:px-7">
              <div>
                <p className="text-sm font-semibold text-accent">
                  现在免费，未来更强
                </p>
                <h2 className="mt-1.5 text-xl font-semibold text-surface">
                  先用当前能力解决一次真实问题
                </h2>
                <p className="mt-1 text-sm leading-relaxed text-surface/70">
                  Plus 与 Pro 按北京时间提供更高的每日功能次数，购买后使用 30
                  天。
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <Button variant="secondary" onClick={() => switchTab("parse")}>
                  免费开始
                </Button>
                <Button
                  variant="ghost"
                  className="text-surface hover:bg-surface/10 hover:text-surface"
                  onClick={() => navigate("/plans")}
                >
                  升级会员
                </Button>
              </div>
            </div>
          </section>
      </div>

      {tab === "jobs" && (
        <div className="mx-auto max-w-page px-4 py-8 sm:px-6 sm:pb-14 lg:px-8">
          <JobsPanel onGoParse={() => switchTab("parse")} />
        </div>
      )}
    </PageShell>
  );
}
