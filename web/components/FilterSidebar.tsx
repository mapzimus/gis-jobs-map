import { DEFAULT_FILTERS, type Filters } from "@/lib/filters";
import { STATE_NAMES } from "@/lib/states";
import {
  APPLY_STATUS_LABELS,
  CATEGORY_LABELS,
  NEW_ENGLAND_STATES,
  type ApplyStatus,
  type Category,
} from "@/lib/types";

const SALARY_STEPS = [50_000, 75_000, 100_000, 125_000];

export default function FilterSidebar({
  filters,
  onChange,
  availableStates,
}: {
  filters: Filters;
  onChange: (next: Filters) => void;
  availableStates: string[];
}) {
  const set = (patch: Partial<Filters>) => onChange({ ...filters, ...patch });

  const toggleCategory = (cat: Category) =>
    set({
      categories: filters.categories.includes(cat)
        ? filters.categories.filter((c) => c !== cat)
        : [...filters.categories, cat],
    });

  const neStates = availableStates.filter((s) =>
    (NEW_ENGLAND_STATES as readonly string[]).includes(s),
  );

  return (
    <div className="space-y-6 text-sm">
      <section>
        <h3 className="mb-2 font-semibold text-stone-900">
          Worth ≥ <span className="tabular-nums">{filters.minWorth}</span>
        </h3>
        <input
          type="range"
          min={0}
          max={100}
          step={5}
          value={filters.minWorth}
          onChange={(e) => set({ minWorth: Number(e.target.value) })}
          className="w-full accent-teal-800"
          aria-label="Minimum worth score"
        />
        <p className="mt-1 text-xs text-stone-500">
          Worth ranks apply priority for your New England + remote hunt.
        </p>
      </section>

      <section>
        <h3 className="mb-2 font-semibold text-stone-900">
          Trust ≥ <span className="tabular-nums">{filters.minTrust}</span>
        </h3>
        <input
          type="range"
          min={0}
          max={100}
          step={5}
          value={filters.minTrust}
          onChange={(e) => set({ minTrust: Number(e.target.value) })}
          className="w-full accent-teal-800"
          aria-label="Minimum trust score"
        />
      </section>

      <section className="space-y-3">
        <label className="flex items-center gap-2 font-semibold text-stone-900">
          <input
            type="checkbox"
            checked={filters.remoteOnly}
            onChange={(e) => set({ remoteOnly: e.target.checked, newEnglandOnly: false })}
            className="accent-teal-800"
          />
          Remote only
        </label>
        <label className="flex items-center gap-2 font-semibold text-stone-900">
          <input
            type="checkbox"
            checked={filters.newEnglandOnly}
            onChange={(e) => set({ newEnglandOnly: e.target.checked, remoteOnly: false })}
            className="accent-teal-800"
          />
          New England on-site
        </label>
      </section>

      <section>
        <h3 className="mb-2 font-semibold text-stone-900">Apply status</h3>
        <select
          value={filters.applyStatus ?? ""}
          onChange={(e) =>
            set({
              applyStatus: (e.target.value || null) as ApplyStatus | null,
            })
          }
          className="w-full rounded border border-stone-300 bg-white px-2 py-1"
        >
          <option value="">All</option>
          {(Object.keys(APPLY_STATUS_LABELS) as ApplyStatus[]).map((s) => (
            <option key={s} value={s}>
              {APPLY_STATUS_LABELS[s]}
            </option>
          ))}
        </select>
      </section>

      <section>
        <h3 className="mb-2 font-semibold text-stone-900">Sprint day</h3>
        <select
          value={filters.sprintDay ?? ""}
          onChange={(e) =>
            set({ sprintDay: e.target.value ? Number(e.target.value) : null })
          }
          className="w-full rounded border border-stone-300 bg-white px-2 py-1"
        >
          <option value="">All days</option>
          {[1, 2, 3, 4, 5, 6, 7].map((d) => (
            <option key={d} value={d}>
              Day {d}
            </option>
          ))}
        </select>
      </section>

      <section>
        <h3 className="mb-2 font-semibold text-stone-900">Category</h3>
        <div className="space-y-1">
          {(Object.keys(CATEGORY_LABELS) as Category[]).map((cat) => (
            <label key={cat} className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={filters.categories.includes(cat)}
                onChange={() => toggleCategory(cat)}
                className="accent-teal-800"
              />
              {CATEGORY_LABELS[cat]}
            </label>
          ))}
        </div>
      </section>

      <section className="space-y-3">
        <div>
          <h3 className="mb-1 font-semibold text-stone-900">Salary at least</h3>
          <select
            value={filters.minSalary ?? ""}
            onChange={(e) =>
              set({ minSalary: e.target.value ? Number(e.target.value) : null })
            }
            className="w-full rounded border border-stone-300 bg-white px-2 py-1"
          >
            <option value="">Any</option>
            {SALARY_STEPS.map((s) => (
              <option key={s} value={s}>
                ${s.toLocaleString()}
              </option>
            ))}
          </select>
        </div>

        <div>
          <h3 className="mb-1 font-semibold text-stone-900">State</h3>
          <select
            value={filters.state ?? ""}
            onChange={(e) => set({ state: e.target.value || null })}
            className="w-full rounded border border-stone-300 bg-white px-2 py-1"
          >
            <option value="">All states</option>
            {(neStates.length ? neStates : availableStates).map((st) => (
              <option key={st} value={st}>
                {STATE_NAMES[st] ?? st}
              </option>
            ))}
          </select>
        </div>
      </section>

      <button
        onClick={() => onChange(DEFAULT_FILTERS)}
        className="w-full rounded border border-stone-300 px-3 py-1.5 text-stone-700 hover:bg-stone-50"
      >
        Reset filters
      </button>
    </div>
  );
}
