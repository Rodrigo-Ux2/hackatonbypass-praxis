import type { ReactNode } from "react";

const stroke = { fill: "none", stroke: "currentColor", strokeWidth: 1.5, strokeLinecap: "round", strokeLinejoin: "round" } as const;

const drop = <path d="M3 5.5 8 11l3-3 6 6.5M13 14.5h4v-4" {...stroke} />;
const money = <><circle cx="10" cy="10" r="7" {...stroke} /><path d="M12.3 7.6c-.4-.7-1.2-1.1-2.3-1.1-1.3 0-2.2.7-2.2 1.7 0 2.3 4.6 1.2 4.6 3.6 0 1-1 1.7-2.4 1.7-1.1 0-2-.5-2.4-1.2M10 5v1.5M10 13.5V15" {...stroke} /></>;
const box = <><path d="m10 3 6 3v8l-6 3-6-3V6z" {...stroke} /><path d="m4 6 6 3 6-3M10 9v8" {...stroke} /></>;
const label = <><path d="M10.6 3.4H16a.6.6 0 0 1 .6.6v5.4L9.4 16.6a1 1 0 0 1-1.4 0l-4.6-4.6a1 1 0 0 1 0-1.4z" {...stroke} /><circle cx="13" cy="7" r="1" {...stroke} /></>;
const people = <><circle cx="7.5" cy="7" r="2.5" {...stroke} /><path d="M3 16c.6-2.6 2.3-4 4.5-4s3.9 1.4 4.5 4" {...stroke} /><path d="M13 4.6a2.5 2.5 0 0 1 0 4.8M14.5 12.3c1.3.5 2.2 1.8 2.5 3.7" {...stroke} /></>;
const clock = <><circle cx="10" cy="10" r="7" {...stroke} /><path d="M10 6v4l2.5 2" {...stroke} /></>;
const pulse = <path d="M2.5 10h3l2-5 3 10 2-5h5" {...stroke} />;
const notice = <><path d="M10 3.5 17 16H3z" {...stroke} /><path d="M10 8.5v3.5M10 14.2v.1" {...stroke} /></>;

const BY_TYPE: Record<string, ReactNode> = {
  erosion_margin: drop,
  sale_below_cost: drop,
  cost_rise_without_adjustment: drop,
  growing_arrears: money,
  overdue_receivables: money,
  over_credit_limit: money,
  receivables_concentration: money,
  stockout_stock: box,
  discount_outside_policy: label,
  price_outside_list: label,
  churning_customer: people,
  delayed_po: clock,
  statistical_anomaly: pulse,
};

/** Line icon per alert type; decorative, the type is always written next to it. */
export function TypeIcon({ type, className = "" }: { type: string; className?: string }) {
  return (
    <svg aria-hidden width="20" height="20" viewBox="0 0 20 20" className={`shrink-0 ${className}`}>
      {BY_TYPE[type] ?? notice}
    </svg>
  );
}
