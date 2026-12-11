"use client";
import { spotlightPointer } from "@/lib/surface-motion";

import { useEffect, useState } from "react";
import { CountUp } from "@/components/motion-primitives";
import { Celebration } from "@/components/celebration";
import type { StudyActivity } from "@/lib/types";

export function ActivityBento({ activity, userId }: { activity?: StudyActivity; userId?: string }) {
  const [celebrate, setCelebrate] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  useEffect(() => {
    if (!activity || !userId) return;
    try {
      const key = `edumind:streak-milestone:${userId}:v1`, stored = localStorage.getItem(key);
      const previous = stored === null ? null : Number(stored);
      const milestone = Math.floor(activity.current_streak / 7);
      if (previous !== null && Number.isFinite(previous) && milestone > previous && activity.current_streak >= 7) setCelebrate(`${userId}:${milestone}`);
      localStorage.setItem(key, String(Math.max(Number(previous) || 0, Math.floor(activity.longest_streak / 7))));
    } catch { /* Rewards do not depend on browser storage. */ }
  }, [activity, userId]);
  if (!activity?.days?.length) return <p className="soft-note">Thống kê chuỗi ngày học chưa sẵn sàng. Hoàn thành Quiz để ghi nhận hoạt động.</p>;
  const chosen = activity.days.find(day => day.date === selected);
  return <section className="edm-bento-grid" data-celebrating={!!celebrate} aria-label="Nhịp học và thành tích">
    <Celebration eventId={celebrate}/>
    <article onPointerMove={spotlightPointer} data-spotlight className="saas-card p-5"><p className="section-eyebrow">Giữ nhịp mỗi ngày</p><h2 className="mt-2 font-bold">Chuỗi ngày học & XP</h2><div className="my-4 flex gap-8"><div><strong className="text-4xl text-primary"><CountUp value={activity.current_streak}/></strong><p className="text-xs text-muted">ngày liên tiếp</p></div><div><strong className="text-3xl text-success"><CountUp value={activity.xp}/></strong><p className="text-xs text-muted">điểm XP</p></div></div><p className="text-xs text-muted">Kỷ lục: {activity.longest_streak} ngày · Múi giờ Việt Nam</p><details className="mt-3 text-xs leading-6 text-muted"><summary className="cursor-pointer">Cách tính XP</summary>{activity.xp_rule}</details></article>
    <article onPointerMove={spotlightPointer} data-spotlight className="saas-card min-w-0 p-5"><p className="section-eyebrow">12 tuần gần nhất</p><h2 className="mt-2 font-bold">Lịch nhiệt học tập</h2><div className="edm-activity-heatmap mt-5" aria-label="Hoạt động theo ngày">{activity.days.map(day => <button type="button" key={day.date} data-level={Math.min(4, day.count)} aria-pressed={selected === day.date} aria-label={`${day.date}: ${day.count} hoạt động`} title={`${day.date}: ${day.count} hoạt động`} onClick={() => setSelected(day.date)}/>)}</div><p role="status" className="mt-4 min-h-10 text-xs leading-6 text-muted">{chosen ? `${new Date(`${chosen.date}T12:00:00+07:00`).toLocaleDateString("vi-VN")}: ${chosen.count} hoạt động` : "Chọn một ô để xem số Quiz, lượt ôn cộng đồng hoặc góp ý đã xác minh trong ngày. Lịch ôn cục bộ không được tính vào chuỗi này."}</p></article>
    <article onPointerMove={spotlightPointer} data-spotlight className="saas-card p-5"><p className="section-eyebrow">Dấu mốc của bạn</p><h2 className="mt-2 font-bold">Huy hiệu thành tích</h2><div className="mt-4 space-y-3">{activity.badges.map(badge => <div key={badge.id} className={`rounded-xl border p-3 ${badge.earned ? "border-primary/40 bg-primary-soft" : "border-line bg-surface-2"}`}><p className="text-sm font-semibold">{badge.earned ? "✦" : "○"} {badge.label}</p><p className="mt-1 text-xs leading-5 text-muted">{badge.criterion}</p><span className="text-xs font-semibold">{badge.earned ? "Đã đạt" : "Chưa đạt"}</span></div>)}</div></article>
  </section>;
}
