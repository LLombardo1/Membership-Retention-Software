# Demo

Use [README setup](README.md#setup) and [Run](README.md#run) to start the app.

## Owner
1. Click **Log in as Owner (Demo)**.
2. Open **Upload CSVs** and click **ClubReady (Main build)**.
3. Click **Run report**, then **Run**.
4. Check **Dashboard** for **Open Flags**, **High**, **Follow-ups Due**, and **Revenue at Risk / Year**.
5. Open **At-Risk Members**. Click **Open** on a member to read the explanation in **Overview**.
6. In **Follow-ups > To do**, click **Assign staff**, choose a **Staff member**, then click **Save assignment**. The card appears in **Assigned**.

## Staff
1. Log out and click **Log in as Staff (Demo)**.
2. Open **My Follow-ups**. Choose **Contacted**, enter a **Note**, and click **Save**.
3. On another card, choose **Escalate**, enter a note, and click **Save**.

## Owner decision
1. Log out and click **Log in as Owner (Demo)**.
2. Open **Follow-ups > Escalated**. Choose **Approve** or **Decline** in **What happened**, then click **Save**.
3. Open **Gym Setup > Activity log** to see recorded actions.

## Try these cases
- Enter a wrong password. The login page says **Wrong username or password.**
- Upload an empty CSV in **Upload CSVs**. The page says **This file is empty.**
- Try to open **At-Risk Members** as staff. The page says **Only the owner can view this page.**
- Remove `DB_KEY` from secrets. The app stops with **Encryption key missing**.
- When the 50-request daily AI limit is reached, saved explanations stay. Remaining explanations use template sentences until the next run.

## Expected results
The ClubReady sample produces 102 open flags: 29 High, 44 Medium, and 29 Low.
