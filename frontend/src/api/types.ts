export type CongressChamber = "both" | "house" | "senate";

export type PeriodParams = {
  lookback?: string | null; // "3m", "6m", "1", "2"… — see LOOKBACK_OPTIONS
  quarters?: string;
  chamber?: CongressChamber;
};

export type SessionResponse = {
  authenticated: boolean;
  auth_required: boolean;
  user: string | null;
};

export type LoginResponse = {
  user: string;
  auth_required: boolean;
};

export type DemoLockedFeature = {
  feature: string;
  label: string;
  message: string;
};

export type DemoPrivacyParagraph = {
  title: string;
  text: string;
};

export type DemoAccessStatusValue = "signed_out" | "active" | "ended" | "revoked";

/** The `access` slice of `/api/demo/status`, and the shape `/code` and `/link` return under `access`. */
export type DemoAccessInfo = {
  /** false => local run with the gate off: no sign-in, no countdown. */
  gate: boolean;
  status?: DemoAccessStatusValue;
  address?: string | null;
  startedAt?: string | null;
  expiresAt?: string | null;
  /** ISO-8601 UTC; lets the client correct for a skewed local clock. */
  serverNow?: string;
  codeMinutes?: number;
  retentionDays?: number;
  /** The three privacy paragraphs, rendered under the email field as-is. */
  privacy?: DemoPrivacyParagraph[];
};

/** `/api/demo/status`. Everything past `enabled` is absent when the demo is off. */
export type DemoStatus = {
  enabled: boolean;
  readOnly?: boolean;
  notice?: string;
  snapshotDate?: string;
  snapshotLabel?: string;
  hiddenRoutes?: string[];
  sourceUrl?: string;
  contactEmail?: string;
  session?: { minutes: number };
  /** One list, owned by the server — the client never repeats these strings or numbers. */
  locked?: DemoLockedFeature[];
  access?: DemoAccessInfo;
};

/** `POST /api/demo/access/request` success body. */
export type DemoAccessRequestResponse = {
  status: "sent";
  address: string;
  codeMinutes: number;
};

/** `POST /api/demo/access/code` and `POST /api/demo/access/link` success body. */
export type DemoAccessConfirmResponse = {
  status: "ok";
  access: DemoAccessInfo;
};

/** `GET /api/demo/access/link?t=` success body — does not sign in. */
export type DemoAccessLinkInfo = {
  address: string;
};

export type SparklinePoint = {
  month: string | null;
  value: number;
};

export type KpiDelta = {
  value: number;
  percent: boolean;
  label: string;
};

export type HomeHero = {
  transaction_source: string;
  review_source: string;
  total_transactions: number;
  total_members: number;
  tracked_tickers: number;
  open_reviews: number;
  avg_confidence: number;
  avg_confidence_label: string;
  active_chambers: string;
  amount_low_total: number;
  amount_high_total: number;
  disclosed_range: string;
  coverage_from: string | null;
  coverage_to: string | null;
  latest_filing: string | null;
};

export type HomeKpi = {
  key: string;
  label: string;
  value: number | string;
  detail: string;
  sparkline: number[];
  delta: string | null;
};

export type HomeTransactionRow = {
  member: string;
  chamber: string;
  party: string;
  ticker: string;
  issuer_name?: string;
  transaction_type_label: string;
  transaction_date: string | null;
  amount_range_raw: string;
  filing_date: string | null;
  disclosure_url: string;
  read_from?: string;
};

export type HomeRankRow = {
  member?: string;
  ticker?: string;
  transactions: number;
  amount_low: number;
  amount_high: number;
  disclosed_range: string;
};

export type NetTradeRow = {
  ticker: string;
  first_trade: string | null;
  last_trade: string | null;
  direction: string;
  net_amount: number;
  net_label: string;
  buy_label: string;
  sell_label: string;
  trades: number;
};

export type TickerTimelineRow = {
  member: string;
  ticker?: string;
  transaction_date: string;
  transaction_type: string;
  txn_type_label?: string;
  transaction_type_label?: string;
  amount_low: number | null;
  amount_high: number | null;
  amount_range_raw?: string;
  issuer_name?: string;
  chamber?: string;
  owner_type?: string;
};

export type TickerCumulativeExposureRow = {
  member: string;
  transaction_date: string;
  cumulative_net: number;
  /** Cumulative signed floor (sum of buy lows / -sell highs). */
  cumulative_low: number;
  /** Cumulative signed ceiling (sum of buy highs / -sell lows). */
  cumulative_high: number;
  cumulative_label: string;
  txn_type_label: string;
  amount_range_raw: string;
};

export type TickerCumulativeExposureResponse = {
  ticker: string;
  members: string[];
  truncated: boolean;
  rows: TickerCumulativeExposureRow[];
};

export type TickerDrilldownResponse = {
  ready: boolean;
  ticker: string;
  ticker_timeline: TickerTimelineRow[];
  ticker_cumulative: TickerCumulativeExposureResponse;
};

export type HealthResponse = {
  status: string;
  auth_required: boolean;
  polygon_cache_rows: number;
};

export type HomeSummaryResponse = {
  ready: boolean;
  hero: HomeHero;
  kpis: HomeKpi[];
  latest_transactions: HomeTransactionRow[];
  breakdown: {
    by_chamber: { chamber: string; transactions: number }[];
    by_type: { transaction_type_label: string; transactions: number }[];
  };
  monthly_activity: {
    month: string | null;
    transactions: number;
    buy: number;
    sell: number;
    other: number;
    amount_low: number;
    amount_high: number;
  }[];
  top_members: HomeRankRow[];
  top_tickers: HomeRankRow[];
  members_leaderboard: MembersLeaderboardRow[];
  net_trade_amounts: NetTradeRow[];
  tickers_available: string[];
  filing_activity?: CongressFilingActivity;
};

export type CongressFilingRow = {
  member: string;
  chamber: string;
  disclosure_url: string;
  read_from?: string;
  party: string;
  state: string;
  doc_id: string;
  filing_date: string | null;
  trades: number;
  tickers: number;
  amount_low: number;
  amount_high: number;
  disclosed_range: string;
  traded_from: string | null;
  traded_to: string | null;
};

export type LateFiler = {
  member: string;
  trades: number;
  late_trades: number;
  worst_days_late: number;
};

export type CongressFilingActivity = {
  all_time_trades: number;
  coverage: {
    members: number;
    filings: number;
    first_filing: string | null;
    latest_filing: string | null;
  };
  timeliness: {
    deadline_days: number;
    dated_trades: number;
    late_trades: number;
    late_share: number;
    late_share_label: string;
    median_delay_days: number | null;
    late_filers: LateFiler[];
  };
  reports: CongressFilingRow[];
};

export type ColumnMeta = {
  key: string;
  label: string;
  type: "text" | "date" | "currency" | "number";
  sortable: boolean;
};

export type SortMeta = {
  column: string;
  order: string;
};

export type RawParams = PeriodParams & {
  search?: string;
  member?: string;
  chamber?: string;
  party?: string;
  ticker?: string;
  transaction_type?: string;
  date_from?: string;
  date_to?: string;
  amount_min?: number;
  amount_max?: number;
  sort?: string;
  order?: "asc" | "desc";
  page?: number;
  page_size?: number;
};

export type RawTransactionsResponse = {
  ready: boolean;
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  sort: SortMeta;
  rows: Record<string, unknown>[];
  columns: ColumnMeta[];
  source: string;
};

export type ReviewRow = {
  transaction_id?: number | null;
  reason: string;
  status: string;
  notes?: string;
  member: string;
  chamber?: string;
  filing_type?: string;
  filing_date?: string | null;
  transaction_date?: string | null;
  asset_name_raw?: string;
  asset_name_normalized?: string;
  asset_type?: string;
  ticker: string;
  transaction_type_label?: string;
  transaction_type?: string;
  amount_range_raw: string;
  confidence_score?: number;
  review_status?: string;
  raw_document_path?: string;
  source_page?: number;
  source_row?: number;
};

export type ReviewMutationResponse = {
  ok: boolean;
  action: "resolve" | "accept" | "dismiss";
  transaction_id: number;
  ticker?: string;
  updated_count?: number;
  apply_to_asset?: boolean;
};

export type ReviewSummaryResponse = {
  ready: boolean;
  review_source: string;
  kpis: {
    open_count: number;
    total_count: number;
    high_confidence_pct: number;
    high_confidence_label: string;
    by_reason: { reason: string; records: number }[];
    by_status: { status: string; records: number }[];
    by_month: { month: string | null; records: number }[];
  };
  rows: ReviewRow[];
  total: number;
  limit: number;
  offset: number;
};

export type PatternsCommitteeRow = {
  member: string;
  chamber: string;
  party: string;
  total_trades: number;
  relevant_trades: number;
  relevance_pct: number;
  top_committee: string;
  top_sector: string;
};

export type PatternsCoordinatedRow = {
  ticker: string;
  pattern: string;
  members: number;
  member_names: string;
  trades: number;
  date_from: string | null;
  date_to: string | null;
};

export type PatternsCallPutMonthlyRow = {
  month: string | null;
  option_side: string;
  transactions: number;
};

export type PatternsCallPutRatioRow = {
  month: string | null;
  call: number;
  put: number;
  call_put_ratio: number;
};

export type PatternsVolumeRow = {
  ticker: string;
  recent_disclosures: number;
  recent_per_month: number;
  prior_per_month: number;
  spike_ratio: number;
  sparkline?: SparklinePoint[];
};

export type PatternsSectorMonthlyRow = {
  month: string | null;
  sector: string;
  transactions: number;
};

export type PatternsBipartisanRow = {
  ticker: string;
  members: number;
  democrat_trades: number;
  republican_trades: number;
  member_names: string;
  date_from: string | null;
  date_to: string | null;
};

export type PatternsCommitteeDrillRow = {
  ticker: string;
  sector: string;
  matching_committees: string;
  transaction_type_label: string;
  transaction_date: string | null;
  amount_range_raw: string;
};

export type PatternsCoordinatedTxRow = {
  member: string;
  ticker: string;
  transaction_type_label: string;
  transaction_date: string | null;
  filing_date?: string | null;
  amount_range_raw: string;
  chamber?: string;
  party?: string;
};

export type PatternsSummaryResponse = {
  ready: boolean;
  window_days: number;
  min_members: number;
  coordinated_limit: number;
  committee: {
    summary: PatternsCommitteeRow[];
    members_with_overlap: string[];
    coverage: {
      member_coverage_pct: number;
      sector_coverage_pct: number;
      members_mapped: number;
    };
  };
  coordinated: PatternsCoordinatedRow[];
  call_put: {
    monthly: PatternsCallPutMonthlyRow[];
    ratio: PatternsCallPutRatioRow[];
  };
  sector_monthly: PatternsSectorMonthlyRow[];
  volume_anomalies: PatternsVolumeRow[];
  bipartisan: PatternsBipartisanRow[];
};

/** Thresholds behind /api/patterns/behaviour (env defaults + query overrides). */
export type BehaviourThresholds = {
  baseline_days: number;
  min_baseline_trades: number;
  size_multiple: number;
  min_flag_amount: number;
  direction_share: number;
  min_direction_trades: number;
  burst_days: number;
  burst_multiple: number;
  burst_min_trades: number;
  cluster_window_days: number;
  cluster_min_members: number;
  cluster_surprise: number;
};

export type BehaviourTradeRow = {
  member: string;
  chamber?: string;
  party?: string;
  ticker: string;
  issuer_name?: string;
  direction: "buy" | "sell";
  transaction_type_label?: string;
  transaction_date: string | null;
  known_date: string | null;
  amount_range_raw?: string;
  owner_type?: string;
  score: number;
  level: string;
  size_flag: boolean;
  direction_flag: boolean;
  burst_flag: boolean;
  size_ratio: number | null;
  baseline_trades: number;
  baseline_typical_size: number | null;
  baseline_buy_share: number | null;
  explanation: string;
};

export type BehaviourBurstRow = {
  member: string;
  chamber?: string;
  party?: string;
  known_date: string | null;
  recent_trades: number;
  expected_trades: number;
  pace_multiple: number;
  trades_disclosed: number;
  buys: number;
  sells: number;
  tickers: string;
  explanation: string;
};

export type BehaviourClusterRow = {
  ticker: string;
  direction: "buy" | "sell";
  members: number;
  member_names: string;
  trades: number;
  date_from: string | null;
  date_to: string | null;
  detected_on: string | null;
  expected_members: number;
  surprise: number;
  evidence: "Unusual timing" | "Common overlap" | "Not enough history";
  parties: string;
  unusually_large_trades: number;
  explanation: string;
};

export type BehaviourResponse = {
  ready: boolean;
  as_of: string | null;
  window_days: number;
  thresholds: BehaviourThresholds;
  summary: {
    trades_checked: number;
    trades_with_history: number;
    unusual_trades: number;
    busy_spells: number;
    clusters_unusual: number;
    clusters_common: number;
    clusters_no_history: number;
    members_checked: number;
    members_with_history: number;
  };
  notes: { method: string; holdings: string; coordination: string };
  unusual_trades: BehaviourTradeRow[];
  busy_spells: BehaviourBurstRow[];
  shared_timing: BehaviourClusterRow[];
};

export type BehaviourBacktestGroup = {
  group: string;
  description: string;
  trades: number;
  with_prices: number;
  excluded_price_glitches: number;
  avg_move_pct: number | null;
  median_move_pct: number | null;
  went_their_way_pct: number | null;
};

export type TimingVerdict = "better" | "worse" | "unclear" | "too_few";

export type TimingRow = {
  member: string;
  chamber: string;
  party: string;
  /** Trades with a score; the newest ones still wait for their prices. */
  trades: number;
  days: number;
  /** 0-100, 50 = a random day. */
  score: number | null;
  buy_score: number | null;
  sell_score: number | null;
  /** Average move against the S&P 500, signed by direction, in percent. */
  edge_pct: number | null;
  verdict: TimingVerdict;
  /** Only when one ticker was asked for. */
  ticker_trades?: number;
  ticker_score?: number | null;
};

export type TimingResponse = {
  ready: boolean;
  window_days: number;
  horizon_days: number;
  min_trades: number;
  min_days: number;
  members_checked: number;
  rows: TimingRow[];
  note: string;
};

/** Average result against the S&P 500 and how many trades and days it rests on. */
export type FollowedResult = { edge_pct: number | null; trades: number; days: number };

export type FollowedRow = {
  member: string;
  reasons: string[];
  short: FollowedResult;
  long: FollowedResult;
  /** Null when none of their trades is in a listed stock. */
  timing: TimingRow | null;
  last_filed: string | null;
};

export type FollowedResponse = {
  ready: boolean;
  short_days: number;
  long_days: number;
  follow_only: boolean;
  rows: FollowedRow[];
  /** Names on the list that match nobody in the database. */
  missing: string[];
};

export type FollowedTradeRow = {
  id: number;
  ticker: string;
  direction: "buy" | "sell";
  transaction_date: string;
  filing_date: string | null;
  amount_range_raw: string;
  disclosure_url: string;
  from_date: string;
  from_close: number;
  to_date: string;
  to_close: number;
  stock_pct: number;
  spy_from: number;
  spy_to: number;
  spy_pct: number;
  edge_pct: number;
  day_avg_pct: number;
};

export type FollowedHorizon = "90" | "365";

export type FollowedTradesResponse = {
  ready: boolean;
  member: string;
  horizon_days: number;
  result: FollowedResult;
  purchases: FollowedResult;
  sales: FollowedResult;
  days_sum_pct: number | null;
  not_counted: number;
  rows: FollowedTradeRow[];
};

export type BehaviourBacktestResponse = {
  ready: boolean;
  start: string;
  end: string;
  horizon_days: number;
  thresholds: BehaviourThresholds;
  groups: BehaviourBacktestGroup[];
  note: string;
};

export type BehaviourParams = PeriodParams & {
  window_days?: number;
  as_of?: string;
  size_multiple?: number;
  cluster_window_days?: number;
  cluster_min_members?: number;
  cluster_surprise?: number;
};

export type BehaviourBacktestParams = PeriodParams & {
  start?: string;
  end?: string;
  horizon_days?: number;
  size_multiple?: number;
  cluster_window_days?: number;
  cluster_min_members?: number;
  cluster_surprise?: number;
};

export type MembersLeaderboardRow = {
  member: string;
  trades: number;
  tickers: number;
  amount_low: number;
  amount_high: number;
  disclosed_range?: string;
  chamber: string;
  party: string;
  state: string;
};

export type MemberKpis = {
  member: string;
  trades: number;
  tickers: number;
  amount_low_total: number;
  amount_high_total: number;
  disclosed_range: string;
  chamber: string;
  party: string;
  state: string;
  sparklines: {
    transactions: SparklinePoint[];
    tickers: SparklinePoint[];
    disclosed_amount_high: SparklinePoint[];
  };
};

export type MemberTickerRow = {
  ticker: string;
  issuer_name?: string;
  transaction_type: string;
  transaction_type_label: string;
  transaction_date: string | null;
  filing_date?: string | null;
  amount_low: number | null;
  amount_high: number | null;
  amount_range_raw: string;
  disclosure_url?: string;
  read_from?: string;
  price_trade?: string | null;
  price_session?: string | null;
  price_asof?: string | null;
  price_asof_session?: string | null;
  return_pct?: number | null;
  est_pnl_usd?: number | null;
  is_non_equity?: boolean;
};

export type MemberTickersResponse = {
  member: string;
  kpis: MemberKpis;
  rows: MemberTickerRow[];
};

export type MemberCommitteeRow = {
  ticker: string;
  sector: string;
  matching_committees: string;
  transaction_type_label: string;
  transaction_date: string | null;
  amount_range_raw: string;
};

export type MemberCommitteeResponse = {
  member: string;
  assignments_loaded: boolean;
  rows: MemberCommitteeRow[];
};

export type MemberActivityRow = {
  ticker: string;
  transaction_date: string;
  transaction_type: string;
  transaction_type_label: string;
  amount_range_raw: string;
  issuer_name?: string;
};

export type MemberActivityTimelineResponse = {
  member: string;
  truncated: boolean;
  truncate_note: string;
  tickers: string[];
  rows: MemberActivityRow[];
};

/** Counted from the day after a filing, against the S&P 500 fund SPY. */
export type AfterDisclosureResult = {
  /** Null below the minimum number of filing days. */
  edge_pct: number | null;
  ahead_pct: number | null;
  filing_days: number;
  shares: number;
  verdict: "clear" | "could_be_luck" | "too_few";
};

export type AfterDisclosureResponse = {
  ready: boolean;
  member: string;
  cost_pct: number;
  min_filing_days: number;
  first_filed: string | null;
  last_filed: string | null;
  tickers_without_prices: number;
  /** Counted every night over all politicians; null before the first count. */
  everyone: {
    as_of: string;
    results: number;
    stand_out: number;
    luck_low: number;
    luck_high: number;
  } | null;
  rows: { days: number; purchases: AfterDisclosureResult; sales: AfterDisclosureResult }[];
};

export type MembersSummaryResponse = {
  ready: boolean;
  transaction_source: string;
  leaderboard: MembersLeaderboardRow[];
  kpi_sparklines: {
    members: SparklinePoint[];
    tickers: SparklinePoint[];
    transactions: SparklinePoint[];
  };
};

export type TickersLeaderboardRow = {
  ticker: string;
  issuer_name: string;
  sector: string;
  trades: number;
  members: number;
  buy: number;
  sell: number;
  call: number;
  put: number;
  exchange: number;
  amount_low: number;
  amount_high: number;
  disclosed_range: string;
  first_trade: string | null;
  last_trade: string | null;
  return_pct: number | null;
  return_trade_count: number;
  is_non_equity?: boolean;
};

export type TickersListResponse = {
  ready: boolean;
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  sort: SortMeta;
  search: string;
  rows: TickersLeaderboardRow[];
  source: string;
};

export type TickerIssuer = {
  issuer_name: string;
  ticker: string;
  sector: string;
  industry: string;
  asset_type: string;
  resolution_status?: string;
  match_source?: string;
};

export type TickerProfileKpis = {
  ticker: string;
  trades: number;
  members: number;
  buy: number;
  sell: number;
  call: number;
  put: number;
  exchange: number;
  amount_low_total: number;
  amount_high_total: number;
  disclosed_range: string;
  first_trade: string | null;
  last_trade: string | null;
  return_pct: number | null;
  return_trade_count: number;
  sparklines?: {
    transactions: SparklinePoint[];
    members: SparklinePoint[];
    disclosed_amount_high: SparklinePoint[];
  };
};

export type TickerMemberRow = {
  member: string;
  chamber: string;
  party: string;
  buy: number;
  sell: number;
  call: number;
  put: number;
  exchange: number;
  trades: number;
  amount_low_sum: number;
  amount_high_sum: number;
  disclosed_range: string;
  first_trade: string | null;
  last_trade: string | null;
};

export type TickerTransactionRow = {
  member: string;
  chamber: string;
  party: string;
  ticker: string;
  transaction_type_label: string;
  transaction_type: string;
  transaction_date: string | null;
  filing_date: string | null;
  amount_low: number | null;
  amount_high: number | null;
  amount_range_raw: string;
  issuer_name: string;
  asset_name_raw?: string;
  disclosure_url?: string;
  owner_type?: string;
  read_from?: string;
  price_trade?: string | null;
  price_session?: string | null;
  price_asof?: string | null;
  price_asof_session?: string | null;
  return_pct?: number | null;
  est_pnl_usd?: number | null;
  is_non_equity?: boolean;
};

export type TickerDetailResponse = {
  ready: boolean;
  ticker: string;
  issuer: TickerIssuer;
  kpis: TickerProfileKpis;
  disclosed_range: string;
  members: TickerMemberRow[];
  transactions: TickerTransactionRow[];
  transactions_total: number;
  transactions_limit: number;
  source: string;
};

export type TickerPriceOverlayResponse = {
  ticker: string;
  ready: boolean;
  bars: { date: string; close: number }[];
  trades: {
    transaction_date: string;
    session: string | null;
    y: number | null;
    member: string;
    transaction_type: string;
    transaction_type_label: string;
    owner_type: string;
    amount_range_raw: string;
    amount_high: number | null;
    filing_date: string | null;
    filing_session: string | null;
    filing_y: number | null;
    read_from: string;
    return_pct: number | null;
  }[];
};

export type TickerMemberTimelineResponse = {
  ticker: string;
  members: string[];
  rows: TickerTimelineRow[];
};

export type TickersListParams = PeriodParams & {
  sort?: string;
  order?: "asc" | "desc";
  search?: string;
  page?: number;
  page_size?: number;
  /** When false, skip Polygon return aggregation on the server. */
  include_returns?: boolean;
};

export type ReviewParams = PeriodParams & {
  limit?: number;
  offset?: number;
};

export type PatternsParams = PeriodParams & {
  window_days?: number;
  min_members?: number;
  coordinated_limit?: number;
};

// Full transaction row shape returned by /api/executive/transactions. The
// backend scopes this to `chamber = "Executive"` and returns the same columns
// the existing Raw endpoint exposes.
export type ExecutiveTransactionRow = Record<string, unknown> & {
  chamber?: string;
  member?: string;
  filing_type?: string;
  filing_date?: string | null;
  transaction_date?: string | null;
  asset_name_raw?: string;
  asset_name_normalized?: string;
  asset_type?: string;
  issuer_name?: string;
  ticker?: string;
  sector?: string;
  industry?: string;
  transaction_type?: string;
  transaction_type_label?: string;
  amount_low?: number | null;
  amount_high?: number | null;
  amount_range_raw?: string;
  confidence_score?: number | null;
  review_status?: string;
  source_url?: string;
  raw_document_path?: string;
  disclosure_url?: string;
  read_from?: string;
  doc_id?: string;
};

export type ExecutiveFiler = {
  filer_name: string;
  latest_filing_date: string;
  filing_count: number;
  transaction_count: number;
};

export type ExecutiveFiling = {
  filing_id?: number;
  filer_name?: string;
  filing_type: string;
  filing_date: string;
  doc_id: string;
  source_url: string;
  raw_document_path?: string;
  transaction_count: number;
};

export type ExecutiveHolding = {
  id?: number;
  filing_id?: number;
  filer_name?: string;
  filing_type?: string;
  doc_id?: string;
  raw_document_path?: string;
  asset_name: string;
  value_range: string;
  owner_type: string;
  asset_type: string;
  source_url: string;
  filing_date: string;
  source_page?: number | null;
  parse_warning?: string;
};

export type ExecutiveTransactionsResponse = {
  ready: boolean;
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  transaction_source?: string;
  rows: ExecutiveTransactionRow[];
  summary?: Record<string, unknown>;
  monthly_timeline?: unknown[];
  by_owner_type?: Record<string, unknown>;
  years_available?: number[];
};

export type ExecutiveTransactionsParams = {
  lookback?: string | null; // "3m", "6m", "1", "2"… — see LOOKBACK_OPTIONS
  quarters?: string;
  transaction_type?: string;
  owner_type?: string;
  filing_doc_id?: string;
  page?: number;
  page_size?: number;
};

/** A row read from a scanned filing that failed a check and waits for confirmation. */
export type ScanHoldRow = {
  id: number;
  reason: string;
  source_page: number;
  transaction_date: string;
  owner_type: string;
  asset_name_raw: string;
  transaction_type: string;
  amount_range_raw: string;
  member: string;
  filing_date: string;
  doc_id: string;
  pdf_url: string;
};

export type ScanHoldsResponse = {
  rows: ScanHoldRow[];
  total: number;
  limit: number;
  offset: number;
  trade_types: string[];
  amounts: string[];
};
