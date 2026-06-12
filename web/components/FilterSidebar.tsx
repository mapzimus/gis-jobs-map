import { DEFAULT_FILTERS, type Filters } from "@/lib/filters";
import { STATE_NAMES } from "@/lib/states";
import { CATEGORY_LABELS, type Category } from "@/lib/types";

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

  return (
    <div className="space-y-6 text-sm">
      <section>
        <h3 className="mb-2 font-semibold text-gray-900">
          Trust score ≥ <span className="tabular-nums">{filters.minTrust}</span>
        </h3>
        <input
          type="range"
          min={0}
          max={100}
          step={5}
          value={filters.minTrust}
          onChange={(e) => set({ minTrust: Number(e.target.value) })}
          className="w-full accent-blue-600"
          aria-label="Minimum trust score"
        />
        <p className="mt-1 text-xs text-gray-500">
          Low-trust jobs are shown by default so you can see <em>why</em> they
          score low — raise this to hide them.
        </p>
      </section>

      <section>
        <h3 className="mb-2 font-semibold text-gray-900">Category</h3>
        <div className="space-y-1">
          {(Object.keys(CATEGORY_LABELS) as Category[]).map((cat) => (
            <label key={cat} className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={filters.categories.includes(cat)}
                onChange={() => toggleCategory(cat)}
                className="accent-blue-600"
              />
              {CATEGORY_LABELS[cat]}
            </label>
          ))}
        </div>
      </section>

      <section className="space-y-3">
        <label className="flex items-center gap-2 font-semibold text-gray-900">
          <input
            type="checkbox"
            checked={filters.remoteOnly}
            onChange={(e) => set({ remoteOnly: e.target.checked })}
            className="accent-blue-600"
          />
          Remote only
        </label>

        <div>
          <h3 className="mb-1 font-semibold text-gray-900">Salary at least</h3>
          <select
            value={filters.minSalary ?? ""}
            onChange={(e) =>
              set({ minSalary: e.target.value ? Number(e.target.value) : null })
            }
            className="w-full rounded border border-gray-300 bg-white px-2 py-1"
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
          <h3 className="mb-1 font-semibold text-gray-900">State</h3>
          <select
            value={filters.state ?? ""}
            onChange={(e) => set({ state: e.target.value || null })}
            className="w-full rounded border border-gray-300 bg-white px-2 py-1"
          >
            <option value="">All states</option>
            {availableStates.map((st) => (
              <option key={st} value={st}>
                {STATE_NAMES[st] ?? st}
              </option>
            ))}
          </select>
        </div>
      </section>

      <button
        onClick={() => onChange(DEFAULT_FILTERS)}
        className="w-full rounded border border-gray-300 px-3 py-1.5 text-gray-700 hover:bg-gray-50"
      >
        Reset filters
      </button>
    </div>
  );
}
