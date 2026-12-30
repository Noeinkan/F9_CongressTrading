/** Page copy strings for the React dashboard. */
export const COPY = {
  home: {
    monthlyActivity:
      "Buy/sell counts (bars) and disclosed dollar high (line). Shaded months are often incomplete — STOCK Act filings can lag ~45 days.",
  },
  review: {
    kicker: "Review Queue",
    title: "Triage unresolved records",
    copy: "These rows still require manual confirmation or a better asset resolution. Save a ticker, accept a fuzzy match, or dismiss a row to clear the backlog.",
    recordsCard: "Records needing review",
    byReason: "By reason",
    byStatus: "By status",
    reasonCaption: "How many review-queue rows per reason code.",
    statusCaption: "How many review-queue rows per status (open, …).",
    summaryTable: "Summary",
    transactionDetail: "Full transaction detail",
    actionsCaption:
      "Save sets the ticker and marks the trade resolved. Accept keeps the current ticker. Dismiss drops the queue row without changing the trade.",
    applyToAsset: "Apply Save/Accept to all open rows with the same asset name",
  },
  members: {
    kicker: "Members",
    title: "Politician profiles",
    copy: "Explore a member’s disclosed trades, ticker activity, and committee overlap for the selected period.",
    profile: "Member profile",
    allTrades: "All trades",
    committeeRelevant: "Committee relevant",
    byTicker: "By ticker",
    activity: "Activity over time",
    topTickers: "Top tickers by trade count",
    committeeCard: "Committee-relevant trades",
    afterDisclosure: "After disclosure: would copying them have paid?",
    afterDisclosureCaption:
      "Their shares against the S&P 500, counted from the first close after each filing, when anyone could act. All filings, whatever the period above.",
  },
  tickers: {
    kicker: "Tickers",
    title: "Stock-level congressional activity",
    copy: "Pick a symbol to see who traded it, their trades on the price, and cumulative net exposure.",
    whoTraded: "Who traded this ticker",
    priceMembers: "Price & member trades",
    memberTimeline: "Member timeline",
    cumulativeExposure: "Net disclosed dollars over time",
    cumulativeGuideNote:
      "Each line estimates cumulative buys minus sells using the midpoints of disclosed dollar ranges. Hover over a trade to see the estimate and range.",
    noPolygon: "No Polygon cache data for this ticker — run python -m src.main warm-polygon-price-cache",
  },
  patterns: {
    kicker: "Patterns",
    title: "Signals & coordination",
    copy: "Committee overlap, coordinated trades, sector flow, call/put trends, disclosure spikes, and bipartisan activity.",
    committee: "Committee relevance",
    coordinated: "Coordinated buying / selling",
    sectorHeatmap: "Sector concentration",
    sectorHeatmapCaption:
      "Trades per month in each sector; darker means more. S&P companies use their GICS sector, other US shares NASDAQ's own, which is close but not identical. Recent months may be incomplete due to filing lag.",
    callPut: "Call vs put trends",
    callPutNote:
      "Above 1: more calls than puts that month. A gap means there were no puts to compare with. Options whose filing does not say call or put are in neither chart.",
    callPutEmpty: "No option trades marked as call or put in this period. Try a longer one in the top bar.",
    tickerFilter: "Filter call/put chart by ticker (optional)",
    volumeSpikes: "Disclosure spikes",
    volumeCaption:
      "Stocks with at least 3 trades in the lookback window, at twice their earlier monthly pace or more.",
    volumeEmpty: "No stock was traded at twice its usual pace in this window.",
    volumeSpikeChart: "Top spike ratios",
    bipartisan: "Bipartisan trades",
    bipartisanEmpty:
      "No bipartisan ticker overlap in this window. Try a longer lookback window, or run enrich-member-parties if party data is missing.",
    behaviour: "Unusual for the politician",
    behaviourCaption:
      "Trades made public in the lookback window, each compared with the same politician's own trading in the 12 months before it. Unusual is not the same as wrong: it means worth a closer look.",
    behaviourEmpty: "No trade in this window stands out against the politician's own history.",
    behaviourSpellsTitle: "Busy spells",
    behaviourSpellsEmpty: "Nobody traded far above their usual pace in this window.",
    sharedTiming: "Same stock, same time",
    sharedTimingCaption:
      "Several politicians trading one stock in the same direction within a short window, compared with how often that stock is normally traded together.",
    sharedTimingEmpty: "No shared-timing clusters became public in this window.",
    followed: "People you follow",
    followedCaption:
      "The people your Telegram alerts cover, why each one is there, and how their stock did against the S&P 500 after they traded. Always the whole history: the period in the top bar does not apply here. Click a result to see and check every trade behind it.",
    followedEmpty: "Nobody on the list has filed a trade yet.",
    timing: "Who picks good moments",
    timingCaption:
      "Buying low and selling high, on a 0-100 scale: 100 is always the best price around the trade, 0 always the worst, 50 what random days would give.",
    timingEmpty: "Nobody has enough trades in this period. Try a longer one in the top bar.",
    backtest: "Backtest: what happened after disclosure",
    backtestCaption:
      "Replays the rules over past disclosures using only what was public on each day, then measures the price move from the first trading day after each disclosure.",
    sensitivity: "Sensitivity",
    asOf: "View as it was on",
  },
} as const;
