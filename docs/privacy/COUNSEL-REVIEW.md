# Privacy and security review package

All sections are **DRAFT FOR COUNSEL REVIEW**. The project is a local development build. Before publishing any notice, identify the legal operator, contact details, supported territories, actual hosting roles, vendors, and verified runtime behavior.

## Privacy notice

**DRAFT FOR COUNSEL REVIEW**

When you create an invited account, the configured training server processes your username, password and invite code. It retains an account ID, role, password hash and invite information so you can sign in and use the app. A short-lived token authorizes your session. When you log sets or workouts, the server stores the records and calculates training comparisons. If you run your own server, you control its infrastructure. If another person runs it, their server receives the account and training data.

The Privacy Center lets you turn optional features on or off separately. Nutrition and readiness choices enable recording in the corresponding feature. A separate choice enables an allergen list. Squads share the events you post. Workout sharing is a separate choice in each squad. Squad fueling requires another choice and selection of a squad for a plan. Optional coaching sends your prompt to Ollama on the configured server. AI memory adds account-specific logs and previous conversation snippets and may use local vector search. Dictation sends a brief audio recording to that server. Food photo processing sends and stores your selected image and stores an unverified estimate. Generated illustrations send prompts to the configured ComfyUI service. Each service runs under the operator’s control and may have its own storage configuration.

Form Lab asks when you start the camera or pick a video. The device analyzes the frames, pose landmarks and repetition estimates. The app serves the model and WebAssembly assets used for analysis. Encrypted offline entries are optional and stored in your browser or app until synced, discarded or expired. A Garmin preview sends your key and selected date through the training server to Garmin and shows its response. YouTube receives the visit when you open an exercise link.

Prospective paid features are described with suggested prices. Live payments and native subscriptions are disabled. If enabled in the future, web checkout would use Stripe to process payment details and would send Stripe a reference to your account and plan. The training server would receive billing identifiers and subscription status. Review the final billing notice, disclosures and cancellation terms before offering payment.

Our product policy prohibits selling or licensing identifiable fitness, nutrition, allergen, wearable, camera or coaching information or disclosing it to data brokers or advertising networks. The app has no advertising pixels or behavioral ad SDKs by default. We do not use your information to train third-party AI models. We do not offer marketing messages or an app diagnostics upload in this build.

Use the Privacy Center to change choices, download an account archive, or delete your account with password confirmation. Withdrawing a choice stops new uses covered by that choice. Stored logs generally remain available in exports until deletion or expiry. Turning off AI memory clears its app-held history and search data. Your own downloads and queues on other devices can be removed from those devices. The operator must track any external backup copies, model-service files and payment records separately.

Operator, privacy contact, rights submission and appeal methods, collection categories and legal bases by territory, data recipients and transfer terms, deadline language, age and parent process, and deployment-effective date are pending counsel and operator review.

## In-product notices

**DRAFT FOR COUNSEL REVIEW**

| Moment | Information to show |
|---|---|
| Account creation | Username, password and invite are required for account access. The configured server receives them and stores a password hash. Optional health settings can be chosen later. |
| Optional purpose | Display a separate default-off choice with the purpose, destination and effect of withdrawal. Distinguish manual readiness from Garmin, photo from nutrition, and chat from memory. |
| Camera / video | Explain processing on the device before Start or file selection. Pose and rep counts are estimates. Provide a stop control and use the device permission dialog when opening camera. |
| Microphone / playback | Explain before the action that a short clip or answer text goes to configured speech services. An OS microphone prompt is separate from the account-level choice. |
| Photo / allergy | A photo may contain identifying details. The server receives the selected image and saves the scan. Estimates and ingredient text screening can miss ingredients and cross-contact. Read the label and manufacturer warnings. |
| Billing | Show suggested prices as proposals. Test web checkout sends account reference and plan to Stripe. Confirm the real price, cadence, merchant, data shared, cancellation and refunds before any live transaction. |
| Export and deletion | Archive contains private data. Provide current-device queue cleanup, operator support for exceptional deletion and backup copies, and specify how to clear other devices. |

## Data-retention schedule

**DRAFT FOR COUNSEL REVIEW**

| Class | Local development retention / disposal |
|---|---|
| Credentials, account, active choices and profiles | Account lifetime, then SQLite deletion. Allergen list is cleared on withdrawal. Server JWTs expire after eight hours, and account deletion invalidates the account ID. Full consent audit history has not been enabled. |
| Registration invites, quota counts | 30 days by the daily retention pass. Account deletion purges linked invites and quota rows. |
| Workouts and sets, logged food and readiness, fueling and squad events | 365 days by record or event date then delete. Future planned event dates start their age clock on the event date. User-created templates, exercise references, targets and squad memberships persist for the account lifetime or until removed. Shared squads with other members transfer ownership on account erasure. |
| Chat, derived memory and vectors | 90 days, or earlier on memory withdrawal and deletion. Collections containing entries that expire are deleted and rebuilt later from eligible records. The app uses logical Chroma deletion. Verify disk compaction and vector backup cleanup for the actual Chroma deployment. |
| Food photo scans and app-generated images | 30 days, with scan/illustration clear controls and account removal. ComfyUI history/output outside the app folder requires operator retention and deletion testing. |
| Exercise frames, pose and selected exercise video | During device session. Standard app flow discards resources on exit. Capture files already owned by the user remain in their own storage. |
| Garmin key and response, voice, in-memory AI without memory | Request or display session. Speech uses an app temporary directory during transcription. Failure recovery, independent service logs and OS caches require deployment validation. |
| Offline queue | 30 days for newly timestamped entries, checked when app opens and on queue reads. Legacy entries without timestamps require discard or sync. Remote devices need local clearing. |
| Application/proxy/security logs and crash reports | Docker Uvicorn access logging is off. No app crash uploader. For any hosted deployment, propose a 14-day maximum for necessary sanitized logs, with controlled incident holds. Proxy, host, OS and externally held log retention remain unconfigured. |
| Operator backups and downloaded exports | No automatic backup creation. Optional managed local directory prunes only named athlete snapshots after 30 days. Protect operator snapshots with encryption, documented location and least privilege. User exports stay under user control. Restore into isolation and reapply verified deletion records before reopening access. Automated restore suppression, off-host backup rotation and backup expiry verification remain deployment blockers. |
| Billing identifiers | Test-only local status rows. An unresolved subscription can pause automated deletion. Establish any lawful retention period for minimum payment/tax records by jurisdiction before launch. Keep the billing exception narrowly separated from health and coaching data. |

## Processor and vendor register

**DRAFT FOR COUNSEL REVIEW**

| Service | Data and role to assess |
|---|---|
| User-operated or future hosted service | Core account and enabled records, auth, files and inference. Determine controller/processor roles, operator agreements, residence, recipients, encryption, subprocessors and access review for the actual deployment. |
| Garmin | Personal key, exchanged token, date and provider response. Verify purpose, terms, restrictions, geography, and actual request trace before enabling on a public service. |
| Stripe | Test checkout and portal metadata, customer, subscription, price and status IDs plus payment details collected by Stripe. Before production verify merchant contracts, role, retention, billing subprocessors, webhooks, cancellation and refunds. |
| Ollama and Chroma | Host-side prompts/documents, local embedding and vector storage. Disable cloud inference on self-operated service and verify egress. Chroma is a library in the user-selected backend and its optional usage telemetry is disabled in the app client. |
| ComfyUI, Whisper, Kokoro | Selected prompts, audio, transcription or speech text. Verify permissions, model/voice installation, custom nodes, download activity, service copies, retention and disposal. |
| MediaPipe and pose asset suppliers | Package WASM and model asset supplied by the app build/operator. Baseline used jsDelivr and Google Cloud Storage during Form Lab use. A real-model Chromium test observed an attempted request to Google’s odml.pa.googleapis.com endpoint. The app’s Content Security Policy blocks third-party connect requests. Verify enforcement in native clients and distribution builds. |
| YouTube | External link destination after user navigation. Its policies govern that visit. The app does not embed a player. |
| Apple / Google, GitHub and build infrastructure | Build/dev services and potential store diagnostics/distribution. Review their actual collection and store disclosure scope. Health APIs and native paid subscriptions remain absent. |

## Incident response and breach notification

**DRAFT FOR COUNSEL REVIEW**

1. Name the incident owner, counsel contact, infrastructure lead and backups lead before any hosted deployment. Keep current contact methods in the operator’s private runbook.
2. Record detection time and time zone. Scope impacted versions, affected territories, systems, user counts and data classes. Distinguish unauthorized access and disclosure. Preserve minimal encrypted evidence, relevant log excerpts and an access-controlled timeline.
3. Contain the incident. Freeze affected integrations, revoke exposed credentials, isolate services, and preserve necessary evidence. Record what was disclosed and to whom when known. Use counsel to resolve retention holds against routine disposal requirements.
4. Ask counsel to determine which notice duties apply and start each clock from its legally defined trigger. In scope for assessment are the FTC Health Breach Notification Rule, HIPAA breach rules if applicable, US state requirements including California and Washington, GDPR Articles 33–34, processor notice duties, and contractual recipients. GDPR Article 33 generally calls for supervisory-authority notice within 72 hours where feasible when notice is required. HBNR FTC, media and individual deadlines vary by circumstances. Counsel must confirm triggers, timing, contents, exceptions and regulator route for the actual event.
5. Assign an owner for each approved notice and record transmission time. Provide accurate incident details, affected information, protective steps and appropriate contact details. Continue updates as facts change and verify cleanup, fixes and restored access. Run a tabletop with exercise-only records before launch.

Primary sources. [FTC HBNR business guidance](https://www.ftc.gov/business-guidance/resources/complying-ftcs-health-breach-notification-rule) · [FTC/HIPAA scope](https://www.ftc.gov/business-guidance/resources/collecting-using-or-sharing-consumer-health-information-look-hipaa-ftc-act-health-breach) · [GDPR](https://eur-lex.europa.eu/eli/reg/2016/679/oj/eng/) · [California Civil Code §1798.82](https://leginfo.legislature.ca.gov/faces/codes_displaySection.xhtml?lawCode=CIV&sectionNum=1798.82.)

## Data-subject request procedure

**DRAFT FOR COUNSEL REVIEW**

1. Offer in-product export, withdrawal and deletion. Assign a privacy contact to receive access, correction, deletion, restriction, portability, authorized-agent and appeal requests where applicable. Confirm receipt and start the applicable deadline.
2. Verify identity in proportion to the request. Use an authenticated session and reauthentication where possible. Avoid collecting new health data or government identifiers for routine requests.
3. Locate the account and storage using account ID. Inspect database and media, Chroma, device queue, signed-in integrations, backups and vendor records. Verify export scope and redact other members’ details. Never include a password hash, token, invite secret or another account’s records.
4. Complete the requested operation where available. For deletion, verify related subscriptions, remove live rows, files and vectors, and give instructions for other devices. Record unresolved logs, service copies or backup restoration obligations, who owns each task, and completion time. Counsel decides lawful exceptions and response language.
5. Deliver exports securely. Document minimal proof of fulfilment with a defined retention and deletion process. Advise on appeals, complaints or refused requests as indicated by applicable law. Retest with two accounts and include accessibility and native clients.

## Counsel decision log

**DRAFT FOR COUNSEL REVIEW**

| Open decision | Review scope and primary source |
|---|---|
| US federal privacy and breach scope | Assess FTC Act unfairness or deception, HBNR personal health record coverage and multichannel sourcing, and HIPAA covered entity/business associate status by product role. Review claims and disclosures against actual deployment. [FTC](https://www.ftc.gov/business-guidance/resources/collecting-using-or-sharing-consumer-health-information-look-hipaa-ftc-act-health-breach) |
| California | Determine CCPA/CPRA applicability based on actual entity and thresholds, sensitive data handling, and applicable cybersecurity audit, risk assessment and ADMT rules. The CPPA lists 1 January 2026 as the regulations' effective date. Confirm applicability and phased deadlines separately for each obligation. [CPPA final rulemaking](https://cppa.ca.gov/regulations/ccpa_updates) |
| Washington and other US states | Assess consumer health data, inferred data, the separate consumer health privacy policy, collection and sharing choices, authorizations, deletion duties and jurisdictional reach. Review all targeted US states and territories for health, biometric, breach and consumer subscription law. [Washington Attorney General](https://www.atg.wa.gov/protecting-washingtonians-personal-health-data-and-privacy) |
| EU/EEA and other Europe | Identify controller, processor, territorial scope, GDPR Article 6 basis and separate Article 9 condition for each health-data purpose, explicit consent and withdrawal where appropriate, DPIA requirement, Chapter V transfers, SCCs, member-state rules, UK and Swiss treatment and applicable ePrivacy conditions. [GDPR](https://eur-lex.europa.eu/eli/reg/2016/679/oj/eng/) · [European Commission SCCs](https://commission.europa.eu/law/law-topic/data-protection/international-dimension-data-protection/standard-contractual-clauses-scc_en) |
| Children and age policy | Determine age strategy, COPPA and parental permission, GDPR Article 8 and national age thresholds, access and safety controls, and app-store family policies. Current invite flow has no age mechanism. [FTC COPPA rule](https://www.ftc.gov/legal-library/browse/rules/childrens-online-privacy-protection-rule-coppa) |
| EU AI Act | Determine provider/deployer roles, scope per AI feature, transparency and labeling duties, AI literacy, documentation requirements, product classification and applicable phased dates using current legal text and Commission updates. [EUR-Lex AI Act](https://eur-lex.europa.eu/eli/reg/2024/1689/oj/eng) · [Commission timetable](https://ai-act-service-desk.ec.europa.eu/en/ai-act/timeline/timeline-implementation-eu-ai-act) |
| General wellness and device boundaries | Evaluate intended purpose and evidence across feature behavior, prompts, outputs and marketing. Review FDA January 2026 general-wellness guidance and European software classification guidance. Resolve claims about symptoms, injury, allergy screening, recovery thresholds and nutrition before public promotion. [FDA](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/general-wellness-policy-low-risk-devices) · [European Commission MDCG guidance](https://health.ec.europa.eu/latest-updates/update-mdcg-2019-11-rev1-qualification-and-classification-software-regulation-eu-2017745-and-2025-06-17_en) |
| Store disclosures and billing | Match Apple privacy labels and Google Data safety to actual traffic, tools and SDKs. Confirm deletion surfaces, billing receipts and regional cancellation/refunds before creating real paid products. [Apple](https://developer.apple.com/app-store/app-privacy-details/) · [Google Play](https://support.google.com/googleplay/android-developer/answer/10787469?hl=en) |

## Product-claim review

**DRAFT FOR COUNSEL REVIEW**

| Feature | Language and substantiation for review |
|---|---|
| Form Lab | Device estimates visible movement and repetitions. Validate against independent human-labelled examples across devices and lighting. No certification of technique, injury prevention or medical assessment. |
| Food and allergy | Ingredient screening is a heuristic. Vision estimates from appearance cannot verify ingredients, allergen safety or cross-contact. Retain label review and confirm estimates never automatically become records. |
| Readiness and fatigue | Present them as trends or basic thresholds using self-reported or provider data. No diagnosis, recovery clearance, injury or illness prediction, or claim that a threshold is medically safe. |
| Coach and group coach | Generated suggestions may be wrong. No diagnosis, treatment, clearance to train or promises of medical outcomes. Test output against simulated injury, allergy and recovery requests. |
| Illustrations and fueling | Illustrations are generated and may depict movement incorrectly. Fueling suggestions are general examples. Review exercise, nutrition, hydration and condition-specific claims with qualified reviewers before launch. |
