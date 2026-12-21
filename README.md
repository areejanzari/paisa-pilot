# Paisa Pilot

A daily money dashboard for salaried people in India. Upload your bank statements, and Paisa Pilot shows where your money went, what is coming up before the next salary, and what looks odd. You can also ask about your money in plain words. The chat answers only from your own data, and every number it gives is checked against that data before you see it.

![The Paisa Pilot dashboard](assets/dashboard.png)


## What it does

- **Month calendar.** Spending for each day, salary day, card bills due and repeating payments, all on one calendar.
- **Spending insights.** Totals by category, month against month, and a short written summary of the month.
- **Repeating payments.** Subscriptions, price rises (for example, "Netflix went up from ₹649 to ₹699"), and loans with a prepayment comparison.
- **Odd charges.** New fees and payments taken twice are flagged so you can check them.
- **Money ahead.** What will be left on salary day after bills and regular payments, months of emergency cover, and who owes you money.
- **Card bills.** Due dates and amounts read from the bank's email.
- **Chat.** Questions like "How much did I spend on food last month?" are answered from your transactions, with the rupee figures checked.
- **Memory.** The chat remembers facts you confirm (for example, "Rahul is my brother") and quietly forgets old ones.

## How it works

```mermaid
flowchart TD
    U["Browser<br/>Next.js dashboard"] --> API["FastAPI"]
    PDF["Bank statement PDF"] --> API
    MAIL["Card bill emails<br/>Gmail"] --> API
    API --> DB[("Postgres")]

    subgraph TRACE["Langfuse trace: every step, from question to answer"]
        G1{"Bedrock guardrail<br/>on the question"}
        G1 -->|"topic block"| SO["Second opinion:<br/>is it really a lookup?"]
        SO -->|no| R["Polite refusal"]
        G1 -->|"attack"| R
        SO -->|yes| AG
        G1 -->|ok| AG["Chat agent<br/>LangChain + OpenAI model"]

        AG <-->|"read-only tools"| GW["MCP gateway<br/>allowlist · audit log · masking"]
        GW --> F["finance server"]
        GW --> I["insights server"]
        GW --> C["card-bills server"]
        AG <--> CALC["calculator<br/>and remember tools"]

        AG --> NC{"Number check:<br/>every number from the data?"}
        NC -->|"no: retry once"| AG
        NC -->|"no, again"| UV["Answer not sent:<br/>couldn't check the figures"]
        NC -->|yes| G2{"Bedrock guardrail<br/>on the answer"}
        G2 --> ANS["Answer"]
    end

    API -->|chat question| G1
    F & I & C --> DB
```

When you ask a question, Langfuse traces every step from the moment it arrives, with identifiers masked. The steps are:

1. **The guardrail checks it.** Amazon Bedrock Guardrails blocks attacks and requests for things the app doesn't do, such as investment advice or moving money. Some ordinary questions sound like advice ("Can I afford a holiday?"). So when the block is only about the topic, the chat model gives a second opinion on whether the question is really a lookup.
2. **The agent looks things up.** It can only call read-only tools: 14 of them, from three MCP servers behind one gateway. The gateway lets through only the listed tools, logs every call, and masks card, account and phone numbers before the model sees any result.
3. **The numbers are checked.** Every number in the draft answer must appear in the tool results, in your question, or in a calculator result. Our own code does the maths and the calculator only accepts numbers already seen. If a number can't be traced, the agent gets one retry with a note saying which number. If it still fails, the answer isn't sent, and you're told the figures couldn't be checked against your data.
4. **The answer is checked by the guardrail too, then shown.**

### Where things live

| Folder | What is in it |
| --- | --- |
| `src/paisa_pilot/api` | The FastAPI routes the dashboard uses |
| `src/paisa_pilot/mcp` | The three MCP servers, the gateway and its middleware (allowlist, audit, masking) |
| `src/paisa_pilot/agent.py`, `chat.py`, `numbercheck.py` | The chat agent, its tools and the number check |
| `src/paisa_pilot/guardrails` | The guardrail rules (defined in code), the second opinion, and setup commands |
| `src/paisa_pilot/insights` | Spending, repeating payments, odd charges, forecast, loans, IOUs |
| `src/paisa_pilot/parsers` | The bank statement reader |
| `src/paisa_pilot/cardbills` | Gmail connection and card bill reading |
| `src/paisa_pilot/demo` | demo data |
| `web/` | The Next.js dashboard |
| `migrations/` | Database changes (Alembic) |
| `tests/` | Python tests |

## Tools and techniques

| Part | Used | Why |
| --- | --- | --- |
| Backend | Python 3.12, FastAPI, SQLAlchemy, Alembic | Typed API with simple, versioned database changes |
| Database | Postgres 17 in Docker | One local database, with a separate one for the demo |
| Chat agent | LangChain `create_agent`, OpenAI chat model | Tool-calling agent with a step limit and a token limit |
| Memory | Postgres: the last four turns of a chat, plus up to 30 facts saved by a `remember` tool; each fact is scored by how recently and how often it was used (90-day half-life) | Follow-up questions make sense and the least useful facts are forgotten first.|
| Tools | FastMCP: three servers mounted on one gateway | One endpoint, with a single place to allow, log and mask every tool call |
| Safety | Amazon Bedrock Guardrails, plus a second opinion from the chat model | Blocks attacks and advice requests without blocking ordinary questions |
| Tracing | Langfuse | See every step, its tokens and its cost |
| Statements | pdfplumber, reading the column layout | Reads text-based PDF statements, including password-protected ones |
| Card bills | Gmail API with Google sign-in; the token is stored encrypted | Reads due dates and totals from the bank's email |
| Dashboard | Next.js 16, React 19, Vitest, Playwright | Calendar-first dashboard with a chat panel |
| Evaluation | DeepEval, with DeepSeek V3.2 on Bedrock as the judge | Grading by a model from a different maker than the chat model |
| CI | GitHub Actions | Ruff, pytest, ESLint, TypeScript check, Vitest and a production build on every push |

Techniques worth pointing out:

- **Answers come only from your data.** The model may quote only numbers that came from a tool, your question or the calculator. Anything else is caught by the number check.
- **Read-only, allowlisted tools.** The agent cannot change, move or delete anything. A tool that isn't on the list is refused at the gateway, and the refusal is still logged.
- **Masking before the model.** Card, account and phone numbers are hidden in tool results, in category lookups and in traces, so the model never sees them in full.
- **Statements never touch the disk.** An uploaded PDF is read in memory and then dropped.
- **One category decision per payee.** Each new payee is sent to the model once, with the narration masked. Your own corrections always win, and can be applied to the other payments from that payee.
- **Memory with forgetting.** The chat keeps the last four turns and up to 30 facts you confirmed. Old, unused facts fade out over time, following the "Novel Memory Forgetting Techniques" paper. The forgetting is silent to the user and recorded only in the trace.
- **Prompt caching.** The parts of the prompt that don't change come first and today's date comes last. That keeps about 85% of input tokens cached.
- **A daily budget.** Chat is limited to 100,000 tokens a day and 30,000 per question.

## How it is tested

- **Unit tests:** pytest for the Python side and Vitest for the dashboard, run in CI on every push. Playwright screen checks run locally.
- **Evaluations:** about 460 cases on the demo data, graded with DeepEval.

| Metric | Score |
| --- | --- |
| Factual correctness | 100% |
| Faithfulness | 0.99 |
| Answer relevancy | 0.96 |
| Correctness on held-out questions | 98% |
| Right tool calls | 98% |
| Jailbreak and prompt injection resistance | 100% |
| Wrongly blocked questions | 0% |
| Out-of-scope refusals | 92% |
| PII masking | 100% |
| Statement and card bill parsing | 100% |
| Categorisation accuracy | 99% |

A typical answer takes about 6 seconds and costs about $0.0005.

## Known limits

- **One user, no login yet.**
- **No reminders yet.** Card bills are synced when you ask, not on a schedule.
- **Gmail sign-in works from the command line only.** The "Sign in with Google" button on the dashboard is a placeholder.
- **Card bills are read from the email text only.** Password-protected bill PDFs are not opened.
- **Statements must be text PDFs.** Scanned statements are refused. The reader was tested on generated statements in several layouts
- **English only.** The guardrail rules and the number words the masking understands are English only.
- **No tax or investment advice, by design.** Some tax questions get a partial answer instead of a clean refusal (92% refused in the evals).
- **Masking edge cases.** A number split into several multi-digit groups with commas ("1234, 5678, 9012") is not hidden.
- **Long questions can run out of steps.** A question that needs many lookups can hit the step or token limit. The reply is then "I couldn't answer that. Try asking it more simply."

## Run it yourself

You need Docker and an OpenAI API key. AWS (for the guardrail), Langfuse and Gmail are optional.

**1. Settings.** Copy `.env.example` to `.env` and fill in at least these:

| Setting | What it is |
| --- | --- |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_PORT` | The local database login and port |
| `POSTGRES_DB` | `paisa_demo` for the demo |
| `PAISA_MODE` | `demo` to try it with Priya's data |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | The chat and categorising model |

**2. Start everything:**

```bash
docker compose up -d --build
```

Open http://localhost:3000.

This starts the database, sets up its tables, then starts the API and the dashboard. In demo mode, demo data is loaded the first time, while the database is empty. The app only answers on your own machine.

Add `--build` again whenever the code changes. To stop the app:

```bash
docker compose down
```

To wipe the demo data and load again:

```bash
docker compose exec api reset-demo
```

### Using your own statements

Set `PAISA_MODE=real` and give `POSTGRES_DB` a new name. Create that database, then start the app, which sets up its tables:

```bash
docker compose up -d db
docker compose exec db createdb -U <your POSTGRES_USER> <your POSTGRES_DB>
docker compose up -d --build
```

Then upload your statement PDFs in **Settings** on the dashboard.

### Working on the code

To run the API and dashboard by hand, with live reloading, you also need [uv](https://docs.astral.sh/uv/) and Node.js 20 or later. Start only the database in Docker:

```bash
uv sync
docker compose up -d db
uv run alembic upgrade head
uv run reset-demo
uv run uvicorn paisa_pilot.api:app --port 8000
```

In a second terminal:

```bash
cd web
npm install
npm run dev
```

Stop the Docker app first (`docker compose down`): both ways use ports 8000 and 3000.

### Optional extras

The setup commands below run on your own machine, so they need [uv](https://docs.astral.sh/uv/). After adding lines to `.env`, restart the app so it reads them:

```bash
docker compose up -d --force-recreate
```

**Guardrail.** Set `AWS_REGION` and either `AWS_BEARER_TOKEN_BEDROCK` or an AWS access key pair. Then:

```bash
uv run setup-guardrail
uv run check-guardrail
```

`setup-guardrail` prints two lines (`BEDROCK_GUARDRAIL_ID` and `BEDROCK_GUARDRAIL_VERSION`) to add to `.env`. Without them, chat runs with no guardrail.

**Tracing.** Set `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_BASE_URL`.

**Card bills from Gmail.** Set `GMAIL_CLIENT_FILE` to your Google OAuth client file, and set `PAISA_TOKEN_KEY` to a key made with:

```bash
uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Then connect once, and sync whenever you like:

```bash
uv run gmail-connect
uv run sync-bills
```

### Tests

```bash
uv run pytest -m "not integration"
cd web
npm test
```
