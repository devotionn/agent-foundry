# Career KB - AI Engineer Job Search Guide

## 1. Interview Preparation Strategy

AI engineer interviews typically test three dimensions:

Technical depth:
  - RAG system design (knowledge base construction, retrieval strategy, quality evaluation)
  - LangGraph/LangChain multi-step workflows (state management, conditional edges, error handling)
  - Embedding model selection (dimensions, language support, inference latency, offline availability)
  - Production deployment (Docker packaging, API service, logging and monitoring)

System design:
  - Given a business scenario, design an Agentic RAG pipeline
  - Discuss fallback strategy, quality gates, and observability
  - Estimate latency, cost, and vector storage scale

Project showcase:
  - Have a runnable end-to-end AI project ready to demonstrate
  - Explain each technical decision and its tradeoffs
  - Prepare failure cases and improvements (demonstrates engineering judgment)

## 2. Resume Writing

Quantify results:
  Weak:   "Developed a RAG system"
  Strong: "Built internal knowledge base with 2000 documents, 87% retrieval accuracy,
           reduced manual search time by 40%"

Technology stack:
  - Tier by proficiency: expert (production experience) / familiar (complete demo) /
    aware (read docs and did exercises)
  - Note framework versions and specific use cases

Project description (STAR framework):
  - Situation: business context and pain point
  - Task: your responsibility and specific goal
  - Action: technical solution and why you chose it over alternatives
  - Result: quantified outcomes and deployment scale

## 3. Portfolio Building

Minimum viable portfolio (3 projects):

1. RAG Knowledge Base Q&A:
   Demonstrates complete RAG six-step pipeline with offline evaluation report.
   Shows: chunking strategy, embedding choice, retrieval quality gate.

2. Agentic Workflow:
   Demonstrates LangGraph routing + retry + fallback with comprehensive test cases.
   Shows: state management, conditional edges, quality-gate design.

3. Tool-calling Agent:
   Demonstrates function calling with structured output and error handling.
   Shows: tool schema design, sequential tool chaining, output validation.

Each project must have:
  - README.md: reader understands purpose and how to run within 30 seconds
  - requirements.txt: reproducible dependency list with pinned versions
  - Test files: proves code runs and includes quantified metrics
  - Demo script or screenshots: for live interview or portfolio review

Bonus points:
  - Offline evaluation baseline (quality verifiable without any API key)
  - Docker Compose one-command startup
  - Progress blog or experiment log (shows learning process and intellectual honesty)

## 4. Career Growth Path

Junior Engineer:
  Can run RAG six-step pipeline end to end. Writes clear unit tests. Understands
  the difference between FAISS and ChromaDB.

Mid-level Engineer:
  Designs Agentic flows with retry and fallback. Uses evaluation-driven development.
  Participates in code review and mentors junior engineers.

Senior Engineer:
  Sets technical direction for AI toolchain. Builds observable, production-grade
  systems. Leads small teams and defines quality standards.

Common transition points:
  - 1-2 years: traditional backend or data engineering -> AI toolchain
  - 3-5 years: AI toolchain -> Agent platform or infrastructure
  - 5+ years: technical lead or independent consultant

Salary negotiation:
  - Research market rates for the same role and location
  - Let the employer make the first offer, then counter with market data
  - Consider equity, flexibility, and technical growth opportunities, not just cash

## 5. Job Search Channels

Getting referrals (3-5x higher success rate):
  - Open source contributions: submit PRs to LangChain, LangGraph, or related tools
  - Technical community: share project retrospectives on blogs and social media
  - Meetups: attend AI engineer meetups to build relationships with in-field engineers
  - LinkedIn: proactively send connection requests with portfolio links to engineers at
    target companies

Application priority order:
  1. Referral at top target companies
  2. Active outreach on job platforms
  3. Company career pages (less competition, more specific JD)

Interview follow-up:
  - Send a thank-you note within 24 hours with one key insight from the interview
  - If rejected, ask for specific feedback to improve
  - Keep a record of every company's process and timeline
