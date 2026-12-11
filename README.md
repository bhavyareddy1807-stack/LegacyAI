# LegacyX AI (CODERED'26 x Unisys PS 01)

Automated COBOL-to-Java 21 modernization platform with equivalence verification, static security scanning, and GitHub Pull Request publishing.

## Testing, Validation & GitHub Operations (`feat/m4-testing`)

### Owned Modules & Endpoints
- `samples/loan_calculator.cbl` & `samples/test_cases/loan_calculator_cases.json`: Fixed-format COBOL loan amortization sample and 4-case test suite (`TC01`–`TC04`).
- `backend/testing/cobol_runner.py`: Executes `cobc -x` when GnuCOBOL is on `PATH`, with clean fallback to `expected_output` from JSON when `cobc` is absent.
- `backend/testing/java_runner.py`: Compiles and runs single-file Java 21 programs using `javac` + `java` inside `backend/testing/workspace_temp/` (Windows-safe `subprocess.run(..., shell=False, timeout=10)`).
- `backend/testing/equivalence_engine.py`: Normalizes `\r\n` vs `\n`, trailing whitespace, and insignificant COBOL leading zeros (`00450.00` == `450.00`) while strictly failing on real numeric or logic discrepancies.
- `backend/testing/semgrep_scanner.py`: Runs `semgrep --config auto --json` with graceful offline/error fallback.
- `backend/testing/router.py`: Exposes `POST /api/test` (with bounded `max_attempts=2` repair hook) and `POST /api/publish` returning the frozen `UnifiedResponse` envelope.
- `backend/testing/github_publisher.py`: Creates a branch, commits migrated Java + verification report, and opens a GitHub Pull Request via `httpx` and `GITHUB_TOKEN`.

---

## Windows 10/11 Setup

1. **Prerequisites**:
   - Python 3.13 (`python --version`)
   - JDK 21 (`javac -version` / `java -version`)
   - Optional: GnuCOBOL (`cobc -x`), Semgrep (`semgrep --version`)

2. **Install Python dependencies**:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install fastapi uvicorn httpx pydantic pytest semgrep
   ```

3. **Set GitHub Token (only needed for live `POST /api/publish`)**:
   ```powershell
   $env:GITHUB_TOKEN = "ghp_your_personal_access_token"
   ```

---

## 5-Minute Demo Runbook

1. **Run the full test suite**:
   ```powershell
   $env:PYTHONPATH = "."
   pytest backend/tests/ -v
   ```

2. **Start the Testing & Publishing API locally**:
   ```powershell
   uvicorn backend.testing.router:router --host 127.0.0.1 --port 8000
   ```
   *(Or mount `backend.testing.router.router` in the main FastAPI app.)*

3. **Verify equivalence (`POST /api/test`)**:
   ```powershell
   Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/test" `
     -ContentType "application/json" `
     -Body '{"repo_path": "samples", "file_name": "loan_calculator.cbl", "java_code": "..."}'
   ```
   Expect `success: true`, `stage: "testing"`, `data.pass_rate: 100.0`, and 4/4 `PASS` results.

4. **Publish to GitHub (`POST /api/publish`)**:
   ```powershell
   Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/publish" `
     -ContentType "application/json" `
     -Body '{"repo_owner": "<owner>", "repo_name": "<repo>", "branch": "migrated-java", "java_code": "...", "report_markdown": "# Migration Report"}'
   ```
   Returns `pr_url` for the newly opened Pull Request.
