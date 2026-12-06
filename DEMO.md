# Demo

## 1. Live app
Link: TODO (add after deploy)

The app may be asleep. If you see **Wake up**, click it and wait about 30 seconds.

Screenshot: TODO

## 2. Demo Test logins
- Owner: `Owner(Demo)` / `123`
- Staff: `Staff(Demo)` / `123`

## 3. Owner walkthrough
a. Log in as `Owner(Demo)`. Open **Upload CSVs** and click **ClubReady (Main build)**. Or upload the files in `tests/test_files/01_clubready`. Click **Run report**, then **Run**.
b. Open **Dashboard** to see **Open Flags**, **High**, **Follow-ups Due**, and **Revenue at Risk / Year**.
c. Open **At-Risk Members** to see the ranked list. The flag type is the main signal. Click **Open** on a member to see its two-sentence explanation and next step in **Overview**.
d. Open **Follow-ups** and choose a staff member in **Assigned to** on a member's card.

## 4. Staff walkthrough
Log out, then log in as `Staff(Demo)`. Open **My Follow-ups**. For one member, choose **Contacted** in **What happened**, write a **Note**, and click **Save**. For another, choose **Escalate**, add a note, and click **Save**.

## 5. Owner review
Log out and log back in as `Owner(Demo)`. Open **Follow-ups**, then **Escalated**. Choose **Approve** or **Decline** in **What happened** and click **Save**. Open **Gym Setup**, then **Activity log**, to see the recorded actions.

## 6. What to notice
- Staff cannot open owner pages or see prices.
- Member names are encrypted in the database.
- If the AI limit is reached, saved explanations remain and remaining explanations use template sentences. The app keeps working.

## 7. Run locally
Use these commands from the README:

```bash
cd Membership-Retention-Software
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Set `DB_KEY` in `.streamlit/secrets.toml` as described in the README, then start the app:

```bash
streamlit run app.py
```

After stopping the app, run the tests:

```bash
python -m pytest
```

## 8. Expected results
With the ClubReady sample, the report flags 102 members: 29 High, 44 Medium, and 29 Low.