"use client";

import type { Filters, Workplace } from "@/lib/filters";
import { DEFAULT_FILTERS } from "@/lib/filters";
import type { ApplyStatus, Category } from "@/lib/types";
import { APPLY_STATUS_LABELS, CATEGORY_LABELS, COUNTRY_NAMES } from "@/lib/types";

const CATEGORIES = Object.keys(CATEGORY_LABELS) as Category[];
const STATUSES = Object.keys(APPLY_STATUS_LABELS) as ApplyStatus[];

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="border-b border-ink-700 py-4 first:pt-0 last:border-0">
      <h3 className="mb-2.5 font-mono text-[10px] uppercase tracking-[0.18em] text-muted">
        {title}
      </h3>
      {children}
    </div>
  );
}

export default function FilterSidebar({
  filters,
  onChange,
  availableStates,
  availableCountries,
}: {
  filters: Filters;
  onChange: (f: Filters) => void;
  availableStates: string[];
  availableCountries: string[];
}) {
  const set = (patch: Partial<Filters>) => onChange({ ...filters, ...patch });
  const toggleCategory = (c: Category) =>
    set({
      categories: filters.categories.includes(c)
        ? filters.categories.filter((x) => x !== c)
        : [...filters.categories, c],
    });

  return (
    <div className="text-sm">
      <input
        type="search"
        value={filters.q}
        onChange={(e) => set({ q: e.target.value })}
        placeholder="Search title / employer…"
        className="mb-4 w-full rounded border border-ink-600 bg-ink-900 px-2.5 py-1.5 font-mono text-xs text-paper placeholder:text-muted focus:border-brass-400 focus:outline-none"
      />

      <Section title="Workplace">
        <div className="flex rounded border border-ink-600 p-0.5 font-mono text-[11px]">
          {(
            [["any", "All"], ["remote", "Remote"], ["onsite", "On-site"]] as [Workplace, string][]
          ).map(([key, label]) => (
            <button
              key={key}
              onClick={() => set({ workplace: key })}
              className={`flex-1 rounded px-2 py-1 ${
                filters.workplace === key
                  ? "bg-brass-400 font-semibold text-ink-950"
                  : "text-paper-dim hover:bg-ink-700"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
        <label className="mt-2.5 flex cursor-pointer items-center gap-2 text-xs text-paper-dim">
          <input
            type="checkbox"
            checked={filters.newEnglandOnly}
            onChange={(e) => set({ newEnglandOnly: e.target.checked })}
            className="accent-[#d9a441]"
          />
          New England on-site only
        </label>
        <label className="mt-1.5 flex cursor-pointer items-center gap-2 text-xs text-paper-dim">
          <input
            type="checkbox"
            checked={filters.contractOnly}
            onChange={(e) => set({ contractOnly: e.target.checked })}
            className="accent-[#d9a441]"
          />
          Contract / project gigs only
        </label>
      </Section>

      <Section title="Lanes">
        <div className="flex flex-wrap gap-1.5">
          {CATEGORIES.map((c) => (
            <button
              key={c}
              onClick={() => toggleCategory(c)}
              className={`rounded-full border px-2 py-0.5 font-mono text-[10px] ${
                filters.categories.includes(c)
                  ? "border-brass-400 bg-brass-400/15 text-brass-300"
                  : "border-ink-600 text-paper-dim hover:border-ink-400"
              }`}
            >
              {CATEGORY_LABELS[c]}
            </button>
          ))}
        </div>
      </Section>

      <Section title={`Trust ≥ ${filters.minTrust}`}>
        <input
          type="range" min={0} max={100} step={5}
          value={filters.minTrust}
          onChange={(e) => set({ minTrust: Number(e.target.value) })}
          className="w-full accent-[#d9a441]"
        />
      </Section>

      <Section title={`Worth ≥ ${filters.minWorth}`}>
        <input
          type="range" min={0} max={100} step={5}
          value={filters.minWorth}
          onChange={(e) => set({ minWorth: Number(e.target.value) })}
          className="w-full accent-[#d9a441]"
        />
      </Section>

      <Section title="Place">
        <select
          value={filters.state ?? ""}
          onChange={(e) => set({ state: e.target.value || null })}
          className="w-full rounded border border-ink-600 bg-ink-900 px-2 py-1.5 font-mono text-xs text-paper"
        >
          <option value="">Any US state</option>
          {availableStates.map((s) => (
            <option key={s} value={s}>{s}</option>
          ))}
        </select>
        <select
          value={filters.country ?? ""}
          onChange={(e) => set({ country: e.target.value || null })}
          className="mt-2 w-full rounded border border-ink-600 bg-ink-900 px-2 py-1.5 font-mono text-xs text-paper"
        >
          <option value="">Any employer country</option>
          {availableCountries.map((c) => (
            <option key={c} value={c}>{COUNTRY_NAMES[c] ?? c}</option>
          ))}
        </select>
      </Section>

      <Section title="Status">
        <select
          value={filters.applyStatus ?? ""}
          onChange={(e) =>
            set({ applyStatus: (e.target.value || null) as ApplyStatus | null })
          }
          className="w-full rounded border border-ink-600 bg-ink-900 px-2 py-1.5 font-mono text-xs text-paper"
        >
          <option value="">Any status</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>{APPLY_STATUS_LABELS[s]}</option>
          ))}
        </select>
      </Section>

      <Section title={`Min salary ${filters.minSalary ? `$${filters.minSalary / 1000}k` : "any"}`}>
        <input
          type="range" min={0} max={150000} step={5000}
          value={filters.minSalary ?? 0}
          onChange={(e) =>
            set({ minSalary: Number(e.target.value) === 0 ? null : Number(e.target.value) })
          }
          className="w-full accent-[#d9a441]"
        />
      </Section>

      <button
        onClick={() => onChange(DEFAULT_FILTERS)}
        className="mt-4 w-full rounded border border-ink-600 py-1.5 font-mono text-[11px] text-muted hover:border-brass-400 hover:text-brass-300"
      >
        reset filters
      </button>
    </div>
  );
}
