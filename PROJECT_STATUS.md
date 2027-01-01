# Project Status

## AI Assistant RAG correction

- [x] Traced the uploaded reports through extracted page text, MySQL chunks, embeddings, semantic retrieval, keyword scoring, hybrid ranking, and LLM context.
- [x] Confirmed the stored report page and chunks contain `Blood pressure: 118/76 mmHg`, `Fasting glucose: 92 mg/dL`, and `Hemoglobin: 13.8 g/dL`, all on page 1 with valid 768-dimensional embeddings.
- [x] Confirmed the exact blood-pressure query retrieves the current patient's chunks (semantic approximately 0.59, keyword 1.0, hybrid approximately 0.71); retrieval thresholds and top-k do not remove the evidence.
- [x] Added an extractive answer path for directly labelled blood pressure, glucose, and haemoglobin values. It only uses retrieved patient-scoped chunks and retains source document/page citations.
- [x] Kept the existing grounded LLM path for questions that do not match a labelled fact.
- [x] Ran the six requested questions through the live MySQL-backed RAG pipeline after the change and verified answers and page 1 citations.
- [x] Blood pressure returned `118/76 mmHg`; blood sugar returned `92 mg/dL`; haemoglobin returned `13.8 g/dL`.
- [x] Medicines question found no medicines; blood group and vitamin D questions were answered as absent from the report.
- [x] Verified the fixed blood-pressure answer in the Android Emulator AI Assistant; the screen showed `118/76 mmHg`, the source filename, and page 1. Temporary test account/document data was removed; the preexisting document IDs remained.

## GraphRAG implementation

- [x] Inspected the project and confirmed no prior graph extraction/retrieval code existed; reused the already installed `networkx` dependency and existing document/page/chunk models.
- [x] Added on-demand extraction of explicit measurement, disease, medicine, prescription, and allergy entities from stored chunks.
- [x] Mapped patient-to-report, report-to-page, page-to-chunk, and patient/report/chunk-to-entity relationships with document/page/chunk evidence metadata.
- [x] Added patient-scoped `/qa/graph-ask` retrieval and wired the AI Assistant to it. Existing `/qa/ask` and its RAG implementation were left unchanged.
- [x] Verified graph entity/relationship mapping, source traceability, and patient scoping with `test_graph_retrieval.py`.
- [x] Verified the authenticated graph API against the configured MySQL report and checked the answer and page citation in the Android Emulator.
- [x] Removed the temporary emulator test account and upload; preexisting document IDs 2 and 3 remain.
- Graphs are rebuilt from existing patient chunks at query time; no graph database tables or dependencies were added.

## Data note

The two currently stored reports are named `synthetic_scanned_medical_report.pdf`; their extracted page text explicitly says they are synthetic test documents. The values above are test data and must not be treated as real patient measurements. No other uploaded reports are currently stored in the configured local database.

## Remaining assignment work

- Full Android end-to-end verification remains pending.

## Final verification (2026-12-31)

- [x] Ran backend regression scripts: test_graph_retrieval.py, test_qa_grounding.py, and test_retrieval_mock.py — all passed.
- [x] Ran npx tsc --noEmit from mobile — passed.
- [x] Verified registration/login endpoints, JWT expiry rejection (401), and patient-scoped document/RAG/GraphRAG access with a temporary API test patient; temporary account removed.
- [x] Confirmed the RAG/GraphRAG emulator answer and source citation in the prior emulator verification recorded above.
- [ ] Full Android patient workflow remains unverified: emulator registration could not be submitted because the UI reported required fields empty after unreliable keyboard/scroll input. Dashboard navigation, mobile PDF picker upload/status, Medical History, Recent Reports, and a fresh on-device normal/graph question flow need a stable emulator run.
- [ ] Final full workflow must be repeated with a real test patient/report on Android, including visible upload status and source document/page citations. Keep the current synthetic report clearly identified as test data.

No application source files were changed during this final verification.


## Final Android Emulator run (2026-12-31)

- [x] Inspected `mobile/src/app/register.tsx` and `backend/app/schemas/user.py`. Required fields are full_name (2–150 characters), valid email, phone (10–15 digits; the mobile screen specifically requires exactly 10), past date_of_birth, gender exactly Male/Female/Other, and password (8–128 characters). The screen also requires confirmPassword and exact equality with password.
- [x] Diagnosed the form submission: the first “Please fill in all fields” was caused by no gender selection. After selecting Male, validation showed “Passwords do not match”; the two entered passwords had different lengths. The form has a ScrollView and its Create Account control was reachable, so this was not a keyboard/scroll access defect. No application code was changed.
- [x] Completed registration in Android Emulator for `codex.final.2026@example.com`, then logged in and reached Patient Dashboard.
- [x] Opened Medical Documents, Medical History, and Recent Reports from the dashboard. History and Reports displayed their expected empty states for this new patient.
- [x] Opened the Android PDF document picker; `synthetic_scanned_medical_report.pdf` was listed.
- [ ] The emulator picker did not return the selected PDF to the application. Therefore upload, extraction status, page/chunk counts, and new-patient positive RAG/GraphRAG citation results remain unverified in this run.
- [x] Prior emulator verification of the grounded RAG/GraphRAG answer and source/page citation remains recorded in the sections above.

No application code or backend files were modified during this run. The newly registered emulator test account remains available for continued verification.

## Android PDF picker investigation (2026-12-31)

- [x] Inspected `mobile/src/app/upload-documents.tsx`: the screen requests `application/pdf`, sets `copyToCacheDirectory: true`, handles the SDK result shape (`canceled` plus `assets`), applies a 10 MB check when `size` is supplied, and posts the returned `uri` and `name` as multipart file data before starting extraction.
- [x] Confirmed the installed package is `expo-document-picker` 58.0.5 and Android Expo Go is 58.0.7. The installed API returns `canceled: false` and an `assets` array for success, and `canceled: true`/`assets: null` for cancellation. Native Android copies a selected file into cache when requested.
- [x] Reproduced the picker on Android Emulator. The listed PDF remains in the Android DocumentsUI picker after attempted taps; the picker does not show a selected item or return to the app. No picker result reached JavaScript, so returned URI/name/MIME/size and FastAPI upload/extraction could not be observed.
- [x] No application-code root cause was demonstrated: the result handling, cache option, and multipart URI usage match the installed API. No source code was changed.
- [x] Ran `npx tsc --noEmit` from `mobile` — passed.
- [x] Android picker selection, FastAPI upload, extraction/status refresh, and Medical History/Recent Reports refresh were completed in the follow-up below using keyboard selection in DocumentsUI.


## DocumentsUI emulator follow-up (2026-12-31)

- [x] Confirmed Android 11 / API 30 has `com.google.android.documentsui`, `com.android.externalstorage`, and `com.google.android.providers.media.module` installed. DocumentsUI and providers were enabled; Android Expo Go is version 58.0.7.
- [x] Copied a separately named second PDF into Downloads. DocumentsUI listed both PDFs, but touch taps on either file did not select or return it. The second file had identical SHA-256 content to the first probe, so this checks a second file entry/name, not different PDF contents.
- [x] Tried an additional PDF under `/sdcard/Documents`. The file existed on disk, but DocumentsUI reported that Documents folder as empty; the temporary probe copies were removed afterward. Downloads remains the picker-visible storage location.
- [x] Cleared DocumentsUI app data and reopened the picker; the touch-selection failure remained. This rules out a stale picker session/preferences reset as a fix.
- [x] Verified emulator-side workaround: in the picker, use Tab to move keyboard focus to the listed PDF and press Enter. This returned the asset to the app and visibly started upload/extraction.
- [x] Verified end-to-end on Android: upload succeeded; extraction/indexing reported success; document card refreshed to `completed`, 1 page, 1 chunk; Medical History showed source document ID 6/page 1; Recent Reports showed upload date, counts, and `COMPLETED`; GraphRAG blood-pressure answer returned `118/76 mmHg` with `synthetic_scanned_medical_report.pdf`, page 1, document ID 6.
- [x] No application, backend, RAG, or GraphRAG source was modified.

**Workaround:** keep test PDFs in `/sdcard/Download`. When touch selection does not dismiss DocumentsUI, press Tab until the file row receives focus, then press Enter. Clearing DocumentsUI data did not help. A fresh emulator/AVD with working DocumentsUI touch selection is the durable environment fix if keyboard navigation is unsuitable.

## Explicit diagnosis and HbA1c answer grounding (2026-12-31)

- [x] Root cause: the LLM prompt prohibited making or suggesting any diagnosis, which also caused it to avoid reporting diagnoses explicitly present in retrieved evidence. The deterministic answer path only handled selected vital measurements, so diagnosis/HbA1c questions fell through to the LLM.
- [x] Added extractive answers for explicitly labelled diagnoses and HbA1c values in retrieved patient chunks. Fictional/sample/synthetic/test labels now trigger clear attribution and a fictional-data disclaimer; they do not suppress document-content answers.
- [x] Clarified the LLM instruction: do not infer/create diagnoses, but do report diagnoses explicitly stated in evidence with record attribution.
- [x] Added HbA1c measurement extraction and query matching to the existing patient-scoped GraphRAG graph.
- [x] Added regression tests for `What disease does Aarav have?`, `What is Aarav's HbA1c?`, absent diagnosis/HbA1c, citations, fictional disclaimers, and graph source traceability.
- [x] Ran `test_qa_grounding.py`, `test_graph_retrieval.py`, and `test_retrieval_mock.py` — all passed.
- [x] Retrieval thresholds, authentication, patient scoping, and unrelated mobile code were not changed.



## General PDF question answering improvements (2026-12-31)

- [x] Traced the sample report through saved page text/chunks, semantic/keyword/hybrid retrieval, graph retrieval, evidence assembly, generated responses, source filtering, and the mobile GraphRAG API response shape.
- [x] Confirmed a paraphrase such as "What has been bothering Aarav?" could rank below the existing score used to trigger answer evidence, even though a query rewrite ("Aarav's symptoms and complaints") retrieves the symptom page. Existing acceptance thresholds remain unchanged; a low-confidence search now gets one concise local-model rewrite, and results from both wordings are merged by chunk.
- [x] Confirmed the GraphRAG route could miss ordinary report sections because its graph only contains a subset of explicit medical entities. `/qa/graph-ask` now merges patient-scoped graph evidence with existing patient-scoped hybrid results, preserving document, page, and chunk IDs.
- [x] Improved generation instructions for all document sections, paraphrased questions, cross-page questions, table labels/values, fictional/sample records, and same-sentence citations. No field-by-field question-handler collection was added.
- [x] Response validation now returns only cited sources, rejects unsupported numeric values, and discloses fictional/sample status for cited evidence. Contradictory generated numerical comparisons are removed while retaining a documented value and citation.
- [x] Added/updated regression coverage for report sections, paraphrase retrieval, cross-page retrieval, absent information, patient isolation, cited-source filtering, numeric grounding, fictional disclaimers, GraphRAG merge, and query rewrite union.
- [x] Backend suite: `python -m pytest -q` - **14 passed**.
- [x] Live sample retrieval: `python test_sample_report_regression.py` - **passed** for the 3-page database fixture, requested section queries, paraphrase, cross-page query, missing vitamin D, source scoping, and patient isolation.
- [x] Mobile TypeScript: `npx tsc --noEmit` - **passed**.
- [ ] Live LLM answer generation across all sample-report sections was not completed: the 12-question local-model loop produced no flushed output before it was stopped. Treat automated answer-grounding tests and the database-backed retrieval suite as the verified results. The sample PDF is available as an uploaded database fixture here, not as a local project file.
- [ ] Extraction limitation remains: PyMuPDF output for this sample replaces some special symbols (for example degree/micro symbols and superscripts) with replacement characters. Plain text measurements remain present, but OCR/table extraction quality may vary for other scanned PDFs.

Patient authorization, patient filtering, existing registration/login/upload/extraction flows, evidence score thresholds, and dependencies were not changed.


## Patient Dashboard implementation (2026-12-31)

- [x] Replaced the name-only dashboard with a patient profile card sourced from the existing authenticated login response and stored in SecureStore by both patient login entry points.
- [x] Uses the existing patient-scoped `GET /documents` API for total document count, processing-status counts, page/chunk summary, and recent document cards. Pagination is followed when there are more than 100 records.
- [x] Added quick navigation to Upload Documents, Medical History, Recent Reports (`/recent-report`, the existing screen route), and AI Assistant.
- [x] Added initial loading, empty-record, API error/retry, pull-to-refresh, and refresh-on-focus states. Uses requested `#6658d8` and `#f5f6fb` colors. No medical values, appointment counts, or medication counts are fabricated.
- [x] Logout clears the cached patient profile along with existing token/name/role keys. No backend/API or dependency changes were made.
- [x] `npx tsc --noEmit` ? passed.
- [x] Metro compiled the Android bundle successfully (1801 modules).
- [ ] Visual dashboard verification on Android Emulator remains pending. The emulator's Expo Go session left the app after reload; the attempted deep link opened Chrome instead of loading the project. A temporary emulator test patient was removed after the attempt.
- [ ] Older active sessions that predate profile caching can show the cached name only; signing in again populates the full profile from the existing login response.


## Medical History duplicate PDF entries (2026-12-31)

- [x] Root cause confirmed in `mobile/src/app/medical-history.tsx`: `/documents` was followed by one page request per document, pages were flattened into `records`, and the UI rendered a PDF card for every page. Repeated extracted lines on multiple pages were consequently displayed multiple times. This screen does not request chunks; backend pages already have a unique `(document_id, page_number)` constraint.
- [x] Grouped loaded records by `document_id` and render one card per unique uploaded PDF.
- [x] Consolidated exact duplicate lines within each document using whitespace/case-normalized matching. Different text and values remain. When a line repeats on more than one page, it is shown once with all source page numbers retained.
- [x] Preserved filename, document ID, page references, extracted content, existing navigation, loading and empty states, focus refresh, patient-scoped API calls, and all Recent Reports/AI Assistant code.
- [x] Read-only fixture verification: existing three-page report (document 9) produced one document group; its repeated exact header was represented once with page references 1, 2, and 3; page 2 lab text and page 3 history text retained their page references. A second distinct document ID remains a separate group by the document-ID key. No database records were added, changed, or deleted.
- [x] `npx tsc --noEmit` ? passed.
- [ ] A second PDF was not uploaded for this verification, and the existing distinct-ID fixture belongs to another patient. Patient isolation was left in place; same-patient two-upload UI verification remains pending.
- [ ] Android Emulator visual verification remains pending because the current Expo Go session did not load the project after reload. Recent Reports and AI Assistant source/API integration were not modified; their runtime behavior was not re-tested in this session.
