"use client";

import type { Job } from "@/lib/types";

const DAYS = [1, 2, 3, 4, 5, 6, 7];

export default function SprintBoard({
  jobs,
  selectedDay,
  onSelectDay,
  onSelectJob,
}: {
  jobs: Job[];
  selectedDay: number | null;
  onSelectDay: (day: number | null) => void;
  onSelectJob: (id: string) => void;
}) {
  const byDay = DAYS.map((day) => ({
    day,
    items: jobs
      .filter((j) => j.sprintDay === day)
      .sort((a, b) => (b.worthScore ?? 0) - (a.worthScore ?? 0)),
  }));

  const applied = jobs.filter((j) => j.applyStatus === "applied").length;
  const queued = jobs.filter((j) => j.applyStatus === "queued").length;

  return (
    <div className="flex h-full flex-col overflow-hidden bg-[linear-gradient(155deg,#0b3a38_0%,#14615e_48%,#2f7f7a_100%)]">
      <div className="border-b border-white/15 px-5 py-4 text-white">
        <p className="text-xs uppercase tracking-[0.2em] text-teal-100/80">
          7-day apply sprint
        </p>
        <h2 className="mt-1 font-serif text-2xl tracking-tight">
          Queue the worthwhile ones. Apply every day.
        </h2>
        <p className="mt-2 max-w-2xl text-sm text-teal-50/90">
          New England on-site plus remote anywhere. {queued} queued · {applied}{" "}
          applied. Click a day to focus the list, then open a posting and mark
          it applied.
        </p>
      </div>

      <div className="flex-1 overflow-auto p-4">
        <div className="mb-3 flex flex-wrap gap-2">
          <button
            onClick={() => onSelectDay(null)}
            className={`rounded px-3 py-1 text-xs font-semibold ${
              selectedDay === null
                ? "bg-white text-teal-900"
                : "bg-white/15 text-white hover:bg-white/25"
            }`}
          >
            All days
          </button>
          {DAYS.map((day) => {
            const count = byDay.find((d) => d.day === day)?.items.length ?? 0;
            const done =
              byDay
                .find((d) => d.day === day)
                ?.items.filter((j) => j.applyStatus === "applied").length ?? 0;
            return (
              <button
                key={day}
                onClick={() => onSelectDay(day)}
                className={`rounded px-3 py-1 text-xs font-semibold ${
                  selectedDay === day
                    ? "bg-white text-teal-900"
                    : "bg-white/15 text-white hover:bg-white/25"
                }`}
              >
                Day {day} · {done}/{count}
              </button>
            );
          })}
        </div>

        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
          {byDay.map(({ day, items }) => (
            <section
              key={day}
              className={`rounded-lg border border-white/20 bg-white/10 p-3 backdrop-blur-sm ${
                selectedDay !== null && selectedDay !== day ? "opacity-40" : ""
              }`}
            >
              <header className="mb-2 flex items-baseline justify-between text-white">
                <h3 className="font-serif text-lg">Day {day}</h3>
                <span className="text-xs text-teal-100">
                  {items.filter((j) => j.applyStatus === "applied").length}/
                  {items.length}
                </span>
              </header>
              <ul className="space-y-2">
                {items.map((job) => (
                  <li key={job.id}>
                    <button
                      onClick={() => onSelectJob(job.id)}
                      className="w-full rounded bg-white/90 px-2.5 py-2 text-left hover:bg-white"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <span className="text-sm font-semibold text-stone-900">
                          {job.title}
                        </span>
                        <span className="shrink-0 text-xs font-bold text-teal-800">
                          {job.worthScore}
                        </span>
                      </div>
                      <div className="mt-0.5 text-xs text-stone-600">
                        {job.employer}
                        {job.remote ? " · Remote" : job.state ? ` · ${job.state}` : ""}
                        {" · "}
                        <span className="capitalize">{job.applyStatus}</span>
                      </div>
                    </button>
                  </li>
                ))}
                {items.length === 0 && (
                  <li className="rounded border border-dashed border-white/30 px-2 py-4 text-center text-xs text-teal-50/80">
                    No jobs assigned — run{" "}
                    <code className="rounded bg-black/20 px-1">gisjobs sprint</code>
                  </li>
                )}
              </ul>
            </section>
          ))}
        </div>
      </div>
    </div>
  );
}
