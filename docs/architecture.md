## Architecture

```mermaid
flowchart LR
    Owner[Owner] --> UI[Streamlit pages]
    Staff[Staff] --> UI
    UI --> Ingestion[Ingestion<br/>csv_import]
    Ingestion --> Store[Data Store<br/>database / SQLite<br/>encrypted names]
    Store --> Profiles[Member profiles<br/>patterns]
    Profiles --> Rules[Flag rules<br/>flags]
    Rules --> AI[AI Model Service<br/>explain]
    AI --> Gemini[Gemini]
    AI --> Saved[Saved explanation]
    AI --> Template[Template fallback]
    Gemini --> Recommendation[At-Risk Members<br/>Follow-ups]
    Saved --> Recommendation
    Template --> Recommendation
    Recommendation --> Assignment[Owner assignment]
    Assignment --> FollowUp[Staff follow-up]
    FollowUp --> Escalation[Owner decision]
    Assignment --> Monitor[Validation / Monitoring<br/>actions + queries activity log]
    FollowUp --> Monitor
    Escalation --> Monitor
    UI --> Monitor
```

Streamlit pages provide upload, dashboard, risk, follow-up, and settings screens.
`csv_import` saves uploaded rows through `database`; names are encrypted in SQLite.
`patterns` builds member profiles, and `flags` applies rules and ranks at-risk members.
`explain` uses Gemini when available, reuses saved explanations, or uses template text.
Owners assign and decide escalations; `actions` and `queries` record work for the activity log.

## Sequence
```mermaid
sequenceDiagram
    Owner->>UI: Upload CSVs
    UI->>csv_import: import_files()
    csv_import->>database: Save rows
    Owner->>UI: Run report
    UI->>patterns: Build profiles
    UI->>flags: Run rules and save ranked flags
    UI->>explain: Explain open flags
    alt Gemini available and under daily limit
        explain->>Gemini: Request explanations
        Gemini-->>explain: Return explanations
    else No key, limit reached, or request fails
        explain->>database: Reuse saved or template explanations
    end
    explain->>database: Save explanations
    UI-->>Owner: Show At-Risk Members
    Owner->>UI: Assign follow-up
    UI->>actions: assign()
    actions->>database: Save assignment and log it
    Staff->>UI: Mark Contacted or Escalate
    UI->>actions: record()
    actions->>database: Save follow-up, history, and log
    Owner->>UI: Approve or Decline escalation
    UI->>actions: record() decision
    actions->>database: Save decision and log
    Owner->>UI: Open Gym Setup / Activity log
    UI->>queries: Read recent activity
    queries-->>Owner: Show recorded actions
```
The owner starts imports and reports from the Streamlit pages.
Profiles and flags are calculated in `patterns` and `flags`, then stored in SQLite.
Explanations use Gemini when available; saved or template text is used as fallback.
Staff record contact or escalation; the owner reviews escalations and checks the activity log.
