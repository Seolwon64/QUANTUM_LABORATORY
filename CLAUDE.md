# QUANTUM_LABORATORY

Personal Qiskit portfolio: standalone notebooks per topic, plus one structured project.

- Windows + Git Bash. Python is `.venv/Scripts/python.exe` (3.12), shared by every notebook.
  Never install, upgrade or remove packages without asking.
- Don't modify notebooks or folders unrelated to the task.
- Never read or print `.env` files or anything under `~/.qiskit`.
- No git commit or push unless asked. Commit messages in English.

## [[4,2,2]] project: `STABILIZER CODE/`
Before working there, read `STABILIZER CODE/CLAUDE.md` and `STABILIZER CODE/docs/roadmap.md`.
The Stop hook (`.claude/hooks/stabilizer_tests.py`) runs that project's tests whenever the folder
has uncommitted changes.
