import {
  SERIES, DEFAULT_VARIANT, dateKey, dayKey, dayNumber, money, percent, pointPrice,
  variantOf, dailySeries, priceSignals, promotionHistory, entrySignal,
} from './price-model.mjs';

const get = id => document.getElementById(id);
const number = new Intl.NumberFormat('zh-CN');
const unknownCondition = '未分级';
const clock = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit',
});
const today = dateKey();
const todayDay = dayNumber(today);
const keys = Object.keys(SERIES);
const state = { days: '90', visible: new Set(keys), selectedDay: null };
const canvas = get('chart');
let catalog;
let data;
let sourceNames;
let activeProduct;
let chartModel;

const conditionOf = point => point.condition || unknownCondition;
const isUsed = point => point.kind === 'used' || point.kind === 'sold';

function activePromotion(points) {
  return points.filter(point => point.kind === 'conditional'
    && point.promotion?.start <= today && point.promotion?.end >= today)
    .sort((a, b) => a.cents - b.cents || b.date.localeCompare(a.date))[0];
}

function element(tag, content, className) {
  const node = document.createElement(tag);
  if (content) node.textContent = content;
  if (className) node.className = className;
  return node;
}

function link(label, url) {
  const node = element('a', label);
  node.href = url;
  return node;
}

async function readJSON(path) {
  const response = await fetch(path, { cache: 'no-cache' });
  if (!response.ok) throw new Error(response.status + ' ' + path);
  return response.json();
}

function renderList() {
  const groups = new Map();
  for (const product of catalog.products) {
    if (!groups.has(product.category)) groups.set(product.category, []);
    groups.get(product.category).push(product);
  }
  get('product-count').textContent = catalog.products.length + ' 款';
  get('products').replaceChildren(...[...groups].map(([category, products]) => {
    const group = element('section', '', 'product-group');
    group.append(element('h3', category));
    for (const product of products) {
      const button = element('button', '', 'product');
      button.type = 'button';
      button.dataset.product = product.id;
      button.setAttribute('aria-pressed', String(product.id === activeProduct.id));
      const points = data.points.filter(point => point.product === product.id);
      const series = dailySeries(points);
      const latestNew = series.new.at(-1);
      const fresh = latestNew && todayDay - dayNumber(latestNew.date) <= 2;
      const promotion = activePromotion(points);
      button.append(element('span', product.name, 'product-name'));
      const price = fresh ? latestNew.cents : (promotion?.cents || product.reference?.cents);
      button.append(element('span', price ? money(price) : '待核价', 'product-price'));
      button.append(element('small', fresh ? '最新新品价' : (promotion ? '活动报价' : (product.reference?.label || product.detail))));
      button.addEventListener('click', () => {
        if (activeProduct === product) return;
        activeProduct = product;
        state.selectedDay = null;
        for (const item of get('products').querySelectorAll('[data-product]')) {
          item.setAttribute('aria-pressed', String(item.dataset.product === product.id));
        }
        setVariants();
        setConditions();
        render();
      });
      group.append(button);
    }
    return group;
  }));
}

function setVariants() {
  const picker = get('variant');
  const variants = new Set(data.points.filter(point => point.product === activeProduct.id).map(variantOf));
  if (!variants.size) variants.add(DEFAULT_VARIANT);
  picker.replaceChildren(...[...variants].sort().map(variant => {
    const option = element('option', variant);
    option.value = variant;
    return option;
  }));
  picker.hidden = variants.size < 2;
}

function productPoints() {
  return data.points.filter(point => point.product === activeProduct.id && variantOf(point) === get('variant').value);
}

function setConditions() {
  const picker = get('condition');
  const conditions = [...new Set(productPoints().filter(isUsed).map(conditionOf))].sort();
  picker.replaceChildren(...conditions.map(condition => {
    const option = element('option', '二手 · ' + condition);
    option.value = condition;
    return option;
  }));
  picker.hidden = !conditions.length || (conditions.length === 1 && conditions[0] === unknownCondition);
}

function renderMetrics(series, reference, points) {
  const latest = kind => series[kind].at(-1);
  const promotion = activePromotion(points);
  const [signal, reason] = !series.new.length && promotion
    ? ['核对活动资格', '活动至 ' + promotion.promotion.end + ' · 请核对库存']
    : entrySignal(series, reference, today, points);
  const newPrice = latest('new');
  const usedPrice = [latest('used'), latest('sold')].filter(Boolean).sort((a, b) => b.date.localeCompare(a.date))[0];
  const offer = newPrice || promotion;
  const metrics = [
    ['官方参考', reference ? money(reference.cents) : '待核价', reference?.label || '等待可核验基准', reference?.url],
    [promotion && !newPrice ? '活动报价' : '新品到手', offer ? pointPrice(offer) : '待报价', offer ? offer.date + ' · ' + sourceNames[offer.source] : '普通买家可用的在售报价', offer?.url],
    ['二手价格', usedPrice ? pointPrice(usedPrice) : '待报价', usedPrice ? usedPrice.date + ' · ' + SERIES[usedPrice.kind].label : '挂牌与成交分别记录', usedPrice?.url],
    ['入手信号 · 新品', signal, reason],
  ];
  get('metrics').replaceChildren(...metrics.map(([name, value, note, url]) => {
    const metric = element('dl', '', 'metric');
    const description = element('dd', value);
    const caption = element('small');
    caption.append(url ? link(note, url) : note);
    metric.append(element('dt', name), description, caption);
    return metric;
  }));
}

function eventNode(title, date, detail, url) {
  const node = element('div', '', 'event');
  const heading = element('div', '', 'event-head');
  const text = element('strong');
  text.append(url ? link(title, url) : title);
  const time = element('time', date);
  time.dateTime = date;
  heading.append(text, time);
  node.append(heading, element('p', detail, 'muted'));
  return node;
}

function renderInsights(points, signals) {
  get('signals').replaceChildren(...(signals.length ? signals.slice(0, 6).map(event =>
    eventNode(event.label, event.point.date, sourceNames[event.point.source] + ' · ' + event.detail, event.point.url)
  ) : [element('p', '暂无满足条件的新品价格信号。', 'empty-row')]));

  const campaigns = promotionHistory(points);
  get('promotions').replaceChildren(...(campaigns.length ? campaigns.slice(0, 6).map(campaign => {
    const { point, name, start, end, intervals, conditions, regularCents } = campaign;
    const detail = [sourceNames[point.source], pointPrice(point)];
    if (end && end !== start) detail.push('至 ' + end);
    if (regularCents) detail.push('较 ' + money(regularCents) + ' ' + percent(point.cents / regularCents - 1));
    if (conditions) detail.push(conditions);
    if (intervals.length) detail.push('观测间隔 ' + intervals.join(' / ') + ' 天');
    return eventNode(name, start, detail.join(' · '), point.url);
  }) : [element('p', '暂无可核验的活动记录。', 'empty-row')]));
}

function renderSources(points) {
  const selected = new Map(activeProduct.links.map(item => [item.source, item.url]));
  const latest = new Map();
  for (const point of points) {
    const previous = latest.get(point.source);
    if (!previous || previous.date < point.date || (previous.date === point.date
      && (Date.parse(point.checkedAt) || 0) > (Date.parse(previous.checkedAt) || 0))) {
      latest.set(point.source, point);
    }
  }
  const grid = element('div', '', 'source-grid');
  for (const source of catalog.sources) {
    if (source.kind === '厂商' && !selected.has(source.id) && !latest.has(source.id)) continue;
    const point = latest.get(source.id);
    const checks = data.checks.filter(item => item.source === source.id &&
      (!item.product || item.product === activeProduct.id));
    const check = checks.find(item => item.product);
    const general = checks.find(item => !item.product);
    const latestCheck = check && (!general || Date.parse(check.checkedAt) >= Date.parse(general.checkedAt))
      ? check : general;
    const checkTime = Date.parse(latestCheck?.checkedAt);
    const selectionUpdated = latestCheck?.status === 'ok' && point && Number.isFinite(checkTime)
      && point.date === dateKey(new Date(checkTime)) && (!point.checkedAt || Date.parse(point.checkedAt) >= checkTime);
    const row = element('div', '', 'source-row');
    const title = element('div', '', 'event-head');
    const name = element('strong');
    name.append(link(source.name, point?.url || selected.get(source.id) || source.url));
    let status = point ? '有价格记录' : source.status;
    if (selectionUpdated) status = '已更新';
    else if (!point && latestCheck?.status === 'ok' && latestCheck.product) status = '当前规格待报价';
    if (latestCheck?.status === 'unavailable') status = latestCheck.note?.includes('尚未配置') ? '未接自动报价' : '最新检查未取价';
    title.append(name, element('span', status, 'source-status'));
    const detail = [source.note];
    if (point) detail.push('上次报价 ' + point.date);
    if (latestCheck?.note && (latestCheck.status === 'unavailable' || (selectionUpdated && latestCheck.product))) detail.push(latestCheck.note);
    row.append(title, element('p', detail.join(' '), 'muted'));
    grid.append(row);
  }
  get('source-list').replaceChildren(grid);
}

function renderRecords(points) {
  const records = get('daily-records');
  if (!points.length) {
    records.replaceChildren(element('p', '这个时间段没有价格记录。', 'muted'));
    return;
  }
  const wrapper = element('div', '', 'table-wrap');
  const table = element('table', '', 'records-table');
  const header = table.createTHead().insertRow();
  for (const label of ['日期', '价格口径', '价格', '来源', '备注']) {
    const cell = element('th', label);
    cell.scope = 'col';
    header.append(cell);
  }
  const body = table.createTBody();
  for (const point of [...points].sort((a, b) => b.date.localeCompare(a.date))) {
    const row = body.insertRow();
    row.insertCell().textContent = point.date;
    row.insertCell().textContent = SERIES[point.kind].label;
    row.insertCell().textContent = pointPrice(point);
    row.insertCell().append(link(sourceNames[point.source], point.url));
    const samples = point.samples ? number.format(point.samples) + ' 个样本' : '';
    row.insertCell().textContent = [point.condition, samples, point.note].filter(Boolean).join(' · ') || '—';
  }
  wrapper.append(table);
  records.replaceChildren(wrapper);
}

function niceStep(range) {
  const minimum = range / 4;
  const order = 10 ** Math.floor(Math.log10(minimum));
  return [1, 2, 2.5, 5, 10].map(value => value * order).find(value => value >= minimum);
}

function draw() {
  if (!chartModel || get('workspace').hidden) return;
  const { start, end, series, reference, events } = chartModel;
  const visible = keys.filter(kind => state.visible.has(kind));
  const shown = visible.flatMap(kind => series[kind]);
  const bounds = shown.flatMap(point => [point.lowCents || point.cents, point.highCents || point.cents]);
  if (reference) bounds.push(reference.cents);
  const floor = bounds.length ? Math.min(...bounds) : 0;
  const ceiling = bounds.length ? Math.max(...bounds) : 1000;
  const padding = Math.max((ceiling - floor) * 0.12, ceiling * 0.015, 200);
  const step = niceStep(ceiling - floor + 2 * padding);
  const low = Math.max(0, Math.floor((floor - padding) / step) * step);
  const high = Math.ceil((ceiling + padding) / step) * step;
  const { width, height } = canvas.getBoundingClientRect();
  if (!width || !height) return;
  const dpr = window.devicePixelRatio || 1;
  canvas.width = Math.round(width * dpr);
  canvas.height = Math.round(height * dpr);
  const context = canvas.getContext('2d');
  if (!context) return;
  context.scale(dpr, dpr);
  const left = 66;
  const right = width - 7;
  const top = 17;
  const bottom = height - 35;
  const x = date => left + (dayNumber(date) - start) * (right - left) / Math.max(1, end - start);
  const y = price => bottom - (price - low) * (bottom - top) / (high - low);
  chartModel.bounds = { left, right };

  function line(x1, y1, x2, y2, stroke, weight = 1) {
    context.strokeStyle = stroke;
    context.lineWidth = weight;
    context.beginPath();
    context.moveTo(x1, y1);
    context.lineTo(x2, y2);
    context.stroke();
  }
  context.font = '12px system-ui, sans-serif';
  context.fillStyle = '#576782';
  context.textAlign = 'right';
  context.textBaseline = 'middle';
  for (let price = low; price <= high; price += step) {
    if (bounds.length) context.fillText(money(price), left - 8, y(price));
    line(left, y(price), right, y(price), '#e5eaf3');
  }
  const gridCount = width < 450 ? 4 : 6;
  const tickDays = Array.from({ length: gridCount }, (_, index) => Math.round(start + index * (end - start) / (gridCount - 1)));
  context.textBaseline = 'top';
  for (const day of new Set(tickDays)) {
    const date = dayKey(day);
    const position = x(date);
    context.textAlign = day === start ? 'left' : day === end ? 'right' : 'center';
    line(position, top, position, bottom, '#f0f3f8');
    context.fillText(date.slice(5), position, bottom + 10);
  }
  if (reference) {
    context.setLineDash([5, 4]);
    line(left, y(reference.cents), right, y(reference.cents), '#8296b9', 1.4);
    context.setLineDash([]);
  }

  for (const kind of visible) {
    const color = SERIES[kind].color;
    const rows = series[kind];
    for (const [index, point] of rows.entries()) {
      const px = x(point.date);
      const py = y(point.cents);
      const previous = rows[index - 1];
      if (previous && dayNumber(point.date) - dayNumber(previous.date) === 1) {
        line(x(previous.date), y(previous.cents), px, py, color, 2);
      }
      if (point.lowCents && point.highCents) {
        const lower = y(point.lowCents);
        const upper = y(point.highCents);
        line(px, lower, px, upper, color);
        line(px - 3, lower, px + 3, lower, color);
        line(px - 3, upper, px + 3, upper, color);
      }
      const isEvent = events.some(event => event.point === point);
      const atSelected = point.date === state.selectedDay;
      context.beginPath();
      context.arc(px, py, isEvent || atSelected ? 5 : 3, 0, Math.PI * 2);
      context.fillStyle = color;
      context.fill();
    }
  }
  if (state.selectedDay && dayNumber(state.selectedDay) >= start && dayNumber(state.selectedDay) <= end) {
    const location = x(state.selectedDay);
    line(location, top, location, bottom, '#8296b9');
  }
  showChartStatus(shown, reference);
}

function showChartStatus(shown, reference) {
  const empty = get('chart-empty');
  empty.hidden = shown.length > 0;
  empty.textContent = chartModel.points.length
    ? '所选价格系列在这个时段没有记录。' : '这个时段还没有价格记录。';
  const onDay = state.selectedDay ? shown.filter(point => point.date === state.selectedDay) : [];
  let status = reference ? '虚线为官方参考。' : '';
  if (shown.length) status += '点击图表或用方向键查看每日价格。';
  if (onDay.length) {
    status = state.selectedDay + ' · ' + onDay.map(point =>
      SERIES[point.kind].label + ' ' + pointPrice(point) + '（' + sourceNames[point.source] + '）').join(' · ');
  }
  get('chart-status').textContent = status || '缺失日期不计入信号。';
}

function selectNearest(targetDay) {
  const dates = [...new Set(keys.filter(kind => state.visible.has(kind))
    .flatMap(kind => chartModel.series[kind].map(point => point.date)))].sort();
  if (!dates.length) return;
  const best = dates.reduce((closest, date) =>
    Math.abs(dayNumber(date) - targetDay) < Math.abs(dayNumber(closest) - targetDay) ? date : closest);
  if (best !== state.selectedDay) {
    state.selectedDay = best;
    draw();
  }
}

function render() {
  get('product-category').textContent = activeProduct.category;
  get('product-title').textContent = activeProduct.name;
  const variant = get('variant').value;
  get('product-detail').textContent = activeProduct.variantRequired && variant !== DEFAULT_VARIANT
    ? activeProduct.detail + ' · 当前规格 ' + variant : activeProduct.detail;
  const points = productPoints().filter(point => !isUsed(point) || conditionOf(point) === get('condition').value);
  const reference = variant === DEFAULT_VARIANT || !activeProduct.reference?.comparable ? activeProduct.reference : null;
  const series = dailySeries(points);
  const firstDay = points.length ? Math.min(...points.map(point => dayNumber(point.date))) : todayDay - 29;
  const start = state.days === 'all' ? Math.min(firstDay, todayDay - 6) : todayDay - Number(state.days) + 1;
  const range = points.filter(point => dayNumber(point.date) >= start);
  const events = priceSignals(points, reference);
  chartModel = { start, end: todayDay, reference, events, points: range, series: dailySeries(range) };
  renderMetrics(series, reference, points);
  renderInsights(points, events);
  renderRecords(range);
  renderSources(points);
  draw();
}

get('ranges').addEventListener('click', event => {
  const button = event.target.closest('button[data-range]');
  if (!button) return;
  state.days = button.dataset.range;
  state.selectedDay = null;
  for (const item of get('ranges').querySelectorAll('button')) item.setAttribute('aria-pressed', String(item === button));
  render();
});

get('variant').addEventListener('change', () => {
  state.selectedDay = null;
  setConditions();
  render();
});

get('condition').addEventListener('change', () => {
  state.selectedDay = null;
  render();
});

canvas.addEventListener('pointerdown', event => {
  if (!chartModel?.bounds) return;
  const { left, right } = chartModel.bounds;
  const position = event.clientX - canvas.getBoundingClientRect().left;
  selectNearest(chartModel.start + (position - left) * (chartModel.end - chartModel.start) / (right - left));
});

canvas.addEventListener('keydown', event => {
  if (!chartModel || !['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
  event.preventDefault();
  const dates = [...new Set(keys.filter(kind => state.visible.has(kind))
    .flatMap(kind => chartModel.series[kind].map(point => point.date)))].sort();
  if (!dates.length) return;
  const index = dates.indexOf(state.selectedDay);
  const target = {
    ArrowLeft: index < 0 ? dates.length - 1 : Math.max(0, index - 1),
    ArrowRight: Math.min(dates.length - 1, index + 1),
    Home: 0,
    End: dates.length - 1,
  }[event.key];
  state.selectedDay = dates[target];
  draw();
});

new ResizeObserver(draw).observe(get('chart-wrap'));

async function initialize() {
  [catalog, data] = await Promise.all([readJSON('./data/catalog.json'), readJSON('./data/observations.json')]);
  sourceNames = Object.fromEntries(catalog.sources.map(source => [source.id, source.name]));
  const startingProduct = [...data.points].sort((a, b) => b.date.localeCompare(a.date))[0]?.product;
  activeProduct = catalog.products.find(product => product.id === startingProduct) || catalog.products[0];
  const latestPointDate = data.points.map(point => point.date).sort().at(-1);
  const lastCheck = Math.max(...data.checks.map(check => Date.parse(check.checkedAt)));
  const freshness = Number.isFinite(lastCheck) ? '最近检查 ' + clock.format(new Date(lastCheck)) + ' 北京时间'
    : latestPointDate ? '最近价格记录 ' + latestPointDate : '等待首笔价格记录';
  get('freshness').textContent = freshness;
  get('series-controls').replaceChildren(...keys.map(kind => {
    const button = element('button');
    button.type = 'button';
    button.setAttribute('aria-pressed', 'true');
    const dot = element('span', '', 'series-dot');
    dot.style.setProperty('--series-color', SERIES[kind].color);
    dot.setAttribute('aria-hidden', 'true');
    button.append(dot, SERIES[kind].label);
    button.addEventListener('click', () => {
      if (state.visible.has(kind)) state.visible.delete(kind);
      else state.visible.add(kind);
      button.setAttribute('aria-pressed', String(state.visible.has(kind)));
      state.selectedDay = null;
      draw();
    });
    return button;
  }));
  renderList();
  setVariants();
  setConditions();
  get('workspace').hidden = false;
  get('channels').hidden = false;
  render();
}

initialize().catch(error => {
  console.error(error);
  get('freshness').textContent = '价格数据读取失败';
  get('load-error').hidden = false;
});
