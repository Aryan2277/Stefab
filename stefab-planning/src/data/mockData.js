// ============================================================
// STEFAB SMART DEMAND & PRODUCTION PLANNING SYSTEM
// MOCK DATA - Realistic Manufacturing Data for Proof of Concept
// ============================================================

// === MACHINE MODELS ===
export const MACHINES = [
  {
    id: 'AXS15',
    name: 'AXS15 Washer Extractor',
    category: 'Washer Extractors',
    capacity: '15 kg',
    unitPrice: 285000,
    productionCost: 198000,
    leadTimeDays: 21,
    color: '#0F4C81',
  },
  {
    id: 'AXE20',
    name: 'AXE20 Washer Extractor',
    category: 'Washer Extractors',
    capacity: '20 kg',
    unitPrice: 345000,
    productionCost: 241500,
    leadTimeDays: 25,
    color: '#1a6bb5',
  },
  {
    id: 'D50',
    name: 'Industrial Dryer D50',
    category: 'Dryers',
    capacity: '50 kg',
    unitPrice: 195000,
    productionCost: 136500,
    leadTimeDays: 18,
    color: '#14B8A6',
  },
  {
    id: 'D80',
    name: 'Industrial Dryer D80',
    category: 'Dryers',
    capacity: '80 kg',
    unitPrice: 265000,
    productionCost: 185500,
    leadTimeDays: 22,
    color: '#0d9488',
  },
  {
    id: 'FI120',
    name: 'Flatwork Ironer FI120',
    category: 'Ironers',
    capacity: '120 cm',
    unitPrice: 425000,
    productionCost: 297500,
    leadTimeDays: 30,
    color: '#7c3aed',
  },
  {
    id: 'FI180',
    name: 'Flatwork Ironer FI180',
    category: 'Ironers',
    capacity: '180 cm',
    unitPrice: 585000,
    productionCost: 409500,
    leadTimeDays: 35,
    color: '#5b21b6',
  },
  {
    id: 'TW300',
    name: 'Tunnel Washer TW300',
    category: 'Tunnel Washers',
    capacity: '300 kg/hr',
    unitPrice: 1850000,
    productionCost: 1295000,
    leadTimeDays: 60,
    color: '#ea580c',
  },
  {
    id: 'DC50',
    name: 'Dry Cleaning Machine DC50',
    category: 'Dry Cleaning',
    capacity: '12 kg',
    unitPrice: 475000,
    productionCost: 332500,
    leadTimeDays: 28,
    color: '#b45309',
  },
  {
    id: 'HX25',
    name: 'Hydro Extractor HX25',
    category: 'Hydro Extractors',
    capacity: '25 kg',
    unitPrice: 165000,
    productionCost: 115500,
    leadTimeDays: 15,
    color: '#059669',
  },
  {
    id: 'FP10',
    name: 'Finishing Press FP10',
    category: 'Finishing',
    capacity: '10 kg/hr',
    unitPrice: 125000,
    productionCost: 87500,
    leadTimeDays: 12,
    color: '#dc2626',
  },
];

// === MONTHS ===
const MONTHS_24 = [
  'Aug-24', 'Sep-24', 'Oct-24', 'Nov-24', 'Dec-24',
  'Jan-25', 'Feb-25', 'Mar-25', 'Apr-25', 'May-25',
  'Jun-25', 'Jul-25', 'Aug-25', 'Sep-25', 'Oct-25',
  'Nov-25', 'Dec-25', 'Jan-26', 'Feb-26', 'Mar-26',
  'Apr-26', 'May-26', 'Jun-26', 'Jul-26',
];

const FORECAST_MONTHS = ['Aug-26', 'Sep-26', 'Oct-26', 'Nov-26', 'Dec-26'];

// Base seasonality factors (month index 0=Aug)
const SEASONAL_FACTORS = [0.92, 0.95, 1.08, 1.15, 1.12, 0.88, 0.82, 0.90, 1.05, 1.18, 1.20, 1.10,
  0.93, 0.96, 1.09, 1.16, 1.13, 0.89, 0.83, 0.91, 1.06, 1.19, 1.21, 1.11];
const FORECAST_SEASONAL = [0.94, 0.97, 1.10, 1.17, 1.14];

// Base monthly demand per machine (units)
const BASE_DEMAND = {
  AXS15: 18, AXE20: 14, D50: 22, D80: 16, FI120: 8,
  FI180: 5, TW300: 3, DC50: 7, HX25: 12, FP10: 10,
};

const GROWTH_RATE = {
  AXS15: 0.018, AXE20: 0.022, D50: 0.015, D80: 0.017, FI120: 0.020,
  FI180: 0.019, TW300: 0.025, DC50: 0.016, HX25: 0.012, FP10: 0.010,
};

function generateSales(machineId, monthIndex, isForecast = false) {
  const base = BASE_DEMAND[machineId];
  const growth = Math.pow(1 + GROWTH_RATE[machineId], monthIndex);
  const seasonal = isForecast
    ? FORECAST_SEASONAL[monthIndex]
    : SEASONAL_FACTORS[monthIndex];
  const noise = isForecast ? 0 : (Math.random() * 0.16 - 0.08);
  return Math.max(1, Math.round(base * growth * seasonal * (1 + noise)));
}

// === HISTORICAL SALES DATA (24 months) ===
export const historicalSales = MONTHS_24.map((month, idx) => {
  const entry = { month };
  MACHINES.forEach(m => {
    entry[m.id] = generateSales(m.id, idx);
  });
  entry.total = MACHINES.reduce((sum, m) => sum + entry[m.id], 0);
  return entry;
});

// === FORECAST DATA (next 5 months) ===
export const forecastData = FORECAST_MONTHS.map((month, idx) => {
  const entry = { month };
  MACHINES.forEach(m => {
    const base = generateSales(m.id, 24 + idx, true);
    entry[m.id] = base;
    entry[`${m.id}_low`] = Math.round(base * 0.88);
    entry[`${m.id}_high`] = Math.round(base * 1.12);
  });
  entry.total = MACHINES.reduce((sum, m) => sum + entry[m.id], 0);
  entry.totalLow = MACHINES.reduce((sum, m) => sum + entry[`${m.id}_low`], 0);
  entry.totalHigh = MACHINES.reduce((sum, m) => sum + entry[`${m.id}_high`], 0);
  return entry;
});

// === COMBINED CHART DATA (last 12 historical + 5 forecast) ===
export const combinedChartData = [
  ...historicalSales.slice(-12).map(d => ({ ...d, type: 'historical' })),
  ...forecastData.map(d => ({ ...d, type: 'forecast' })),
];

// === REGION SPLIT ===
export const REGIONS = ['North India', 'South India', 'East India', 'West India', 'Export'];
const REGION_WEIGHTS = [0.28, 0.32, 0.15, 0.18, 0.07];

export const regionalData = REGIONS.map((region, ri) => ({
  region,
  shortName: ['North', 'South', 'East', 'West', 'Export'][ri],
  weight: REGION_WEIGHTS[ri],
  totalOrders: Math.round(historicalSales.reduce((s, m) => s + m.total, 0) * REGION_WEIGHTS[ri]),
  revenue: Math.round(historicalSales.reduce((s, m) => s + m.total, 0) * REGION_WEIGHTS[ri] * 285000),
  growth: [12, 18, 8, 14, 22][ri],
  topSegment: ['Hotels', 'Hospitals', 'Commercial Laundries', 'Industrial', 'Textile'][ri],
  forecastDemand: Math.round(forecastData.reduce((s, m) => s + m.total, 0) * REGION_WEIGHTS[ri]),
}));

export const regionBarData = MACHINES.map(m => {
  const entry = { name: m.id };
  REGIONS.forEach((r, ri) => {
    entry[r.replace(' India', '').replace(' ', '')] = Math.round(
      historicalSales.slice(-3).reduce((s, d) => s + d[m.id], 0) * REGION_WEIGHTS[ri]
    );
  });
  return entry;
});

// === CUSTOMER SEGMENT DATA ===
export const SEGMENTS = ['Hotels', 'Hospitals', 'Commercial Laundries', 'Industrial', 'Textile', 'Government'];
const SEGMENT_WEIGHTS = [0.22, 0.28, 0.20, 0.15, 0.10, 0.05];

export const segmentData = SEGMENTS.map((seg, si) => ({
  name: seg,
  value: Math.round(historicalSales.reduce((s, m) => s + m.total, 0) * SEGMENT_WEIGHTS[si]),
  growth: [14, 22, 10, 8, 12, 6][si],
  color: ['#0F4C81', '#14B8A6', '#7c3aed', '#ea580c', '#059669', '#dc2626'][si],
  revenue: Math.round(historicalSales.reduce((s, m) => s + m.total, 0) * SEGMENT_WEIGHTS[si] * 295000),
}));

export const segmentMonthlyData = MONTHS_24.slice(-12).map((month, idx) => {
  const entry = { month };
  SEGMENTS.forEach((seg, si) => {
    const h = historicalSales[idx + 12];
    entry[seg] = Math.round(h.total * SEGMENT_WEIGHTS[si]);
  });
  return entry;
});

// === CATEGORY DISTRIBUTION ===
export const categoryData = [
  { name: 'Washer Extractors', value: 0, color: '#0F4C81' },
  { name: 'Dryers', value: 0, color: '#14B8A6' },
  { name: 'Ironers', value: 0, color: '#7c3aed' },
  { name: 'Tunnel Washers', value: 0, color: '#ea580c' },
  { name: 'Dry Cleaning', value: 0, color: '#b45309' },
  { name: 'Hydro Extractors', value: 0, color: '#059669' },
  { name: 'Finishing', value: 0, color: '#dc2626' },
];

historicalSales.forEach(month => {
  categoryData[0].value += month.AXS15 + month.AXE20;
  categoryData[1].value += month.D50 + month.D80;
  categoryData[2].value += month.FI120 + month.FI180;
  categoryData[3].value += month.TW300;
  categoryData[4].value += month.DC50;
  categoryData[5].value += month.HX25;
  categoryData[6].value += month.FP10;
});

// === INVENTORY DATA ===
export const inventoryStatus = [
  { machineId: 'AXS15', currentStock: 12, safetyStock: 8, inProduction: 15, forecastQ: 58, leadTime: 21, status: 'Healthy' },
  { machineId: 'AXE20', currentStock: 6, safetyStock: 7, inProduction: 10, forecastQ: 44, leadTime: 25, status: 'Low' },
  { machineId: 'D50', currentStock: 18, safetyStock: 10, inProduction: 20, forecastQ: 68, leadTime: 18, status: 'Healthy' },
  { machineId: 'D80', currentStock: 5, safetyStock: 8, inProduction: 8, forecastQ: 50, leadTime: 22, status: 'Critical' },
  { machineId: 'FI120', currentStock: 9, safetyStock: 5, inProduction: 6, forecastQ: 25, leadTime: 30, status: 'Healthy' },
  { machineId: 'FI180', currentStock: 3, safetyStock: 4, inProduction: 4, forecastQ: 16, leadTime: 35, status: 'Low' },
  { machineId: 'TW300', currentStock: 2, safetyStock: 2, inProduction: 2, forecastQ: 9, leadTime: 60, status: 'Healthy' },
  { machineId: 'DC50', currentStock: 4, safetyStock: 5, inProduction: 5, forecastQ: 22, leadTime: 28, status: 'Low' },
  { machineId: 'HX25', currentStock: 15, safetyStock: 8, inProduction: 12, forecastQ: 38, leadTime: 15, status: 'Healthy' },
  { machineId: 'FP10', currentStock: 8, safetyStock: 6, inProduction: 10, forecastQ: 32, leadTime: 12, status: 'Healthy' },
];

// === COMPONENT INVENTORY (from AXS15 spare parts list) ===
export const componentInventory = [
  {
    id: 'STEEL',
    name: 'Steel Sheets & Structural',
    icon: 'layers',
    unit: 'tons',
    currentStock: 48.5,
    forecastReq: 72.0,
    safetyStock: 15.0,
    suggestedPurchase: 38.5,
    leadTimeDays: 7,
    supplier: 'SAIL / Tata Steel',
    unitCost: 85000,
    color: '#0F4C81',
  },
  {
    id: 'MOTORS',
    name: 'Electric Motors',
    icon: 'zap',
    unit: 'units',
    currentStock: 85,
    forecastReq: 142,
    safetyStock: 30,
    suggestedPurchase: 87,
    leadTimeDays: 14,
    supplier: 'Siemens India',
    unitCost: 38600,
    color: '#14B8A6',
  },
  {
    id: 'BEARINGS',
    name: 'Bearings (All Types)',
    icon: 'circle',
    unit: 'units',
    currentStock: 620,
    forecastReq: 850,
    safetyStock: 200,
    suggestedPurchase: 430,
    leadTimeDays: 5,
    supplier: 'SKF India / NRB',
    unitCost: 4600,
    color: '#7c3aed',
  },
  {
    id: 'ELECTRICAL',
    name: 'Electrical Panels & MCBs',
    icon: 'cpu',
    unit: 'units',
    currentStock: 42,
    forecastReq: 78,
    safetyStock: 20,
    suggestedPurchase: 56,
    leadTimeDays: 10,
    supplier: 'Schneider Electric',
    unitCost: 12000,
    color: '#ea580c',
  },
  {
    id: 'VFD',
    name: 'Variable Frequency Drives',
    icon: 'activity',
    unit: 'units',
    currentStock: 28,
    forecastReq: 55,
    safetyStock: 15,
    suggestedPurchase: 42,
    leadTimeDays: 12,
    supplier: 'ABB India',
    unitCost: 49769,
    color: '#059669',
  },
  {
    id: 'DRUMS',
    name: 'Wash Drums / Cylinders',
    icon: 'disc',
    unit: 'units',
    currentStock: 22,
    forecastReq: 45,
    safetyStock: 10,
    suggestedPurchase: 33,
    leadTimeDays: 20,
    supplier: 'In-House Fabrication',
    unitCost: 28000,
    color: '#dc2626',
  },
  {
    id: 'SOLENOID',
    name: 'Solenoid Valves',
    icon: 'toggle-right',
    unit: 'units',
    currentStock: 155,
    forecastReq: 240,
    safetyStock: 60,
    suggestedPurchase: 145,
    leadTimeDays: 6,
    supplier: 'Parker Hannifin',
    unitCost: 6813,
    color: '#b45309',
  },
  {
    id: 'SEALS',
    name: 'Oil Seals & Gaskets',
    icon: 'shield',
    unit: 'sets',
    currentStock: 280,
    forecastReq: 420,
    safetyStock: 100,
    suggestedPurchase: 240,
    leadTimeDays: 4,
    supplier: 'NOK India',
    unitCost: 2193,
    color: '#0d9488',
  },
];

// Supplier lead time overview
export const supplierLeadTimes = [
  { supplier: 'SAIL / Tata Steel', component: 'Steel', leadTime: 7, reliability: 94, lastDelivery: '2026-07-22' },
  { supplier: 'Siemens India', component: 'Motors & VFDs', leadTime: 14, reliability: 97, lastDelivery: '2026-07-28' },
  { supplier: 'SKF India', component: 'Bearings', leadTime: 5, reliability: 98, lastDelivery: '2026-07-30' },
  { supplier: 'Schneider Electric', component: 'Electrical', leadTime: 10, reliability: 95, lastDelivery: '2026-07-25' },
  { supplier: 'Parker Hannifin', component: 'Valves', leadTime: 6, reliability: 96, lastDelivery: '2026-07-29' },
];

// === PRODUCTION RECOMMENDATIONS ===
export const productionRecommendations = [
  {
    machineId: 'AXS15',
    forecastDemand: 58,
    currentStock: 12,
    inProduction: 15,
    leadTime: 21,
    recommendedProduction: 35,
    priority: 'High',
    action: 'Increase Production',
    confidence: 91,
    reason: 'Hospital segment demand surge in South India. Forecast shows 18% increase. Current stock covers only 6 weeks.',
    timeline: 'Start: Aug 3, 2026 | Complete: Aug 24, 2026',
    requiredComponents: ['Steel (1.2T)', 'Motors (35 units)', 'Bearings (245 units)', 'VFDs (35 units)'],
  },
  {
    machineId: 'AXE20',
    forecastDemand: 44,
    currentStock: 6,
    inProduction: 10,
    leadTime: 25,
    recommendedProduction: 28,
    priority: 'Critical',
    action: 'Increase Production',
    confidence: 88,
    reason: 'Stock critically low. Hotel sector expansion driving demand in North India. Risk of stockout in 4 weeks.',
    timeline: 'Start: Aug 2, 2026 | Complete: Aug 27, 2026',
    requiredComponents: ['Steel (1.5T)', 'Motors (28 units)', 'Bearings (196 units)', 'VFDs (28 units)'],
  },
  {
    machineId: 'D50',
    forecastDemand: 68,
    currentStock: 18,
    inProduction: 20,
    leadTime: 18,
    recommendedProduction: 30,
    priority: 'Medium',
    action: 'Maintain',
    confidence: 85,
    reason: 'Current production pipeline sufficient. Monitor demand from commercial laundries.',
    timeline: 'Continue existing schedule',
    requiredComponents: ['Steel (0.8T)', 'Motors (30 units)', 'Bearings (150 units)'],
  },
  {
    machineId: 'D80',
    forecastDemand: 50,
    currentStock: 5,
    inProduction: 8,
    leadTime: 22,
    recommendedProduction: 38,
    priority: 'Critical',
    action: 'Increase Production',
    confidence: 92,
    reason: 'Stock at minimum threshold. Industrial segment placing bulk orders for Q3. Immediate production ramp-up required.',
    timeline: 'Start: Aug 2, 2026 | Complete: Aug 24, 2026',
    requiredComponents: ['Steel (1.8T)', 'Motors (38 units)', 'Drums (38 units)'],
  },
  {
    machineId: 'FI120',
    forecastDemand: 25,
    currentStock: 9,
    inProduction: 6,
    leadTime: 30,
    recommendedProduction: 12,
    priority: 'Low',
    action: 'Maintain',
    confidence: 78,
    reason: 'Adequate stock coverage. Seasonal demand expected. No major changes needed.',
    timeline: 'Continue existing schedule',
    requiredComponents: ['Steel (0.6T)', 'Motors (12 units)'],
  },
  {
    machineId: 'FI180',
    forecastDemand: 16,
    currentStock: 3,
    inProduction: 4,
    leadTime: 35,
    recommendedProduction: 12,
    priority: 'High',
    action: 'Increase Production',
    confidence: 82,
    reason: 'Hotel chains and hospital laundries showing increased interest. Long lead time requires early planning.',
    timeline: 'Start: Aug 5, 2026 | Complete: Sep 9, 2026',
    requiredComponents: ['Steel (0.9T)', 'Motors (12 units)', 'Drums (12 units)'],
  },
  {
    machineId: 'TW300',
    forecastDemand: 9,
    currentStock: 2,
    inProduction: 2,
    leadTime: 60,
    recommendedProduction: 5,
    priority: 'High',
    action: 'Increase Production',
    confidence: 80,
    reason: 'Textile mills and large commercial laundries ordering. 60-day lead time demands advance planning.',
    timeline: 'Start: Aug 3, 2026 | Complete: Oct 2, 2026',
    requiredComponents: ['Steel (3.5T)', 'Motors (5 units)', 'Drums (5 units)', 'VFDs (5 units)'],
  },
  {
    machineId: 'DC50',
    forecastDemand: 22,
    currentStock: 4,
    inProduction: 5,
    leadTime: 28,
    recommendedProduction: 14,
    priority: 'High',
    action: 'Increase Production',
    confidence: 76,
    reason: 'Dry cleaning market recovery post-monsoon. Government hospital contracts expected.',
    timeline: 'Start: Aug 4, 2026 | Complete: Sep 1, 2026',
    requiredComponents: ['Steel (0.7T)', 'Motors (14 units)', 'Seals (42 sets)'],
  },
  {
    machineId: 'HX25',
    forecastDemand: 38,
    currentStock: 15,
    inProduction: 12,
    leadTime: 15,
    recommendedProduction: 12,
    priority: 'Low',
    action: 'Maintain',
    confidence: 88,
    reason: 'Stock and production levels adequate. Short lead time allows responsive adjustment.',
    timeline: 'Continue existing schedule',
    requiredComponents: ['Steel (0.4T)', 'Motors (12 units)', 'Bearings (84 units)'],
  },
  {
    machineId: 'FP10',
    forecastDemand: 32,
    currentStock: 8,
    inProduction: 10,
    leadTime: 12,
    recommendedProduction: 14,
    priority: 'Medium',
    action: 'Maintain',
    confidence: 84,
    reason: 'Finishing presses in steady demand. Production aligned with forecast. Short lead time provides flexibility.',
    timeline: 'Continue existing schedule',
    requiredComponents: ['Steel (0.3T)', 'Motors (14 units)'],
  },
];

// === AI MODEL COMPARISON ===
export const aiModelComparison = [
  {
    name: 'Prophet',
    type: 'Time Series Decomposition',
    mape: 5.8,
    rmse: 2.1,
    accuracy: 94.2,
    status: 'Selected',
    badge: 'Best Performance',
    description: "Handles seasonality and holiday effects well. Best suited for Stefab's annual demand cycles.",
    color: '#0F4C81',
  },
  {
    name: 'Holt-Winters',
    type: 'Exponential Smoothing',
    mape: 7.2,
    rmse: 2.8,
    accuracy: 92.1,
    status: 'Runner-up',
    badge: 'Good',
    description: 'Reliable for stable seasonal patterns. Slightly lower accuracy on irregular demand spikes.',
    color: '#14B8A6',
  },
  {
    name: 'Random Forest',
    type: 'Ensemble ML',
    mape: 8.5,
    rmse: 3.2,
    accuracy: 89.4,
    status: 'Available',
    badge: 'Moderate',
    description: 'Strong with feature-rich datasets. Better when external variables (GDP, construction starts) are added.',
    color: '#7c3aed',
  },
  {
    name: 'XGBoost',
    type: 'Gradient Boosting',
    mape: 9.1,
    rmse: 3.6,
    accuracy: 87.8,
    status: 'Available',
    badge: 'Moderate',
    description: 'Excellent for cross-machine pattern learning. Needs more training data for smaller machine segments.',
    color: '#ea580c',
  },
];

// === AI INSIGHTS ===
export const aiInsights = [
  {
    id: 1,
    title: 'Demand Surge Alert: AXS15 & AXE20',
    body: 'Washer Extractor demand is projected to increase 18% in Q3 2026, driven by hospital expansion projects in South India and the AIIMS procurement cycle.',
    confidence: 91,
    impact: 'High',
    category: 'Demand',
    color: 'navy',
    icon: 'trending-up',
    timestamp: '2026-08-01 09:15',
  },
  {
    id: 2,
    title: 'South India: Highest Growth Region',
    body: 'South India accounts for 32% of total orders and shows 18% YoY growth. Hospital and hotel sector driving bulk purchases. Consider regional sales team expansion.',
    confidence: 88,
    impact: 'High',
    category: 'Regional',
    color: 'teal',
    icon: 'map-pin',
    timestamp: '2026-08-01 09:20',
  },
  {
    id: 3,
    title: 'Production Bottleneck: D80 Dryer',
    body: 'D80 Industrial Dryer stock at critical level (5 units). Industrial segment bulk orders expected. Recommend immediate 38-unit production order.',
    confidence: 92,
    impact: 'Critical',
    category: 'Production',
    color: 'red',
    icon: 'alert-triangle',
    timestamp: '2026-08-01 09:30',
  },
  {
    id: 4,
    title: 'Inventory Optimization Opportunity',
    body: 'Current bearing inventory at 620 units against forecast requirement of 850. Placing order now avoids 5-day lead time risk. Estimated savings: ₹2.3L from bulk pricing.',
    confidence: 85,
    impact: 'Medium',
    category: 'Inventory',
    color: 'purple',
    icon: 'package',
    timestamp: '2026-08-01 09:45',
  },
  {
    id: 5,
    title: 'Government Tender Pipeline',
    body: 'Government segment (5% of revenue) showing procurement signals for Flatwork Ironers and Dry Cleaning machines. Recommend 12-unit buffer stock for FI120 and DC50.',
    confidence: 72,
    impact: 'Medium',
    category: 'Sales',
    color: 'orange',
    icon: 'briefcase',
    timestamp: '2026-08-01 10:00',
  },
  {
    id: 6,
    title: 'Monsoon Demand Softening',
    body: 'August typically sees 8% demand softening due to monsoon project delays. Current forecast already accounts for seasonal correction. No adjustment needed.',
    confidence: 94,
    impact: 'Low',
    category: 'Seasonal',
    color: 'teal',
    icon: 'cloud-rain',
    timestamp: '2026-08-01 10:15',
  },
  {
    id: 7,
    title: 'Cost Saving: Bulk Steel Procurement',
    body: 'Consolidated steel procurement for Q3 machines across all models could yield ₹4.8L savings (6.2% discount threshold at 100T). Current Q3 requirement: 92T.',
    confidence: 89,
    impact: 'High',
    category: 'Cost',
    color: 'green',
    icon: 'indian-rupee',
    timestamp: '2026-08-01 10:30',
  },
  {
    id: 8,
    title: 'TW300 Long-lead Risk',
    body: 'Tunnel Washer TW300 has 60-day lead time. 5 units recommended by Q4. Production must start by Aug 3 to meet Nov delivery commitments to textile mills.',
    confidence: 80,
    impact: 'High',
    category: 'Production',
    color: 'navy',
    icon: 'clock',
    timestamp: '2026-08-01 10:45',
  },
];

// === KPI DATA ===
export const kpiData = {
  forecastedUnitsNextQuarter: {
    value: 412,
    change: 14.2,
    sparkline: [340, 355, 360, 368, 380, 390, 412],
  },
  stockoutRiskModels: {
    value: 3,
    change: -1,
    sparkline: [6, 5, 4, 4, 3, 3, 3],
    models: ['AXE20', 'D80', 'FI180'],
  },
  overproducedModels: {
    value: 1,
    change: -2,
    sparkline: [4, 3, 3, 2, 2, 1, 1],
    models: ['HX25'],
  },
  estimatedCostSavings: {
    value: 7200000,
    change: 22.5,
    sparkline: [4200000, 4800000, 5100000, 5800000, 6200000, 6800000, 7200000],
  },
};

// === REPORT DATA ===
export const reportSummary = {
  period: 'Q3 FY 2026-27 (Aug - Oct 2026)',
  generatedOn: '2026-08-01',
  totalForecastUnits: 412,
  totalForecastRevenue: 128400000,
  productionEfficiency: 87.4,
  inventoryTurnover: 4.2,
  onTimeDelivery: 91.8,
  costSavingsTarget: 7200000,
  topMachines: ['AXS15', 'D50', 'AXE20'],
  topRegions: ['South India', 'North India', 'West India'],
  alerts: 3,
  recommendations: 10,
};

// AXS15 Spare Parts (from image)
export const spareParts_AXS15 = [
  { sl: 1, description: 'Main Bearing Housing', partCode: 'AX15MF009', qty: 1, rate: 23098, gst: 18 },
  { sl: 2, description: 'Main Bearing Housing Seal Cover', partCode: 'AX15MFA09', qty: 2, rate: 1752, gst: 18 },
  { sl: 3, description: 'Housing Bolt High Tension M.12 x 1.5 x 50', partCode: 'AX15MFA015', qty: 16, rate: 169, gst: 18 },
  { sl: 4, description: 'Main Bearing Housing Seal Plate', partCode: 'AX15MF010', qty: 1, rate: 8110, gst: 18 },
  { sl: 5, description: 'Housing Seal Plate Seal Cover Ring', partCode: 'AX15MFA10', qty: 2, rate: 454, gst: 18 },
  { sl: 6, description: 'Conical Main Drive Pulley', partCode: 'AX15MF012', qty: 1, rate: 12263, gst: 18 },
  { sl: 7, description: 'Main Drive Pulley Bolt M 10 x 1.5 x 40', partCode: 'AX15MFA12', qty: 3, rate: 97, gst: 18 },
  { sl: 8, description: 'Tension Spring', partCode: 'AX15MF014', qty: 8, rate: 2310, gst: 18 },
  { sl: 9, description: 'Tension Bolts', partCode: 'AX15MF015', qty: 8, rate: 156, gst: 18 },
  { sl: 10, description: 'Shock Absorber', partCode: 'AX15LP016', qty: 4, rate: 2920, gst: 18 },
  { sl: 11, description: 'Tension Nuts', partCode: 'AX15MF017', qty: 24, rate: 32, gst: 18 },
  { sl: 12, description: 'Nuts Bolts & Screws (One Set)', partCode: 'AX15LP018', qty: 1, rate: 8824, gst: 18 },
  { sl: 13, description: 'Hose Pipe for Drain - Straight 3"', partCode: 'AX15MF019', qty: 1, rate: 2401, gst: 18 },
  { sl: 14, description: 'Hose Pipe for Detergent - L Shape 2.25"', partCode: 'AX15MF020', qty: 1, rate: 1921, gst: 18 },
  { sl: 15, description: 'Hose Pipe for Drain - L Shape 3"', partCode: 'AX15MF021', qty: 1, rate: 2790, gst: 18 },
  { sl: 16, description: 'Air Vent Pipe 2"', partCode: 'AX15MF022', qty: 1, rate: 1505, gst: 18 },
  { sl: 17, description: 'Water Inlet Pipe 3/4"', partCode: 'AX15MF023', qty: 1, rate: 714, gst: 18 },
  { sl: 18, description: 'Over Flow Pipe 1.25"', partCode: 'AX15MF024', qty: 1, rate: 1324, gst: 18 },
  { sl: 19, description: '3 Way Water Solenoid Valve', partCode: 'AX15MF017', qty: 2, rate: 6813, gst: 18 },
  { sl: 20, description: 'Chemical Dispenser Hose Pipe', partCode: 'AX15LPA25', qty: 6, rate: 324, gst: 18 },
  { sl: 21, description: 'Water Solenoid Valve 1/2"', partCode: 'AX15LPA026', qty: 1, rate: 8889, gst: 18 },
  { sl: 22, description: 'Coil of Water Solenoid Valve 1/2"', partCode: 'AX15FRA26', qty: 1, rate: 3049, gst: 18 },
  { sl: 23, description: 'Steam Solenoid Valve 1/2"', partCode: 'AX15FR027', qty: 1, rate: 12003, gst: 18 },
  { sl: 24, description: 'Coil of Steam Solenoid Valve 1/2"', partCode: 'AX15FRA27', qty: 1, rate: 4088, gst: 18 },
  { sl: 25, description: 'Front Gasket', partCode: 'AX15MF028', qty: 1, rate: 843, gst: 18 },
  { sl: 26, description: 'S.S. Bolt 5/16" x 1" for Front', partCode: 'AX15MFA28', qty: 15, rate: 39, gst: 18 },
  { sl: 27, description: 'Vibration Sensor', partCode: 'AX15MF029', qty: 1, rate: 2959, gst: 18 },
  { sl: 28, description: 'Door Gasket', partCode: 'AX15MF030', qty: 1, rate: 1233, gst: 18 },
  { sl: 29, description: 'Oil Seal - Viton', partCode: 'AX15LP031', qty: 2, rate: 2193, gst: 18 },
  { sl: 30, description: 'Oil Seal - Nitrile', partCode: 'AX15LP032', qty: 2, rate: 273, gst: 18 },
  { sl: 31, description: 'O-Ring Set', partCode: 'AX15LPA32', qty: 1, rate: 623, gst: 18 },
  { sl: 32, description: 'Circlip Lock Set', partCode: 'AX15LP32', qty: 1, rate: 584, gst: 18 },
  { sl: 33, description: 'Rear Bearing 22212', partCode: 'AX15LP033', qty: 1, rate: 8370, gst: 18 },
  { sl: 34, description: 'Rear Bearing 6212 Z', partCode: 'AX15LPA33', qty: 2, rate: 4607, gst: 18 },
  { sl: 35, description: 'Front Bearing', partCode: 'AX15LP034', qty: 1, rate: 20243, gst: 18 },
  { sl: 36, description: 'Foundation Studs', partCode: 'AX15MF035', qty: 4, rate: 1103, gst: 18 },
  { sl: 37, description: 'Drain Valve USA make', partCode: 'AX15FR037', qty: 1, rate: 23228, gst: 18 },
  { sl: 38, description: 'Coil With Core of Drain Valve', partCode: 'AX15FRA37', qty: 1, rate: 7332, gst: 18 },
  { sl: 39, description: 'Door Glass', partCode: 'AX15MF038', qty: 1, rate: 1765, gst: 18 },
  { sl: 40, description: 'Door Glass Gasket', partCode: 'AX15MFA38', qty: 1, rate: 1007, gst: 18 },
  { sl: 41, description: 'V Belts Size : B 76', partCode: 'AX15LP039', qty: 2, rate: 701, gst: 18 },
  { sl: 42, description: 'S.S. Door Handle with Latch', partCode: 'AX15MF040', qty: 1, rate: 2401, gst: 18 },
  { sl: 43, description: 'S.S. Latch for Door Handle', partCode: 'AX15MFA40', qty: 1, rate: 298, gst: 18 },
  { sl: 44, description: 'Soap Container', partCode: 'AX15MF041', qty: 5, rate: 234, gst: 18 },
  { sl: 45, description: 'Nozzle for Soap Dispenser', partCode: 'AX15LP042', qty: 11, rate: 110, gst: 18 },
  { sl: 46, description: 'Motor Pulley', partCode: 'AX15MF043', qty: 1, rate: 1622, gst: 18 },
  { sl: 47, description: 'High Pressure Steam Hose Pipe - 6 feet', partCode: 'AX15MF045', qty: 1, rate: 3867, gst: 18 },
  { sl: 48, description: 'Hose Clamps', partCode: 'AX15LP046', qty: 28, rate: 169, gst: 18 },
  { sl: 49, description: 'MCB Box', partCode: 'AX15MF048', qty: 1, rate: 1012, gst: 18 },
  { sl: 50, description: 'Oil Kunev', partCode: 'AX15LP052', qty: 2, rate: 234, gst: 18 },
  { sl: 51, description: 'Electric Motor', partCode: 'AX15LP053', qty: 1, rate: 38605, gst: 18 },
  { sl: 52, description: 'Bearings for Electric Motor - 1 Set', partCode: 'AX15LP053', qty: 1, rate: 3959, gst: 18 },
  { sl: 53, description: 'Variable Frequency Drive', partCode: 'AX15LP054', qty: 1, rate: 49769, gst: 18 },
];

// Sales Data (monthly, by region, by segment)
export const monthlySalesData = MONTHS_24.map((month, idx) => {
  const hs = historicalSales[idx];
  return {
    month,
    totalUnits: hs.total,
    revenue: MACHINES.reduce((sum, m) => sum + hs[m.id] * m.unitPrice, 0),
    byRegion: REGIONS.reduce((acc, r, ri) => {
      acc[r] = Math.round(hs.total * REGION_WEIGHTS[ri]);
      return acc;
    }, {}),
    bySegment: SEGMENTS.reduce((acc, s, si) => {
      acc[s] = Math.round(hs.total * SEGMENT_WEIGHTS[si]);
      return acc;
    }, {}),
  };
});

export const totalRevenue24M = monthlySalesData.reduce((s, m) => s + m.revenue, 0);
export const totalUnits24M = monthlySalesData.reduce((s, m) => s + m.totalUnits, 0);
