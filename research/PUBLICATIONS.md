# Academic Publications & Research Registry

This registry tracks patents, accepted papers, and submitted journal manuscripts originating from or affiliated with the **Autonomous Intelligent Systems Research Lab**, Department of Computer Science & Engineering / Artificial Intelligence & Machine Learning, **AMC Engineering College, Bengaluru**, under the guidance of **Dr. Ramani G**.

---

## 📑 Registry Overview

| Index | Title | Authors | Venue / Outlet | Status | Identifier / Ref |
| :---: | :--- | :--- | :--- | :---: | :--- |
| **01** | **Phoenix: Deterministic Self-Healing and Fault Tolerance for Autonomous Desktop Automation** | Kaushal K, Akshitha V G, CG Kruthin Shanmuk Yadav, Dhanyashree G V, Dr. Ramani G | **International Research Journal of Multidisciplinary Technovation (IRJMT)** | **Manuscript Ready** | *About to be submitted to IRJMT* |
| **02** | **Phoenix: Deterministic Self-Healing and Fault Tolerance for Autonomous Desktop Automation** | Kaushal K, Akshitha V G, CG Kruthin Shanmuk Yadav, Dhanyashree G V, Dr. Ramani G | **NQComp 2027** (Manipal Institute of Technology) | **Accepted** | Conf. Paper (NQComp-2027) |
| **03** | **A System and Method for Deterministic Self-Healing and Fault-Tolerant Task Orchestration in Autonomous Multi-Agent Desktop Automation** | Kaushal K, Akshitha V G, CG Kruthin Shanmuk Yadav, Dhanyashree G V, Dr. Ramani G | **Indian Patent Office** | **Published** | Patent App: `202641126132 A` (Journal 44/2026) |
| **04** | **VisionX: A Decoupled, Intent-Routed Architecture for Conversational Analysis of Live Multi-Camera Video** | Benny Daniel Paul, Chinmayi S, Ankitha H R, Abhinav Tiwari, Dr. Ramani G | **International Research Journal of Multidisciplinary Technovation (IRJMT)** | **Manuscript Ready** | *About to be submitted to IRJMT* |

---

## 1. VisionX Research Manuscript

### Citation Details
- **Title**: *VisionX: A Decoupled, Intent-Routed Architecture for Conversational Analysis of Live Multi-Camera Video*
- **Authors**:
  1. Benny Daniel Paul (AMC Engineering College, Bengaluru)
  2. Chinmayi S (AMC Engineering College, Bengaluru)
  3. Ankitha H R (AMC Engineering College, Bengaluru)
  4. Abhinav Tiwari (AMC Engineering College, Bengaluru)
  5. Dr. Ramani G — Faculty Guide & Supervisor (AMC Engineering College, Bengaluru)
- **Target Journal**: **International Research Journal of Multidisciplinary Technovation (IRJMT)**
- **Publication Status**: **Manuscript ready; about to be submitted to IRJMT**

### Research Abstract & Architecture Summary
**VisionX** introduces a decoupled, intent-routed software and AI architecture engineered for real-time conversational analysis across multi-camera video streams. Rather than streaming dense, high-bandwidth raw video feeds directly into monolithic vision-language models (VLMs)—which incurs prohibitive inference costs and frame processing bottlenecks—VisionX decouples ingestion, spatial-temporal feature extraction, intent parsing, and natural language query generation:
1. **Decoupled Perception Pipeline**: Multi-camera RTSP/video feeds are ingested and buffered independently across modular edge nodes.
2. **Intent-Routed Querying**: User queries are analyzed by an intent-routing engine that isolates which camera feeds, bounding boxes, or temporal windows require multi-modal VLM evaluation.
3. **Conversational Synthesis**: Synthesizes cross-camera spatio-temporal events into natural language responses with grounded frame citations.

### Synergies with Phoenix
- **Architectural Parallels**: Both Phoenix and VisionX decouple high-level reasoning/intent routing from heavy downstream execution (tool execution in Phoenix; multi-camera vision evaluation in VisionX).
- **Multimodal Perception Layer**: Phoenix's `VisionClient` (Gemini Flash / Ollama `qwen2.5-vl` / Tesseract OCR) shares architectural principles with VisionX's decoupled spatial perception.

---

## 2. Phoenix Research & Patent Portfolio

### Conference Publication
- **Title**: *Phoenix: Deterministic Self-Healing and Fault Tolerance for Autonomous Desktop Automation*
- **Venue**: Accepted at **NQComp 2027**, Manipal Institute of Technology, Manipal.
- **Key Contributions**:
  - Sub-15 ms deterministic DAG task decomposition and topological sort using Kahn's algorithm.
  - Zero-token deterministic root-cause decision tree (11.99 ms diagnosis latency vs ~38,000 ms for LLM reflection).
  - 100% recovery across 2,250 recoverable fault injections (timeouts, missing resources, tool failures).
  - High concurrency throughput: 3,891 tasks/second across 10 concurrent workflows.

### Patent Publication
- **Title**: *A System and Method for Deterministic Self-Healing and Fault-Tolerant Task Orchestration in Autonomous Multi-Agent Desktop Automation*
- **Application Number**: `202641126132 A`
- **Official Journal**: The Patent Office Journal No. 44/2026, Published 30/10/2026.
- **Status**: Published, Official Gazette.
