# Phase 3 generalization audit

Phase 4 is on hold. The direct-employer holdout failed the extraction and positive-decision targets.

| Sample | Gold conditions found | Extra clauses | Missed conditions | Precision | Recall | Wrong Eligible | Expected positives recognized |
|---|---:|---:|---:|---:|---:|---:|---:|
| Previous blind set, before fixes | 123 | 41 | 25 | 75.0% | 83.1% | 0 | 0/3 |
| Same set, after fixes | 147 | 19 | 1 | 88.6% | 99.3% | 0 | 0/3 |
| New blind set, 25 employers | 87 | 114 | 96 | 43.3% | 47.5% | 0 | 0/5 |

The [sealed labels](direct-employer-labels-20261211T175932Z.json) include each employer link, gold conditions, expected verdict, profile hash, and rule hashes. The [results](phase-03-generalization-results.json) contain all matched, extra and missed items and each verdict's reasons. The posting snapshots are in `data/audits/20261211T175932Z/inputs.json`. The labels were saved before scoring. The checker and profile hashes were verified before the run. Each selected employer appeared once and was checked against the previous evaluation files and saved listings. The five expected positives were selected using the confirmed profile. Their prevalence does not estimate the share of all jobs that fit.

The legacy precision calculation counts a recovered gold phrase as one hit, and an extracted clause with no matching phrase as one extra. A clause can cover several phrases. Paraphrases can be counted as misses and partially correct clauses can receive full credit. These are anchor-coverage metrics. Eligibility uses the normal application checker.

## All 41 previous extractions, grouped by cause

| Root pattern | Count | Evidence and treatment |
|---|---:|---|
| Synthetic employment type in the evaluation input | 15 | Every fresher posting from the second source was tagged full-time, including two explicitly part-time roles. Preserved the frozen inputs and the real full-time gate for replay. New inputs use full-time metadata only when the posting says so. |
| A summary of skills treated as extra mandatory qualifications | 16 | Scikit-learn ×3, pandas ×3, Python ×2, TensorFlow ×2, PyTorch ×2, large language models, NumPy, LangChain and OpenCV. A plain Skills section following a qualifications list no longer promotes optional or duplicate tags. Explicit required-skills sections still qualify. |
| Welcomes and waivers | 5 | Two general invitations to students or career switchers, one welcome for all educational backgrounds, one AI-degree waiver and one welcome mentioning example programming languages. Invitations and explicit waivers do not generate questions. |
| Communication alone | 1 | Explaining results clearly in writing is non-blocking. |
| Technical and interpersonal requirements mixed | 1 | The debugging requirement also mentions an organized approach. Retained debugging as technical. |
| Explicit restrictions missing from the gold anchors | 2 | A related bachelor's degree and an exclusion for the 2023 and later cohorts. Retained both. |
| Proficiency paraphrase absent from the anchors | 1 | “Know JavaScript well” is an explicit skill requirement. Retained it. |

## All 25 previous misses, grouped by cause

| Root pattern | Count | Evidence and treatment |
|---|---:|---|
| Experience field after compensation | 15 | A standalone Experience heading now ends the salary section. An explicit zero-experience condition is recognized as satisfied. |
| Duration embedded in an overview or compensation section | 4 | Two three-month variants, one six-month variant and a labeled three-month duration. A concrete internship term can survive a compensation heading. |
| Work arrangement mixed with a soft trait | 2 | Preserved the remote-environment condition in independent-work statements. |
| Applicant notes following responsibilities | 2 | Restored the hands-on coding requirement and the six-day office schedule. |
| State restriction in introductory prose | 1 | Recognized an explicit state-only restriction. |
| Interpersonal trait in the gold set | 1 | Logical thinking and problem-solving alone remain non-blocking. This accounts for the remaining replay miss. |

## Decisions and evidence

| Previous expected positive | Why the old checker asked | What still needs evidence after the fixes |
|---|---|---|
| NxtGenSec | Skill tags repeated the requirements. Learning benefits and an invitation were also treated as prerequisites. | Five clauses remain about AI/ML/LLMs, programming, tools/libraries/APIs, software development and degree fit. |
| ThinkNovaa, Artificial Intelligence Intern | Optional framework tags generated extra questions. The duration and remote-work condition were missing. | Five clauses remain about the three-month remote term, remote independent work, AI/ML/deep learning, Python and neural networks/NLP. |
| Jobs4PanIndia | An AI-degree waiver, open invitations and optional framework tags became questions. The no-experience condition was not resolved. | Four clauses remain about language choice, AI/ML concepts, programming with interest in AI, and three-month availability. |

The old positive labels inferred some answers from related projects and longer internship commitments. The checker still cannot establish all those conditions from the exact confirmed answers. Skill suggestions show affirmative source evidence. A compound needs every part. A source that says “or” does not establish both alternatives. A previously answered equivalent can suggest Yes or No. A new wording needs confirmation before the checker uses it. Saving a shared question records the wording shown for the covered jobs. Older canonical-only answers can reappear as suggestions.

Joining dates now enter review, including immediate start, join-by and available-from wording. A precise ISO cutoff can also be checked against confirmed date availability. The saved Weekday Software Engineer Intern now explicitly asks about an immediate start.

## Release blockers

The 25 new employers produced 23 review and two ineligible decisions. All five expected positives went to review. Unheaded role cards lost prerequisites, application instructions and form fields became questions, and technical headings such as “Required skills” were missed on some pages. The five reference positives were Lunetron, Kwiko, DeepCognix, GOBT and Lanmea. The checker incorrectly rejected Akshora after reading an invitation to gain experience as a prior-experience requirement. It rejected GTPL for a concatenated set of form options, even though the actual disqualifier was the graduation cutoff. Extraction and decision accuracy both need improvement. These 25 postings are now a disclosed evaluation set.
