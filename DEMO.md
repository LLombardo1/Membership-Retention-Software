# Demo

Use [README setup](README.md#setup) and [Run](README.md#run) to start the app.

## Owner flow
1. Click **Log in as Owner (Demo)**.

   Caption: The login page has a demo button for each role.
   ![Owner login](docs/screenshots/01-login.png)

2. Open **Upload CSVs**.

   Caption: The ClubReady sample button is on this page.
   ![Upload CSVs](docs/screenshots/02-upload-csvs.png)

3. Click **ClubReady (Main build)**.

   Caption: The sample gym and plan prices have loaded.
   ![Sample gym loaded](docs/screenshots/03-sample-gym-loaded.png)

4. Click **Run report**, then **Run**.

   Caption: Choose whether to write explanations with AI.
   ![Run report dialog](docs/screenshots/04-run-report-dialog.png)
   Caption: The app is building member profiles and flags.
   ![Report running](docs/screenshots/05-report-running.png)

5. Check the report results.

   Caption: The sample produced 102 flags: 29 High, 44 Medium, and 29 Low.
   ![Report results](docs/screenshots/06-report-done.png)

6. Open **At-Risk Members** and review the ranked list.

   Caption: The list shows severity, visits, revenue at risk, and assignment.
   ![At-Risk Members](docs/screenshots/07-at-risk-members.png)

7. Assign a member to staff. Open **Assign staff**, choose a **Staff member**, and click **Save assignment**.

   Caption: Choose a staff member for the follow-up.
   ![Assign staff](docs/screenshots/08-assign-staff.png)
   Caption: The saved assignee appears in the Assigned view.
   ![Assigned to staff](docs/screenshots/09-assigned-to-staff.png)

8. Click **Open** on a member to read the explanation in **Overview**.

   Caption: The explanation compares usual and recent visits using numbers only.
   ![Member AI explanation](docs/screenshots/10-member-ai-explanation.png)

9. After staff records contact, open the member to view the saved note.

   Caption: The member card shows the Contacted action and note.
   ![Member contacted note](docs/screenshots/11-member-contacted-note.png)

## Staff flow
1. Log out and click **Log in as Staff (Demo)**.
2. Open **My Follow-ups**. Choose **Contacted**, enter a **Note**, and click **Save**. Choose **Escalate** on another card and save a note.

   Caption: Staff see their assigned work and status groups.
   ![Staff My Follow-ups](docs/screenshots/12-staff-my-follow-ups.png)

## Owner overview
The owner can check the same report totals and search the full member list.

Caption: The Dashboard shows open flags, follow-ups due, and revenue at risk.
![Dashboard](docs/screenshots/13-dashboard.png)

Caption: The Members page lists plans, status, last visit, and severity.
![Members list](docs/screenshots/14-members-list.png)

## Owner decision
Log back in as `Owner(Demo)`. Open **Follow-ups > Escalated**. Choose **Approve** or **Decline** in **What happened**, then click **Save**. Open **Gym Setup > Activity log** to see recorded actions.
