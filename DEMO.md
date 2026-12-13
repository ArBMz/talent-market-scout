# Recording guide

Start the app from the project folder with `python web.py` and open the loopback URL printed by the server. Keep the browser on the report. Hide terminals, keys, private files and account details. The first two scenes work on a clean installation.

## 0:00–0:25 · The hiring question

Show the Data Analyst sample. Point out the synthetic label and the difference between ads screened, relevant postings and employers. Explain that the agent turns a hiring request into a brief with evidence.

## 0:25–1:05 · Human review

Choose **New search → Synthetic → Engineer · Texas** with offline screening. Enter **Software Engineer** and **Austin**. Change Austin to Dallas in the plan and review the edit before approving. Explain that LangGraph resumes from checkpoints and the user controls the final search. Offline mode uses known synthetic labels.

## 1:05–1:35 · Evidence and limits

Open **Run notes**. Explain why the graph widened the date window from 14 to 30 days. Open **Evidence**, expand a finding and trace its IDs to the table. Show pay coverage and the salary recommendation. Explain that postings measure employer demand and cannot establish candidate availability.

## 1:35–2:15 · Real data without a new request

If an eligible private snapshot is available, select **New search → Cached Adzuna**. Choose the saved job and review the fixed plan. With the labelled HR Manager snapshot, choose offline reference replay for a predictable result. Explain that this uses saved relevance labels and keyword counts. Point to the collection date, zero calls, withheld salary band and source links. Avoid showing raw postings or private data.

For actual model inference, select **Supervisor only** or **Hybrid** with the required servers running. Describe hybrid routing only if used. Small probability gaps send uncertain cases to the supervisor. Run notes show how many postings needed review.

If no snapshot exists, show the live source selector and explain the one-request confirmation. Cancel without approving to preserve quota.

## 2:15–2:30 · Handoff

Show the Markdown and JSON export options. End with the repository README and architecture diagram. The published sample reports are synthetic and reproducible.
