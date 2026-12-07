# Demo

Use [README setup](README.md#setup) and [Run](README.md#run) to start the app.

## Owner
1. Click **Log in as Owner (Demo)**.
2. Open **Upload CSVs** and click **ClubReady (Main build)**.
	Screenshot: Add `docs/screenshots/owner-upload.png` here.
3. Click **Run report**, then **Run**.
4. Check **Dashboard** for **Open Flags**, **High**, **Follow-ups Due**, and **Revenue at Risk / Year**.
	Screenshot: Add `docs/screenshots/owner-dashboard.png` here.
5. Open **At-Risk Members**. Click **Open** on a member to read the explanation in **Overview**.
	Screenshot: Add `docs/screenshots/at-risk-member.png` here.
6. In **Follow-ups > To do**, click **Assign staff**, choose a **Staff member**, then click **Save assignment**. The card appears in **Assigned**.
	Screenshot: Add `docs/screenshots/assigned-follow-up.png` here.

## Staff
1. Log out and click **Log in as Staff (Demo)**.
2. Open **My Follow-ups**. Choose **Contacted**, enter a **Note**, and click **Save**.
3. On another card, choose **Escalate**, enter a note, and click **Save**.
	Screenshot: Add `docs/screenshots/staff-follow-ups.png` here.

## Owner decision
1. Log out and click **Log in as Owner (Demo)**.
2. Open **Follow-ups > Escalated**. Choose **Approve** or **Decline** in **What happened**, then click **Save**.
3. Open **Gym Setup > Activity log** to see recorded actions.
	Screenshot: Add `docs/screenshots/owner-decision.png` here.

## Try these cases
- Enter a wrong password. The login page says **Wrong username or password.**
- Upload an empty CSV in **Upload CSVs**. The page says **This file is empty.**
- Try to open **At-Risk Members** as staff. The page says **Only the owner can view this page.**
- Remove `DB_KEY` from secrets. The app stops with **Encryption key missing**.
- When the 50-request daily AI limit is reached, saved explanations stay. Remaining explanations use template sentences until the next run.

## Expected results
The ClubReady sample produces 102 open flags: 29 High, 44 Medium, and 29 Low.
