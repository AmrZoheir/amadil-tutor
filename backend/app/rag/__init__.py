"""Retrieval-augmented generation over curriculum content — text AND figures (§8).

Two rights levels keep the content strategy in §8 enforceable in code:
- student_facing: written by our contracted teachers (explanations, worked examples, our own diagrams).
  The tutor may retrieve and paraphrase it; figures may be shown to students.
- reference_only: ministry books, sample exams, third-party material. Used to map objectives, terminology and
  difficulty, and by authoring tools. NEVER retrieved into a student-facing turn and never served to students.
"""
