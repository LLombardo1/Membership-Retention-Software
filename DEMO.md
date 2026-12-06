# Demo

## 1. Live app
Link: https://mrp-prototype.streamlit.app/

The app may be asleep. If you see **Wake up**, click it and wait about 30 seconds.

Screenshot: TODO

## 2. Logins
- Owner: `Owner(Demo)` / `123`
- Staff: `Staff(Demo)` / `123`

## 3. Owner walkthrough
1. Log in as `Owner(Demo)`. Open **Upload CSVs** and click the pre loaded data **ClubReady (Main build)**. It loads the sample files and plan prices.

  Screenshot: TODO

2. Click **Run report**, then **Run**.

  Screenshot: TODO

3. Open **Dashboard**. Check **Open Flags**, **High**, **Follow-ups Due**, and **Revenue at Risk / Year**.

  Screenshot: TODO

4. Open **At-Risk Members** for the ranked list. The row shows the flag type (main signal). Click **Open** to see the two-sentence explanation in **Overview**.
  When AI is enabled, the explanation compares usual and recent visits using numbers only; member names are not sent.

  Screenshot: TODO

5. Open **Follow-ups** and choose a staff member in **Assigned to** on a member's card.

  Screenshot: TODO

## 4. Staff walkthrough
1. Click **Log out**, log in as `Staff(Demo)`, and open **My Follow-ups**.

  Screenshot: TODO

2. On one card, choose **Contacted** in **What happened**, enter a **Note**, and click **Save**. On another card, choose **Escalate**, add a note, and click **Save**.

  Screenshot: TODO

## 5. Owner decision
1. Click **Log out**, log in as `Owner(Demo)`, open **Follow-ups**, then open **Escalated**.

  Screenshot: TODO

2. Choose **Approve** or **Decline** in **What happened** and click **Save**. Open **Gym Setup** and **Activity log** to see the actions.

  Screenshot: TODO

## 6. Error paths to try
1. On **Upload CSVs**, upload an empty CSV. The page reports that the file could not be read and says **This file is empty.**

  Screenshot: TODO

2. Log in as `Staff(Demo)` and try to open **At-Risk Members** directly. The page blocks access with **Only the owner can view this page.**

  Screenshot: TODO

3. If the AI daily limit is reached, the report says **Daily limit of 50 requests reached**. Saved explanations stay; explanations not written use template sentences until the next run.

	Screenshot: TODO

## 7. Expected results
With the ClubReady sample, the report flags 102 members: 29 High, 44 Medium, and 29 Low.

Screenshot: TODO

## 8. Run locally
Follow [Set up on Mac](README.md#set-up-on-mac) and [Run on Mac](README.md#run-on-mac).