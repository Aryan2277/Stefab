import { useEffect, useState } from 'react';
import { motion } from 'framer-motion';

export function AnimatedNumber({ value, prefix = '', suffix = '', decimals = 0, duration = 1200 }) {
  const [display, setDisplay] = useState(0);

  useEffect(() => {
    const start = 0;
    const end = value;
    const startTime = Date.now();

    const timer = setInterval(() => {
      const elapsed = Date.now() - startTime;
      const progress = Math.min(elapsed / duration, 1);
      // Ease out
      const eased = 1 - Math.pow(1 - progress, 3);
      setDisplay(Math.round(start + (end - start) * eased));
      if (progress >= 1) {
        clearInterval(timer);
        setDisplay(end);
      }
    }, 16);

    return () => clearInterval(timer);
  }, [value, duration]);

  const formatted = decimals > 0
    ? display.toLocaleString('en-IN', { minimumFractionDigits: decimals, maximumFractionDigits: decimals })
    : display.toLocaleString('en-IN');

  return <span className="count-up">{prefix}{formatted}{suffix}</span>;
}

export function Sparkline({ data, color = '#14B8A6', height = 32 }) {
  if (!data || data.length < 2) return null;
  const min = Math.min(...data);
  const max = Math.max(...data);
  const range = max - min || 1;
  const w = 80;
  const h = height;
  const pts = data.map((v, i) => {
    const x = (i / (data.length - 1)) * w;
    const y = h - ((v - min) / range) * (h - 4) - 2;
    return `${x},${y}`;
  }).join(' ');

  return (
    <svg width={w} height={h} className="overflow-visible">
      <defs>
        <linearGradient id={`grad-${color.replace('#','')}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={color} stopOpacity="0.3" />
          <stop offset="100%" stopColor={color} stopOpacity="0" />
        </linearGradient>
      </defs>
      <polyline
        points={pts}
        fill="none"
        stroke={color}
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <polygon
        points={`0,${h} ${pts} ${w},${h}`}
        fill={`url(#grad-${color.replace('#','')})`}
      />
    </svg>
  );
}

export function StatusBadge({ status }) {
  const map = {
    'Healthy': 'badge-green',
    'Low': 'badge-yellow',
    'Critical': 'badge-red',
    'On Track': 'badge-green',
    'At Risk': 'badge-yellow',
    'Selected': 'badge-blue',
    'Runner-up': 'badge-green',
    'Available': '',
    'High': 'badge-red',
    'Medium': 'badge-yellow',
    'Low Priority': 'badge-green',
    'Increase Production': 'badge-green',
    'Maintain': 'badge-yellow',
    'Reduce Production': 'badge-red',
  };
  const dotColor = {
    'Healthy': 'bg-emerald-500',
    'Low': 'bg-amber-500',
    'Critical': 'bg-red-500',
    'On Track': 'bg-emerald-500',
    'At Risk': 'bg-amber-500',
  };
  const cls = map[status] || 'badge-blue';
  const dot = dotColor[status];
  return (
    <span className={cls}>
      {dot && <span className={`w-1.5 h-1.5 rounded-full ${dot}`} />}
      {status}
    </span>
  );
}

export function ProgressBar({ value, max, color = '#14B8A6', className = '' }) {
  const pct = Math.min(100, Math.round((value / max) * 100));
  return (
    <div className={`w-full bg-gray-100 rounded-full h-1.5 ${className}`}>
      <motion.div
        initial={{ width: 0 }}
        animate={{ width: `${pct}%` }}
        transition={{ duration: 0.8, ease: 'easeOut' }}
        className="h-1.5 rounded-full"
        style={{ backgroundColor: color }}
      />
    </div>
  );
}

export function CardSkeleton({ className = '' }) {
  return (
    <div className={`card p-5 ${className}`}>
      <div className="shimmer h-4 w-32 rounded mb-3" />
      <div className="shimmer h-8 w-24 rounded mb-2" />
      <div className="shimmer h-3 w-20 rounded" />
    </div>
  );
}

export function SectionHeader({ title, subtitle, action }) {
  return (
    <div className="flex items-start justify-between mb-5">
      <div>
        <h2 className="section-title">{title}</h2>
        {subtitle && <p className="text-xs text-gray-500 mt-0.5">{subtitle}</p>}
      </div>
      {action}
    </div>
  );
}

export function CustomTooltip({ active, payload, label, formatter }) {
  if (!active || !payload?.length) return null;
  const validPayload = payload.filter(entry => entry.value !== null && entry.value !== undefined && !isNaN(entry.value));
  if (!validPayload.length) return null;
  return (
    <div className="bg-white border border-gray-100 rounded-xl p-3 shadow-xl text-sm min-w-[160px]">
      <p className="font-semibold text-gray-900 mb-2">{label}</p>
      {validPayload.map((entry, i) => (
        <div key={i} className="flex items-center justify-between gap-4">
          <div className="flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full flex-shrink-0" style={{ backgroundColor: entry.color }} />
            <span className="text-gray-600 text-xs">{entry.name}</span>
          </div>
          <span className="font-semibold text-gray-900 text-xs">
            {formatter ? formatter(entry.value, entry.name) : entry.value}
          </span>
        </div>
      ))}
    </div>
  );
}

export function PageHeader({ title, subtitle, icon: Icon, actions }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: -10 }}
      animate={{ opacity: 1, y: 0 }}
      className="flex items-start justify-between mb-6"
    >
      <div className="flex items-center gap-3">
        {Icon && (
          <div className="w-10 h-10 gradient-navy rounded-xl flex items-center justify-center flex-shrink-0">
            <Icon size={20} className="text-white" />
          </div>
        )}
        <div>
          <h1 className="page-title">{title}</h1>
          {subtitle && <p className="page-subtitle">{subtitle}</p>}
        </div>
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </motion.div>
  );
}

export function ConfidenceBadge({ value }) {
  const color = value >= 90 ? 'emerald' : value >= 80 ? 'blue' : value >= 70 ? 'amber' : 'red';
  return (
    <span className={`inline-flex items-center gap-1 text-xs font-semibold px-2 py-0.5 rounded-full bg-${color}-50 text-${color}-700 border border-${color}-200`}>
      <span className={`w-1.5 h-1.5 rounded-full bg-${color}-500`} />
      {value}% conf.
    </span>
  );
}
