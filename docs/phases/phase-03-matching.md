# Phase 3 — Eligibility, matching and quick finder release

**Estimate:** 4–6 days  
**Goal:** Deliver the first useful version within 2–3 weeks of starting Phase 0.

- [x] Filter by role, location, employment type, workplace type, excluded employers and freshness.
- [x] Check explicit mandatory experience, graduation year, degree, academic/backlog requirements, availability, internship duration and work authorization when specified.
- [x] Separate mandatory requirements from preferred skills. Treat ambiguous requirements or unknown facts as review-needed; never interpret missing evidence as eligibility.
- [x] Rank eligible jobs using simple configurable keyword/skill weights; show why a job fits or does not fit.
- [x] Flag disclosed fees, fee-based internships, training programs, suspicious domains and redirects with evidence. Do not automatically declare an employer fraudulent.
- [x] Provide eligible, review-needed and ineligible views; search, filters, save/skip, application URL and manual applied status.
- [x] Make the local dashboard usable on small screens where practical. Prioritize job discovery over polish.
- [x] Label a small set of 20–50 representative jobs including explicit ineligible and ambiguous examples; record error cases. Do not build a large ML dataset yet.
- [x] Keep semantic embeddings, AI interpretation and pgvector optional; add them later only if measured improvements justify them.

**Done when:** The developer can refresh jobs, see ranked results with eligibility reasons, open official application pages and record manual applications. Aim for 85–90% initial eligibility accuracy on the labeled set, zero known mandatory-ineligible jobs classified as automatically eligible in regression tests, and explicit handling of uncertainty.

**Quick finder release:** Start using JobYukti immediately for genuine job searches and manual applications. Keep it running locally while building Phases 4–7. Fix daily-use bugs first. No automated submission is required for this milestone.

## Verification — 2026-12-11

Phase 2's four completion items were verified before development. Its seven-day observation remains separate. The finder now uses confirmed, unexpired profile details and separate local activity records. Ranking weights apply within each eligibility group. Job choices show the verdict and points. The detail view names matching roles and skills, quotes requirements and explains outstanding checks. Link warnings inspect the posted domain and visible redirect indicators; the app does not follow arbitrary redirect chains.

### Labeled checks

The 24 hand-labeled job examples in `tests/matching/test_matching.py` cover degree and branch, graduation cohorts, years of experience, skills, marks, backlogs, start date, internship length, work authorization, fees, optional qualifications and unclear wording. All 24 matched their expected decisions. No known mandatory failure was labeled eligible. These are regression cases, not an estimate of accuracy on unseen jobs.

For a separate real-data check, the first five saved postings in each of the four source snapshots were reviewed against the confirmed profile. All 20 warranted human review and received that result.

| Saved board and sample | Why review was appropriate |
|---|---|
| Drivetrain: three regional CFO sales postings and two marketing associate postings | The listings ask for sales or marketing experience that the profile does not establish. |
| Enterpret: applied AI research, backend intern, enterprise sales, executive partner and chief of staff | Shipping AI systems, a prior internship or role-specific work history needs evidence. |
| HackerRank: three enterprise sales roles, AI research intern and campus ambassador | Sales history, research experience or participation in campus communities needs checking. |
| Razorpay: partnerships director, communication designer, DevOps, group compliance and lead designer | The postings ask about work authorization, portfolios, DevOps experience or professional qualifications. |

### Real-profile and UI checks

All 103 saved jobs were scored against the user's actual confirmed profile. All 103 needed review. The original profile and four job files had identical SHA-256 hashes before and after testing. On a temporary copy the app displayed ranked results, filtered to local internship listings, fetched a current official posting link, refreshed all four sources, and saved, skipped and recorded a manual application. The phone-width check at 390 pixels showed the search, job list and status form with no page-level horizontal overflow. The running app was restarted after every published code change.

49 unit, integration and regression tests passed with SQL statement authorization denied. No job application was sent.

### Known limits

The parser checks a narrow set of explicit requirements. Mixed prose, alternative qualifications, unrecognized degree equivalents and unsupported numeric formats can send a qualified candidate to review. A missing skill or work history does not prove disqualification. Older saved listings can lack work arrangement, employment type or posting date. Filters show unknown values separately where applicable. The real sample exercised review decisions only; broad real-world eligibility accuracy remains unmeasured. No AI or embedding service is used.

### Profile save and India sourcing check

Original 103 jobs with the saved profile: 0 eligible, 102 need review, 1 ineligible. Both experience answers are missing. Experience and internship now share a single save button. The finder reads the saved profile. Evaratus and Altimate.ai returned 404 and were marked closed.

The following postings appeared in the official feeds and their individual links responded successfully. Some require one year of experience. Future board refreshes can import other openings.

| Company | Verified posting | Location | Passes both finder filters |
|---|---|---|---|
| Black Duck | [Software Engineer- SDET 1](https://job-boards.greenhouse.io/blackduck/jobs/4965228008) | Bangalore | No |
| DeepIntent | [Software Engineer - Data](https://job-boards.greenhouse.io/deepintent/jobs/5987259004) | Pune, India | No |
| NK Securities Research | [Data Engineer](https://job-boards.eu.greenhouse.io/nksecuritiesresearch/jobs/4990740101) | Gurugram, Haryana, India | No |
| NK Securities Research | [Software Developer](https://job-boards.eu.greenhouse.io/nksecuritiesresearch/jobs/4470703101) | Gurugram, Haryana, India | No |
| Stripe | [Software Engineer, New Grad](https://stripe.com/jobs/search?gh_jid=8130876) | Bangalore | No |
| TrueFoundry | [Frontend Intern](https://app.careerpuck.com/job-board/truefoundry/job/5127144008?gh_jid=5127144008) | Bengaluru | Yes |
| CLO Virtual Fashion | [Software Development Engineer – Intern](https://jobs.lever.co/clovirtualfashion/bc3b8583-7d1b-45ec-a109-a93517da4fe4) | Bengaluru | Yes |
| CRED | [fraud analytics engineer](https://jobs.lever.co/cred/913a6616-78c9-4ca3-8c92-67ddea8a80df) | bengaluru | No |
| Hevo Data | [Associate Software Development Engineer (SDE) Intern](https://jobs.lever.co/hevodata/993a3ed3-3014-432f-b0f4-28d300d58d9a) | Bangalore, India | Yes |
| Hevo Data | [SDE I](https://jobs.lever.co/hevodata/6cbbe304-e065-4711-bf3e-756795d2bc2a) | Bangalore, India | Yes |
| Weekday | [Software Engineer Intern](https://jobs.lever.co/weekdayworks/a86efff4-1c2e-43fc-8ecb-dc8f873db2f1) | Bengaluru | Yes |
| AQR Capital Management | [Engineering - Quant Research Development - PI Analytics- Analyst](https://careers.aqr.com/jobs?gh_jid=8432928&gh_jid=8432928) | Bengaluru | No |
| ClearView Healthcare Partners | [Data Analyst - Advanced Analytics](https://job-boards.greenhouse.io/clearviewhealthcarepartners/jobs/5037799008) | Gurgaon, Haryana, India | No |
| Netradyne | [Database Engineer](https://www.netradyne.com/company/careers?gh_jid=4729961005) | Bengaluru, Karnataka, India | No |
| Prodigal | [Forward Deployed Engineer - AI Agents](https://job-boards.greenhouse.io/prodigal/jobs/5260510007) | Bengaluru | No |
| Rhombus Power | [Assistant Forward Deployment Data Engineer](https://job-boards.greenhouse.io/rhombuspower/jobs/7808664003) | New Delhi, Delhi, India | No |
| Sigmoid | [Data Scientist](https://job-boards.greenhouse.io/sigmoid/jobs/8951153002) | Bengaluru, Karnataka, India | No |
| Aera Technology | [Associate Data Scientist – Modeling, Analytics & Pipelines](https://jobs.lever.co/aeratechnology/82c617f3-333b-4e91-b45c-f7990a2a8530) | Pune, India | No |

### Remaining questions after the requirement-save audit

Each row asks whether you meet the quoted requirement. Identical questions appear once.

| Company | Do you meet this requirement? |
|---|---|
| Wayground | A genuine interest in building products and solving real-world problems using technology |
| Enterpret | A systems mindset: you think in interfaces, data contracts, failure modes, and rollout plans — not just model tweaks |
| Drivetrain | AI/ML Exposure: Familiarity with concepts such as RAG, Agentic AI, and LLMs |
| Wayground | Ability to understand unfamiliar codebases, pick up new technologies quickly, and work across different areas of engineering |
| Wayground | Ability to write clean, maintainable, and efficient code |
| CLO Virtual Fashion | Able to commit to the full 12-month term |
| Drivetrain | Academic Background: Currently pursuing or recently completed a degree in Computer Science or a related field |
| Enterpret | At least one substantial project where you owned a system end-to-end — designed it, built it, and dealt with what broke |
| Wayground | Availability to commit to a full-time, 6-month internship and work from our Bangalore office five days a week |
| Merkle Science | Available for hybrid work in Bangalore |
| Merkle Science | Available for hybrid work in Bangalore (3 days/week) |
| Wayground | Available for onsite work in Bangalore (five days a week) |
| Hevo Data | Available for onsite work in Bangalore, India |
| CLO Virtual Fashion | Available for onsite work in Bengaluru |
| Hevo Data, Merkle Science, Wayground, Weekday | Available to work full-time |
| Enterpret | Available to work full-time onsite in Bengaluru for the internship duration, with intent to convert to a full-time role |
| Hevo Data | B Tech in Computer Science or equivalent from a reputed college |
| Hevo Data | Basic object-oriented programming skills and familiarity with design principles |
| Merkle Science | CSE, IT, or closely related computer science branches only |
| Karya | Currently pursuing or recently completed a Bachelor's or Master's in Computer Science, Machine Learning, NLP or a related field |
| CLO Virtual Fashion | Daily, hands-on use of AI tools (such as LLM assistants and coding agents) and the judgment to verify their output |
| Enterpret | Demonstrated AI/ML project depth — coursework, research, open-source, hackathons, or prior internships where you've built something non-trivial with LLMs and evaluated it rigorously |
| Merkle Science | Duration: 1 year |
| Hevo Data | Exposure to data pipelines or APIs |
| Wayground | Familiarity with using AI coding tools to accelerate development, debug, explore solutions, and improve productivity |
| Merkle Science | Final year (graduating 2027) B.Tech/B.E./Dual Degree students |
| Hevo Data | Foundational knowledge of REST APIs (e.g., making calls, handling JSON) – no deep expertise needed |
| Hevo Data | Freshers with experience in software development, ideally with internships in integrations or data tools |
| Merkle Science | From IIT / NIT / IIIT only |
| Wayground | Hands-on experience with AI is a must |
| Karya | Methodical debugging skills, and willingness to dig into unfamiliar systems when something breaks |
| Merkle Science | Post-internship: High performers may be offered a full-time role, subject to a 2-year service lock-in period |
| Drivetrain | Practical Experience: Demonstrated ability to build and showcase end-to-end projects in AI/ML or related fields |
| Hevo Data | Proficiency in Java/TypeScript/Python, good problem-solving with data structures and algorithms |
| TrueFoundry | Pursuing B.E/B.Tech in Computer Science Strong fundamentals in HTML, CSS, JavaScript Familiarity with React.js or modern frontend frameworks Understanding of APIs and web application architecture Eye for UI/UX and detail-oriented development Strong problem-solving and learning mindset Ability to work in a fast-paced startup environment |
| CLO Virtual Fashion | Recent graduate or current student in computer science, software engineering or a related engineering field, with a CGPA of 8.0 and above |
| Enterpret | Solid engineering skills in Python: you write clean, testable code, debug at system boundaries, and are comfortable in production-style stacks |
| Karya | Solid foundation in probability and statistics |
| CLO Virtual Fashion | Solid programming skills in at least one of Python, TypeScript/JavaScript or Java, shown through coursework or personal projects |
| Merkle Science | Stipend: [As per company policy] |
| Karya | Strong Python and comfort working with data (pandas or similar) |
| Merkle Science | Strong academic record and demonstrated coding ability (via projects, competitive programming, or coursework) |
| Hevo Data | Strong analytical and logical thinking for real-world challenges |
| Wayground | Strong programming fundamentals and a good understanding of data structures, algorithms, and problem-solving |
| Drivetrain | Technical Skills: Strong understanding of DSA (Data Structures & Algorithms), system design, and problem-solving |
| Merkle Science | Work Mode: Hybrid (3 days/week in office, 2 days work-from-home) |
| Karya | Working knowledge of LLMs and modern ML, and familiarity with calling models via APIs |
| CLO Virtual Fashion | Working knowledge of REST APIs, JSON and Git |
| Enterpret | Working knowledge of modern LLMs — prompting, fine-tuning, retrieval, agents, or evaluation |
| Wayground | You should have experimented with LLMs, AI APIs, AI-powered applications, agents, or similar technologies through projects, internships, hackathons, or personal explorations |
| Enterpret | You've gone deeper than a tutorial on at least one of these |
| Hevo Data | eagerness to learn concurrency and performance basics |
| Merkle Science | ❤️ Well Being, Compensation and |

### Precision and roadmap gate review

All three reviewed sets met the requested extraction thresholds. The original 24 labeled eligibility regressions also passed. The finder workflow and uncertainty handling meet the documented Phase 3 completion criteria on the tested fixtures. Phase 4 is on hold for user review. The new 20-employer sample still produced 19 extra and five missed requirement labels, and it contained no checker-eligible job for this profile. [Measurements, false positives and remaining questions](phase-03-precision-review.md)

### Direct-employer blind evaluation

Phase 3 remains open. On 25 previously unused employers the frozen checker achieved 43.3% anchor precision, 47.5% recall, zero wrong Eligible decisions and zero of five expected positives recognized. One review case was wrongly rejected. The release accuracy gate failed. [Root causes, rule changes and holdout evidence](phase-03-generalization.md)

### Local model evaluation

Both sets contained 25 direct employers and five expected positives. The new labels and input snapshots were saved before scoring. The old labels were preserved. Both methods used the current saved profile. The comparison uses the previous audit's literal anchor metric, which can miss correct paraphrases.

| Set and method | Precision | Recall | Wrong Eligible | Positives recognized |
|---|---:|---:|---:|---:|
| Original, rules | 43.3% | 47.5% | 0 | 0/5 |
| Original, local model with fallback | 49.5% | 27.3% | 0 | 0/5 |
| New, rules | 20.6% | 48.7% | 1 | 1/5 |
| New, local model with fallback | 59.3% | 41.0% | 0 | 0/5 |

All 50 model-backed decisions went to review. Two original postings needed the rule fallback after incomplete model output. Item validation rejected one or more requirements on 18 other original postings and 16 new postings. Local API fees were $0 per posting. The Akshora duration and learning opportunity now go to review even on the fallback path. Automated eligibility remains below the release threshold. Phase 4 stays on hold. A future assisted application workflow should require the user to review the full employer posting and approve each application.

[Original results](llm-results-direct-employer-labels-20261211T175932Z.json) · [New sealed labels](llm-blind-labels-20261211T182205Z.json) · [New results](llm-results-llm-blind-labels-20261211T182205Z.json)
