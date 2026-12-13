# Platform permissions

Only the listed, verified read methods are enabled for named boards in the company registry. Each cell records whether JobYukti has verified permission for that activity. Unverified activities stay disabled.

| Platform | Automated discovery | Assisted form filling | Automated submission |
|---|---|---|---|
| LinkedIn | Unverified | Unverified | Unverified |
| Naukri | Unverified | Unverified | Unverified |
| Indeed | Unverified | Unverified | Unverified |
| Foundit | Unverified | Unverified | Unverified |

Before enabling an activity, record the permitted method, evidence, scope, conditions, and review date. Verify each activity separately. Submission also requires the candidate's authorization.

## Personal job discovery

Reviewed 2026-12-11. For HackerRank, Enterpret and Razorpay, read published jobs using the documented Greenhouse board-list GET endpoint with descriptions. For Drivetrain, read published Lever postings with paginated GET requests. The registry links to each employer's official careers page or hosted board. Both routes are read-only, send no candidate data, respect rate limits and provide no permission for form filling or submission. [Greenhouse Job Board API](https://developers.greenhouse.io/job-board.html) and [Lever Postings API](https://github.com/lever/postings-api).

All other registered companies use manual links. The user opens the official posting and checks availability. Darwinbox, Keka, Zoho Recruit and Freshteam are investigation targets. An employer-approved interface, partnership or license would need to be verified before enabling a feed.
