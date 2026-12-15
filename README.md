# Legacy AI — Automated COBOL-to-Java 21 Modernization & Equivalence Platform

> **CODERED ’26 × UNISYS | Problem Statement 01**  
> **Team Legacy AI** — K Bhavyashree, Laxmi Vijaykumar Biradar, Megha Bhadrakali, Prathibha K R

Legacy AI is an end-to-end, AI-assisted mainframe modernization platform that translates legacy **COBOL-85** business logic into production-grade **Java 21** while guaranteeing **100% behavioural equivalence** and exact financial precision via `java.math.BigDecimal`.

---

## Key Features

- **6-Stage Real-Time Migration Pipeline:**
  1. **Read Source** — Validates `.cbl`/`.cob` formatting, divisions, and encoding.
  2. **Analyze Structure** — Parses COBOL divisions, paragraphs, working-storage `PIC` clauses, and `COPYBOOK` dependency graphs via NetworkX.
  3. **Extract Logic** — Identifies business rules, conditional branches, and mainframe-specific syntax.
  4. **Generate Java** — Synthesizes idiomatic Java 21 classes enforcing `BigDecimal` (`RoundingMode.HALF_UP`) and safe input parsing.
  5. **Prepare Tests & Static Audit** — Runs deterministic AST/regex financial precision checks and Semgrep security scans (`0 Semgrep findings`).
  6. **Validate Outputs** — Compiles and executes both GnuCOBOL (`cobc`) and Java 21 (`javac`/`java`) side-by-side across 4 test cases (`TC-01` to `TC-04`) with bounded auto-repair (`max_attempts=2`).
- **Financial Precision Guarantee:** Automatically maps fixed-point COBOL decimals (`PIC 9` / `PIC S9V99`) to `java.math.BigDecimal` to eliminate IEEE-754 floating-point drift.
- **Multi-Tier AI Routing + Air-Gapped Fallback:** Supports cloud LLMs (Google Gemini, Groq), local on-premise **Ollama** models for air-gapped banking environments, and a deterministic AST-to-Java fallback translator.
- **4-Case Behavioural Equivalence & Output Accuracy (%):** Validates nominal (`TC-01`), high-value boundary (`TC-02`), zero/minimum (`TC-03`), and decimal rounding (`TC-04`) inputs to certify **100% Output Accuracy**.
- **Interactive Inspection & Reporting:** Side-by-side COBOL/Java diff viewer, live dual-stdout comparison, and exportable executive Migration Reports.

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 18, Vite, Tailwind CSS |
| **Backend API** | Python 3, FastAPI, Uvicorn (ASGI), SHA-256 Content-Addressed Caching |
| **Static Analysis** | Custom COBOL-85 Parser, NetworkX |
| **AI & Code Generation** | Multi-Tier LLM Router (Gemini, Groq, Local Ollama) + Deterministic `BigDecimal` Generator |
| **Security & Quality** | Deterministic AST/Regex Financial Audit + Semgrep |
| **Runtime Verification** | GnuCOBOL (`cobc`), OpenJDK 21 (`javac` / `java`), Pytest (`106/106` passing checks) |
| **Storage Architecture** | Stateless In-Memory Session + Persistent SHA-256 JSON Cache (Zero source retention) |

---

## Project Structure

```text
LegacyAI/
├── backend/
│   ├── analysis/       # COBOL-85 parser, AST builder, NetworkX dependency graph
│   ├── migration/      # Multi-tier LLM router & deterministic BigDecimal Java 21 generator
│   ├── review/         # Static BigDecimal precision scanner & Semgrep security audit
│   ├── testing/        # Dual GnuCOBOL + OpenJDK 21 equivalence engine (TC-01 to TC-04)
│   ├── repair/         # Bounded self-healing compiler/stdout mismatch repair loop
│   ├── tests/          # Automated Pytest suite (106/106 passing checks)
│   └── main.py         # FastAPI entry point & SHA-256 response cache middleware
├── frontend/
│   ├── src/
│   │   ├── components/ # PipelineProgress, CodeDiffViewer, TestReport, MigrationReport
│   │   └── services/   # API client with resilient stage deadlines
│   └── package.json
└── README.md
