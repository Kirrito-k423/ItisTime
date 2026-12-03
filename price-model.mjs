export const DAY = 86_400_000;
export const DEFAULT_VARIANT = '目录规格';
export const SERIES = {
  official: { label: '官价', color: '#214dce' },
  new: { label: '新品到手', color: '#12714f' },
  used: { label: '二手挂牌', color: '#8351bd' },
  conditional: { label: '条件优惠', color: '#ba6103' },
  sold: { label: '二手成交', color: '#aa3755' },
};

export function dateKey(date = new Date()) {
  return new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' }).format(date);
}

export function dayNumber(key) {
  return Date.parse(key + 'T00:00:00Z') / DAY;
}

export function dayKey(day) {
  return new Date(day * DAY).toISOString().slice(0, 10);
}

export function money(cents) {
  return '¥' + (cents / 100).toLocaleString('zh-CN', { maximumFractionDigits: 2 });
}

export function pointPrice(point) {
  return point.lowCents && point.highCents
    ? money(point.lowCents) + '–' + money(point.highCents)
    : money(point.cents);
}

export function percent(change) {
  return (change > 0 ? '+' : '') + (change * 100).toFixed(1).replace(/\.0$/, '') + '%';
}

export function variantOf(point) {
  return point.variant || DEFAULT_VARIANT;
}

function dayChoice(kind, candidate, current) {
  if (kind === 'new' || kind === 'conditional') {
    return candidate.cents < current.cents;
  }
  if (kind === 'used' || kind === 'sold') {
    return (candidate.samples || 0) > (current.samples || 0);
  }
  return (Date.parse(candidate.checkedAt) || 0) > (Date.parse(current.checkedAt) || 0);
}

export function dailySeries(points) {
  const byKind = Object.fromEntries(Object.keys(SERIES).map(kind => [kind, new Map()]));
  for (const point of points) {
    const byDate = byKind[point.kind];
    if (!byDate) continue;
    const current = byDate.get(point.date);
    if (!current || dayChoice(point.kind, point, current)) byDate.set(point.date, point);
  }
  return Object.fromEntries(Object.entries(byKind).map(([kind, rows]) => [
    kind,
    [...rows.values()].sort((a, b) => a.date.localeCompare(b.date)),
  ]));
}

export function priceSignals(points, reference) {
  const bySource = new Map();
  for (const point of points.filter(point => point.kind === 'new')) {
    if (!bySource.has(point.source)) bySource.set(point.source, []);
    bySource.get(point.source).push(point);
  }
  const events = [];
  for (const rows of bySource.values()) {
    rows.sort((a, b) => a.date.localeCompare(b.date));
    let previous = null;
    for (const point of rows) {
      const consecutive = previous && dayNumber(point.date) - dayNumber(previous.date) === 1;
      if (reference?.comparable && point.cents < reference.cents
        && (!previous || previous.cents >= reference.cents)) {
        events.push({ point, label: consecutive ? '破发' : '观测价低于官方参考', detail: percent(point.cents / reference.cents - 1) + ' · ' + reference.label });
      }
      if (consecutive) {
        const change = (point.cents - previous.cents) / previous.cents;
        const thresholds = [10, 20].filter(threshold =>
          Math.abs(point.cents - previous.cents) * 100 >= threshold * previous.cents);
        if (thresholds.length) {
          const direction = change > 0 ? '上涨' : '下跌';
          events.push({ point, label: direction + '触及 ' + thresholds.map(value => value + '%').join(' / '), detail: money(previous.cents) + ' 至 ' + money(point.cents) + ' · ' + percent(change) });
        }
      }
      previous = point;
    }
  }
  return events.sort((a, b) => b.point.date.localeCompare(a.point.date));
}

export function promotionHistory(points) {
  const byCampaign = new Map();
  for (const point of points) {
    if (!point.promotion) continue;
    const { name, start, end, conditions, regularCents } = point.promotion;
    const group = [point.source, name].join(' / ');
    if (!byCampaign.has(group)) byCampaign.set(group, new Map());
    const byStart = byCampaign.get(group);
    const key = [start, end, point.kind, conditions || ''].join(' / ');
    const current = byStart.get(key);
    if (!current || point.cents < current.point.cents) {
      byStart.set(key, { point, name, start, end, conditions, regularCents });
    }
  }
  const history = [];
  for (const byStart of byCampaign.values()) {
    const rows = [...byStart.values()].sort((a, b) => b.start.localeCompare(a.start));
    const starts = [...new Set(rows.map(row => row.start))];
    const intervals = starts.length < 3 ? [] : starts.slice(1).map((date, index) =>
      dayNumber(starts[index]) - dayNumber(date));
    history.push(...rows.map(row => ({ ...row, intervals })));
  }
  return history.sort((a, b) => b.start.localeCompare(a.start));
}

export function entrySignal(series, reference, today, points = series.new) {
  const latest = series.new.at(-1);
  if (!latest) return ['待核价', '等一条可核验的新品在售报价'];
  if (dayNumber(today) - dayNumber(latest.date) > 2) return ['报价待更新', '上次新品报价 ' + latest.date];
  const comparable = points.filter(point => point.kind === 'new' && point.source === latest.source
    && dayNumber(today) - dayNumber(point.date) < 90);
  const observedDays = new Set(comparable.map(point => point.date)).size;
  const atLow = observedDays >= 7 && comparable.every(point => point.cents >= latest.cents);
  if (reference?.comparable && latest.cents < reference.cents) {
    return ['值得复核', '新品低于官方参考 ' + percent(latest.cents / reference.cents - 1)];
  }
  if (atLow) return ['值得复核', '该渠道近 90 天已记录最低价'];
  return ['继续观察', observedDays < 7 ? '该渠道未满 7 个报价日' : '价格高于该渠道近期已记录低点'];
}
