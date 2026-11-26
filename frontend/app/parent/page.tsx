"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { api, ensureDemoAccount, WeeklyReport } from "@/lib/api";

// Arabic RTL parent portal (§7). Strings are inline for the skeleton; move to an i18n catalogue next.
const HABIT_AR: Record<string, string> = {
  estimate: "التقدير قبل الحل",
  plan_and_justify: "التخطيط وتبرير الطريقة",
  check: "التحقق من الإجابة",
  find_the_error: "اكتشاف الخطأ",
  test_the_limits: "اختبار حدود القاعدة",
  compare_methods: "مقارنة الطرق",
  explain: "الشرح بكلماته",
};

export default function ParentPortal() {
  const [report, setReport] = useState<WeeklyReport>();
  const [error, setError] = useState<string>();

  useEffect(() => {
    ensureDemoAccount()
      .then((a) => api.report(a.familyId))
      .then(setReport)
      .catch((e) => setError(String(e)));
  }, []);

  return (
    <main dir="rtl" lang="ar">
      <div className="nav">
        <Link href="/">الرئيسية</Link>
        <Link href="/student">واجهة الطالب</Link>
      </div>
      <h1>التقرير الأسبوعي</h1>
      <p className="muted">
        نعرض التقدّم وعدد الملاحظات وراء كل معلومة — لا نعرض المحادثات كاملة إلا لأسباب تتعلق بالسلامة.
      </p>
      {error && <p className="card" style={{ color: "#b91c1c" }}>{error}</p>}
      {report?.children.map((c) => (
        <div key={c.student_id}>
          <div className="card">
            <h2>{c.display_name}</h2>
            <p>
              الجلسات هذا الأسبوع: {c.sessions.total ?? 0}
              {" · "}بمبادرة منه: {c.sessions.voluntary ?? 0}
              {" · "}واجبات: {c.sessions.homework ?? 0}
            </p>
          </div>

          <div className="card">
            <h2>الإتقان حسب الموضوع</h2>
            {c.mastery.length === 0 && <p className="muted">لا توجد بيانات كافية بعد.</p>}
            {c.mastery.map((m) => (
              <div key={m.objective_id} style={{ marginBottom: 12 }}>
                <div>{m.objective_id}</div>
                {m.p_mastery === null ? (
                  <p className="muted">مبكر جدًا للحكم ({m.evidence_count} محاولات)</p>
                ) : (
                  <>
                    <div className="bar"><span style={{ width: `${Math.round(m.p_mastery * 100)}%` }} /></div>
                    <p className="muted">
                      بناءً على {m.evidence_count} محاولات · حلول مستقلة: {m.independent_correct} · بمساعدة: {m.assisted_correct}
                    </p>
                  </>
                )}
              </div>
            ))}
          </div>

          <div className="card">
            <h2>عادات التفكير</h2>
            <p className="muted">اتجاهات وليست درجات. العادة تُحسب فقط عندما يفعلها الطالب دون أن يُطلب منه.</p>
            {Object.entries(c.reasoning_habits).map(([k, v]) => (
              <p key={k}>
                {HABIT_AR[k] ?? k}: دون طلب {v.unprompted} · بعد طلب {v.prompted}
              </p>
            ))}
          </div>

          <div className="card">
            <h2>شيء يمكنك فعله الليلة</h2>
            <p>اطلب من طفلك أن يشرح لك خطوة واحدة حلّها هذا الأسبوع.</p>
          </div>
        </div>
      ))}
    </main>
  );
}
