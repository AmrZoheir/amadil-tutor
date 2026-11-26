import Link from "next/link";

export default function Home() {
  return (
    <main>
      <h1>AMADIL Tutor</h1>
      <p className="muted">A maths tutor that helps you think. It guides — it never just gives you the answer.</p>
      <div className="card">
        <h2>Student</h2>
        <p className="muted">Short missions, homework help and quiz preparation.</p>
        <Link href="/student">Open the student portal →</Link>
      </div>
      <div className="card" dir="rtl" lang="ar">
        <h2>بوابة ولي الأمر</h2>
        <p className="muted">التقرير الأسبوعي، التقدّم، والإعدادات.</p>
        <Link href="/parent">افتح بوابة ولي الأمر ←</Link>
      </div>
    </main>
  );
}
