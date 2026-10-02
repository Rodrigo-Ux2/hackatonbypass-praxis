# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Decided by the team in `docs/plan-implementacion.md` section 4: Next.js + React + Tailwind + shadcn/ui + Recharts on the frontend; Python + FastAPI + Pydantic + LangGraph on the backend; PostgreSQL + pgvector via Docker Compose.

## Users

- **General manager** of Distribuidora Andina S.A.S. (fictional distributor from the hackathon kit): opens the decision inbox to see money at risk today and the key decisions, ordered by pesos at risk.
- **Process leads** (collections/cartera, purchasing/compras, commercial/comercial): open the alerts of their area, read the cause and evidence, ask follow-up questions, and approve, edit or reject the proposed action.
- **Hackathon jury**: evaluates the product by advancing the simulated clock day by day and checking that alerts appear, are explained with evidence, and never contain invented numbers.

## Product Purpose

Centinela is a system of AI agents that watches the business data, detects problems before they cost money, explains why they happen with evidence, and proposes an action that a human approves before it runs in draft mode. Success: the user does not look for the problem; the problem reaches them explained and with a proposal ready to approve, in minutes.

## Positioning

A decision inbox, not a dashboard. Every number shown comes from a recorded SQL/Python query the user can open ("how I got here"); the language model explains and writes but never produces figures, and no action happens without human approval.

## Operating Context

- Simulated clock: the jury advances the operation day by day (data covers 2025-10-01 to 2026-09-30).
- User journey: open inbox → open alert → ask in chat → decide (approve / edit / reject with reason) → logged in the audit trail.
- Demo of 5 minutes and business pitch of 3 minutes.

## Capabilities and Constraints

- MVP screens: Inbox (Bandeja), Alert detail, anchored Chat, Audit log (Bitácora), Settings (Configuración).
- Contracts for alert, decision package and API are defined in `docs/plan-implementacion.md` section 6.
- Autonomy is fixed at "Propone" in the hackathon; execution only in sandbox.
- Business language: Colombian pesos, clear dates, zero technical jargon; UI in Spanish (Colombia).

## Brand Commitments

Product name: Centinela. No logo, colors or other brand assets exist yet.

## Evidence on Hand

- Synthetic dataset and policies from the hackathon kit (`Kit_Equipos-*/`, not versioned).
- Verified dataset findings in `docs/plan-implementacion.md` section 5. No real customers, testimonials or metrics exist; none may be fabricated.

## Product Principles

1. Precision over volume: one fewer alert beats one false alert; "not enough evidence" beats an unsupported figure.
2. Every figure is traceable to the query that produced it.
3. The human decides; the system proposes.
4. Explanation in three levels: one sentence, evidence, how I got here.

## Accessibility & Inclusion

Required by the brief: severity never conveyed by color alone, full keyboard operation, works on mobile. WCAG AA contrast minimum.
